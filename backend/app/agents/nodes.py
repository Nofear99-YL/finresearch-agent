"""Agent 节点实现（LangGraph）。

节点职责划分：
- intent_parser        识别任务类型（LLM 优先 / 规则兜底）
- planner              生成研究计划
- stock_search         搜索股票（名称/代码/行业/市场）
- fundamental_fetcher  获取财务数据（统一口径）
- screener             执行确定性筛选（仅 screen 意图）
- announcement_search  检索公告与新闻
- data_validator       校验数据完整性与口径
- report_generator     生成研究报告（LLM 优先，模板兜底）
- fallback_handler     处理工具失败与数据不足

每个节点只返回状态增量；轨迹由 trace.traced_node 自动持久化。
"""
from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from typing import Any

from app.agents.report import generate_report
from app.agents.state import AgentState
from app.agents.trace import traced_node
from app.schemas.parse import ParsedQuery
from app.schemas.screen import ScreenRequest
from app.services.llm import get_llm_client
from app.services.parser import get_query_parser, get_universe_from_db
from app.services.stock_data import StockDataService
from app.tools.schemas import TOOL_SYSTEM_PROMPT, get_llm_tools, validate_tool_args
from app.tools.stock_tools import StockTools

logger = logging.getLogger(__name__)

SCREEN_MAX_CANDIDATES = 60  # 防止单次筛选拉取过多股票财务数据

# 运行时上下文：数据服务与工具由 run_agent 注入，避免塞进 LangGraph 状态（未知键会被剥离）
_runtime: ContextVar[dict] = ContextVar("agent_runtime", default={})


def set_runtime(service: StockDataService):
    """注入运行时上下文，返回 ContextVar.set 的 token（供 reset 使用）。"""
    return _runtime.set({"service": service, "tools": StockTools(service)})


def _service() -> StockDataService:
    return _runtime.get().get("service") or StockDataService()


def _tools() -> StockTools:
    return _runtime.get().get("tools") or StockTools(_service())


def _parsed(state: dict) -> ParsedQuery:
    return ParsedQuery.model_validate(state.get("parsed") or {"query": state.get("query", ""), "intent": "screen"})


# ---------- 节点 1：意图解析 ----------
@traced_node(
    "intent_parser", tool_name="QueryParser(llm+rules)",
    input_fn=lambda s: f"query={s.get('query', '')[:120]}",
    output_fn=lambda s: f"intent={s.get('intent')}, filters={len((s.get('parsed') or {}).get('filters', []))} 个",
)
def intent_parser(state: dict) -> dict:
    service = _service()
    universe = get_universe_from_db(service)
    parsed = get_query_parser().parse(state.get("query", ""), universe)
    return {
        "parsed": parsed.model_dump(),
        "intent": parsed.intent,
        "warnings": state.get("warnings", []),
    }


# ---------- 节点 2：计划 ----------
PLANS: dict[str, list[str]] = {
    "screen": ["解析筛选条件为结构化 JSON", "搜索候选股票（按行业/市场）", "获取财务数据（统一口径）",
               "执行确定性筛选与排序", "校验数据完整性与口径", "生成筛选研究报告"],
    "stock_detail": ["识别目标公司", "获取近五年财务数据与最新估值", "检索近期公告", "校验数据",
                     "生成个股基本面研究报告"],
    "compare": ["识别 2-5 只对比标的", "获取统一财务周期与口径数据", "计算五维对比（估值/成长/盈利/偿债/现金流）",
                "校验数据", "生成对比研究报告"],
    "announcement": ["识别目标公司", "检索近期公告与新闻", "按事件类型归类", "校验数据", "生成事件摘要"],
    "unsupported": ["识别为不支持请求", "拒绝并提供原因说明"],
}


@traced_node(
    "planner",
    input_fn=lambda s: f"intent={s.get('intent')}",
    output_fn=lambda s: f"计划步骤={len(s.get('plan', []))}",
)
def planner(state: dict) -> dict:
    plan = PLANS.get(state.get("intent", "screen"), PLANS["screen"])
    return {"plan": plan}


# ---------- 节点 2.5：工具路由（模型 function-calling，可选） ----------
def _tool_router_output(s: dict) -> str:
    mode = s.get("tool_mode", "deterministic")
    call = s.get("tool_call") or {}
    result = s.get("tool_call_result") or {}
    if mode == "function_calling":
        return f"function-calling：{call.get('name')} → {result.get('summary', 'ok')}"
    if call:
        return "function-calling 校验/执行失败，回退确定性图调度"
    return "确定性图调度（未配置模型或无需工具选择）"


@traced_node(
    "tool_router", tool_name="function-calling",
    input_fn=lambda s: f"意图={s.get('intent')}, 查询={s.get('query', '')[:80]}",
    output_fn=_tool_router_output,
)
def tool_router(state: dict) -> dict:
    """可选节点：配置了模型 Key 时，让模型用 function-calling 选择工具并生成参数。

    - 模型不可用 / 参数未通过 Pydantic 校验 / 工具执行失败 → 回退确定性图调度；
    - 模型成功调用 screen_stocks / compare_stocks 时，结果直接进入状态并跳过重复计算。
    """
    parsed = _parsed(state)
    if parsed.intent == "unsupported":
        return {"tool_mode": "deterministic", "tool_call": None, "tool_call_result": None}
    llm = get_llm_client()
    if not llm.available:
        return {"tool_mode": "deterministic", "tool_call": None, "tool_call_result": None}
    call = llm.chat_with_tools(
        f"研究需求：{parsed.query}\n请从工具中选择最合适的一个并填写参数。",
        get_llm_tools(),
        system=TOOL_SYSTEM_PROMPT,
    )
    if not call:
        return {"tool_mode": "deterministic", "tool_call": None, "tool_call_result": None}
    result = _execute_tool_call(call)
    if result is None:
        return {"tool_mode": "deterministic", "tool_call": call, "tool_call_result": None}
    out: dict = {
        "tool_mode": "function_calling",
        "tool_call": call,
        "tool_call_result": result,
        "_retried": 0,
    }
    out.update(result.get("state", {}))
    return out


def _execute_tool_call(call: dict) -> dict | None:
    """校验并执行模型选择的工具；参数非法或执行失败返回 None（上层回退确定性）。"""
    name, arguments = call.get("name"), call.get("arguments") or {}
    validated = validate_tool_args(name, arguments)
    if validated is None:
        return None
    tools = _tools()
    try:
        if name == "screen_stocks":
            resp = tools.screen(validated)
            return {
                "summary": f"screen_stocks 命中 {resp.total} 只",
                "state": {
                    "screen_results": [i.model_dump() for i in resp.items],
                    "screen_notes": resp.notes,
                    "data_mode": resp.data_mode,
                },
            }
        if name == "search_stocks":
            res = tools.search_stocks(
                keyword=validated.get("keyword"),
                industry=validated.get("industry"),
                market=validated.get("market"),
            )
            return {"summary": f"search_stocks 返回 {len(res.data)} 只"}
        if name == "get_financial_metrics":
            res = tools.get_financial_metrics(validated["code"], years=validated.get("years", 3))
            return {"summary": f"get_financial_metrics 返回 {len(res.data)} 期"}
        if name == "get_company_announcements":
            res = tools.get_announcements(
                validated["code"], limit=validated.get("limit", 15),
                keyword=validated.get("keyword"), event_type=validated.get("event_type"),
            )
            return {"summary": f"get_company_announcements 返回 {len(res.data)} 条"}
        if name == "compare_stocks":
            from app.services.screener import ScreenerService

            comp = ScreenerService(_service()).compare(validated)
            return {
                "summary": f"compare_stocks 对比 {len(comp.rows)} 只",
                "state": {
                    "compare_rows": [r.model_dump() for r in comp.rows],
                    "compare_dimensions": [d.model_dump() for d in comp.dimensions],
                    "compare_trends": comp.trends,
                },
            }
    except Exception as exc:
        logger.warning("function-calling 工具执行失败: %s", exc)
        return None
    return None


# ---------- 节点 3：股票搜索 ----------
@traced_node(
    "stock_search", tool_name="search_stocks",
    input_fn=lambda s: f"行业={s.get('parsed', {}).get('industry')}, 市场={s.get('parsed', {}).get('markets')}, "
                       f"代码={s.get('parsed', {}).get('codes')}, 名称={s.get('parsed', {}).get('names')}",
    output_fn=lambda s: f"命中 {len(s.get('stocks', []))} 只",
)
def stock_search(state: dict) -> dict:
    parsed = _parsed(state)
    tools = _tools()
    stocks: list[dict] = list(state.get("stocks") or [])
    retried = 0

    if parsed.intent == "screen":
        keyword = parsed.industry or None
        for mkt in parsed.markets:
            res = tools.search_stocks(keyword=keyword, market=mkt)
            retried = max(retried, res.retried)
            for s in res.data:
                d = s.model_dump()
                if not any(x.get("code") == d["code"] for x in stocks):
                    stocks.append(d)
    else:
        # 通过代码/名称解析目标
        targets: list[str] = list(parsed.codes)
        if parsed.names and not targets:
            for name in parsed.names:
                res = tools.search_stocks(keyword=name)
                retried = max(retried, res.retried)
                for s in res.data[:3]:
                    if not any(x.get("code") == s.code for x in stocks):
                        stocks.append(s.model_dump())
        for code in targets:
            res = tools.get_profile(code)
            retried = max(retried, res.retried)
            if res.data:
                stocks.append(res.data.model_dump())
        # 名称全部匹配失败时兜底：尝试行业搜索
        if not stocks and parsed.industry:
            res = tools.search_stocks(industry=parsed.industry)
            retried = max(retried, res.retried)
            for s in res.data[:3]:
                stocks.append(s.model_dump())

    # 按意图限制数量
    if parsed.intent in ("screen", "stock_detail", "announcement", "compare"):
        cap = SCREEN_MAX_CANDIDATES if parsed.intent == "screen" else 5
        stocks = stocks[:cap]
    return {"stocks": stocks, "_retried": retried}


# ---------- 节点 4：财务数据获取 ----------
@traced_node(
    "fundamental_fetcher", tool_name="get_financial_metrics",
    input_fn=lambda s: f"目标={[x.get('code') for x in s.get('stocks', [])][:5]}, 周期={s.get('parsed', {}).get('period_years')}年",
    output_fn=lambda s: f"获取 {len(s.get('financials', {}))} 只股票财务摘要",
)
def fundamental_fetcher(state: dict) -> dict:
    parsed = _parsed(state)
    tools = _tools()
    financials: dict[str, Any] = dict(state.get("financials") or {})
    retried = 0

    if parsed.intent == "screen":
        # 筛选场景：只拉原始指标，交给 screener 节点计算（避免重复计算）
        codes = [x["code"] for x in state.get("stocks", [])]
        metrics_cache: dict[str, list] = dict(state.get("metrics_cache") or {})
        for code in codes[:SCREEN_MAX_CANDIDATES]:
            res = tools.get_financial_metrics(code, years=parsed.period_years)
            retried = max(retried, res.retried)
            metrics_cache[code] = [m.model_dump() for m in res.data]
        return {"metrics_cache": metrics_cache, "_retried": retried}

    # 个股/对比/公告场景：构建财务摘要
    from app.schemas.compare import CompareRequest
    from app.services.screener import ScreenerService

    screener = ScreenerService(_service())
    for stock in state.get("stocks", []):
        code = stock["code"]
        try:
            summary = screener.stock_financials(code, name=stock.get("name", ""), years=parsed.period_years)
            financials[code] = summary.model_dump()
        except Exception as exc:
            logger.warning("个股 %s 财务获取失败: %s", code, exc)

    if parsed.intent == "compare":
        codes = [s["code"] for s in state.get("stocks", [])][:5]
        if len(codes) >= 2:
            try:
                comp = screener.compare(CompareRequest(codes=codes, period_years=parsed.period_years))
                return {
                    "financials": financials,
                    "compare_rows": [r.model_dump() for r in comp.rows],
                    "compare_dimensions": [d.model_dump() for d in comp.dimensions],
                    "compare_trends": comp.trends,
                    "_retried": retried,
                }
            except Exception as exc:
                logger.warning("对比计算失败: %s", exc)
    return {"financials": financials, "_retried": retried}


# ---------- 节点 5：确定性筛选（仅 screen） ----------
@traced_node(
    "screener", tool_name="screen_stocks",
    input_fn=lambda s: "条件=" + "; ".join(f.describe() for f in _parsed(s).filters) or "无条件",
    output_fn=lambda s: f"筛选命中 {len(s.get('screen_results', []))} 只",
)
def screener(state: dict) -> dict:
    parsed = _parsed(state)
    from app.services.screener import ScreenerService

    screener = ScreenerService(_service())
    request = parsed.to_screen_request(limit=50)
    response = screener.screen(request)
    return {
        "screen_results": [i.model_dump() for i in response.items],
        "screen_notes": response.notes,
        "data_mode": response.data_mode,
    }


# ---------- 节点 6：公告检索 ----------
@traced_node(
    "announcement_search", tool_name="get_company_announcements",
    input_fn=lambda s: f"目标={[x.get('code') for x in s.get('stocks', [])][:5]}, 关键词={s.get('parsed', {}).get('announcement_keyword')}",
    output_fn=lambda s: f"共 {sum(len(v) for v in s.get('announcements', {}).values())} 条公告/新闻",
)
def announcement_search(state: dict) -> dict:
    parsed = _parsed(state)
    tools = _tools()
    announcements: dict[str, list] = dict(state.get("announcements") or {})
    retried = 0
    for stock in state.get("stocks", [])[:5]:
        code = stock["code"]
        res = tools.get_announcements(
            code, limit=15,
            keyword=parsed.announcement_keyword,
            event_type=parsed.announcement_event_type,
        )
        retried = max(retried, res.retried)
        announcements[code] = [a.model_dump() for a in res.data]
    return {"announcements": announcements, "_retried": retried}


# ---------- 节点 7：数据校验 ----------
@traced_node(
    "data_validator",
    input_fn=lambda s: f"意图={s.get('intent')}, 股票数={len(s.get('stocks', []))}",
    output_fn=lambda s: f"校验结论 {len(s.get('validation', []))} 条",
)
def data_validator(state: dict) -> dict:
    parsed = _parsed(state)
    warnings: list[str] = list(state.get("warnings") or [])
    validation: list[str] = list(state.get("validation") or [])
    data_mode = state.get("data_mode") or "mock"

    if parsed.intent == "screen":
        results = state.get("screen_results") or []
        if not results:
            validation.append("无筛选结果：候选集为空或条件过严。")
            warnings.append("未找到符合条件的股票，请放宽筛选条件。")
        else:
            validation.append(f"筛选完成，命中 {len(results)} 只，全部由确定性计算得出。")
    elif parsed.intent in ("stock_detail", "compare", "announcement"):
        if not state.get("stocks"):
            validation.append("未解析到目标股票，请检查公司名称或代码。")
            warnings.append("未找到目标股票：请确认公司名称/代码正确。")
    elif parsed.intent == "stock_detail":
        for code, fs in (state.get("financials") or {}).items():
            trends = fs.get("trends") or []
            if len(trends) < 2:
                validation.append(f"{code}：年度数据不足，可能影响趋势分析。")
            if fs.get("warning"):
                warnings.append(fs["warning"])
    elif parsed.intent == "compare":
        rows = state.get("compare_rows") or []
        if len(rows) < 2:
            validation.append("对比标的不足 2 只，对比结论可能不完整。")
    elif parsed.intent == "announcement":
        total = sum(len(v) for v in (state.get("announcements") or {}).values())
        if total == 0:
            validation.append("未检索到匹配公告。")
            warnings.append("未检索到相关公告，可尝试更换关键词或扩大时间范围。")

    if data_mode == "mock":
        validation.append("当前为演示数据模式（Mock），数据仅用于功能演示。")
    if state.get("errors"):
        validation.append(f"执行过程中出现 {len(state['errors'])} 个错误，报告基于部分数据生成。")

    return {"validation": validation, "warnings": warnings}


# ---------- 节点 8：报告生成 ----------
@traced_node(
    "report_generator", tool_name="LLMReport/模板报告",
    input_fn=lambda s: f"意图={s.get('intent')}",
    output_fn=lambda s: f"报告 {len(s.get('report') or '')} 字",
)
def report_generator(state: dict) -> dict:
    parsed = _parsed(state)
    # 为对比意图补充 compare_rows 到状态
    report = generate_report(parsed, state)
    return {"report": report}


# ---------- 节点 9：失败兜底 ----------
@traced_node(
    "fallback_handler",
    input_fn=lambda s: f"errors={s.get('errors')}",
    output_fn=lambda s: f"已降级处理，保留部分数据",
)
def fallback_handler(state: dict) -> dict:
    errors = state.get("errors") or []
    warnings = list(state.get("warnings") or [])
    validation = list(state.get("validation") or [])
    for e in errors:
        warnings.append(f"部分工具执行失败：{e[:120]}")
    validation.append("已启用 fallback_handler：基于可用部分数据继续生成报告。")
    return {"warnings": warnings, "validation": validation}

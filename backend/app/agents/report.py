"""报告生成：LLM 优先，模板确定性兜底。

模板报告完全由真实数据驱动；LLM 报告只允许引用传入 context 中的数据，
prompt 中明确禁止编造数字、日期与引用。
"""
from __future__ import annotations

import json
from typing import Any

from app.schemas.parse import ParsedQuery
from app.services.llm import get_llm_client

DISCLAIMER = "> 免责声明：本报告由系统基于公开演示数据自动生成，仅用于研究演示，不构成任何投资建议。"


def _fmt(v: Any, unit: str = "", nd: int = 2) -> str:
    if v is None:
        return "—"
    try:
        f = float(v)
        return f"{f:,.{nd}f}{unit}"
    except (TypeError, ValueError):
        return str(v)


def _pct(v: Any) -> str:
    return _fmt(v, "%")


def _rows_to_md(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for r in rows:
        cells = [_fmt(c) for c in r]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def template_report(parsed: ParsedQuery, state: dict) -> str:
    intent = parsed.intent
    parts: list[str] = []
    if intent == "unsupported":
        parts.append(f"## 无法处理该请求\n\n{parsed.unsupported_reason or '该请求超出本系统研究范围。'}")
        parts.append(
            "本系统仅提供基本面研究与数据检索，**不提供股价预测、买卖建议或自动交易**。"
        )
        parts.append(DISCLAIMER)
        return "\n\n".join(parts)

    parts.append(f"## 研究问题\n\n{parsed.query}")
    parts.append(f"**解析意图**：{intent}；**数据模式**：{state.get('data_mode', 'mock')}")

    if state.get("plan"):
        parts.append("## 执行计划\n\n" + "\n".join(f"{i + 1}. {p}" for i, p in enumerate(state["plan"])))

    if intent == "screen":
        parts.append(_screen_section(parsed, state))
    elif intent == "stock_detail":
        parts.append(_detail_section(state))
    elif intent == "compare":
        parts.append(_compare_section(state))
    elif intent == "announcement":
        parts.append(_announcement_section(state))

    warnings = state.get("warnings") or []
    if warnings:
        parts.append("## 数据提示\n\n" + "\n".join(f"- {w}" for w in warnings))
    errors = state.get("errors") or []
    if errors:
        parts.append("## 执行告警\n\n" + "\n".join(f"- {e}" for e in errors))
    parts.append(DISCLAIMER)
    return "\n\n".join(parts)


def _screen_section(parsed: ParsedQuery, state: dict) -> str:
    results = state.get("screen_results") or []
    if not results:
        return "## 筛选结果\n\n未找到符合条件的股票。建议放宽条件（如扩大市场范围、降低阈值或减少条件数量）。"
    rows = [
        [r.get("name"), r.get("code"), r.get("industry"), r.get("roe"), r.get("revenue_growth"),
         r.get("debt_ratio"), r.get("pe"), r.get("fundamental_score")]
        for r in results[:20]
    ]
    md = _rows_to_md(
        ["公司", "代码", "行业", "ROE(%)", "营收增速(%)", "资产负债率(%)", "PE(TTM)", "综合评分"],
        rows,
    )
    return f"## 筛选结果（共 {len(results)} 只，展示前 {min(20, len(results))} 只）\n\n{md}"


def _detail_section(state: dict) -> str:
    financials = state.get("financials") or {}
    parts: list[str] = []
    for code, fs in financials.items():
        parts.append(f"### {fs.get('name') or code}（{code}）")
        if fs.get("warning"):
            parts.append(f"- ⚠️ {fs['warning']}")
        valuation = fs.get("latest_valuation") or {}
        if valuation:
            parts.append(
                f"- 估值：PE(TTM)={_fmt(valuation.get('pe_ttm'))}，PB={_fmt(valuation.get('pb'))}，"
                f"总市值={_fmt(valuation.get('total_market_cap'), '亿元')}"
            )
        trends = fs.get("trends") or []
        if trends:
            rows = [
                [t.get("label"), t.get("revenue"), t.get("revenue_yoy"), t.get("net_profit"),
                 t.get("net_profit_yoy"), t.get("roe"), t.get("gross_margin"), t.get("debt_ratio"),
                 t.get("operating_cash_flow")]
                for t in trends[:5]
            ]
            parts.append(
                _rows_to_md(
                    ["年度", "营收(亿)", "营收增速(%)", "净利润(亿)", "净利增速(%)", "ROE(%)",
                     "毛利率(%)", "负债率(%)", "经营现金流(亿)"],
                    rows,
                )
            )
    anns = state.get("announcements") or {}
    for code, items in anns.items():
        if items:
            rows = [[a.get("announce_date"), a.get("event_type"), a.get("title")] for a in items[:8]]
            parts.append(f"### {code} 近期公告\n\n" + _rows_to_md(["日期", "类型", "标题"], rows))
    if not parts:
        return "## 个股研究\n\n未获取到有效数据。"
    return "\n\n".join(parts)


def _compare_section(state: dict) -> str:
    rows = state.get("compare_rows") or []
    if not rows:
        return "## 多股对比\n\n对比数据缺失。"
    md = _rows_to_md(
        ["公司", "代码", "PE", "PB", "市值(亿)", "营收增速(%)", "净利增速(%)", "ROE(%)",
         "毛利率(%)", "负债率(%)", "经营现金流(亿)", "现金流/净利"],
        [
            [r.get("name"), r.get("code"), r.get("pe"), r.get("pb"), r.get("total_market_cap"),
             r.get("revenue_growth"), r.get("net_profit_growth"), r.get("roe"),
             r.get("gross_margin"), r.get("debt_ratio"), r.get("operating_cash_flow"),
             r.get("ocf_to_net_profit")]
            for r in rows
        ],
    )
    return f"## 多股对比（统一口径：近3年年报）\n\n{md}"


def _announcement_section(state: dict) -> str:
    anns = state.get("announcements") or {}
    if not anns:
        return "## 公告与新闻\n\n未检索到相关公告。"
    parts: list[str] = []
    for code, items in anns.items():
        rows = [[a.get("announce_date"), a.get("event_type"), a.get("title"),
                 (a.get("content_summary") or "")[:80]] for a in items[:15]]
        parts.append(f"### {code}\n\n" + _rows_to_md(["日期", "类型", "标题", "摘要"], rows))
    parts.append(
        "> 提示：公告与新闻反映公司经营事件，**不能仅凭时间接近认定其导致股价变化**，"
        "股价受多重因素影响，本系统不做归因断言。"
    )
    return "\n\n".join(parts)


def generate_report(parsed: ParsedQuery, state: dict) -> str:
    """LLM 优先，模板兜底。"""
    llm = get_llm_client()
    if llm.available:
        context = {
            "parsed_query": parsed.model_dump(),
            "data_mode": state.get("data_mode", "mock"),
            "screen_results": state.get("screen_results", [])[:20],
            "financials": state.get("financials", {}),
            "announcements": state.get("announcements", {}),
            "warnings": state.get("warnings", []),
            "errors": state.get("errors", []),
        }
        report = llm.generate_report(context)
        if report:
            return report + "\n\n" + DISCLAIMER
    return template_report(parsed, state)

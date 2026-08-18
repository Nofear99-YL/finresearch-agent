"""评测系统：示例用例 + 自动化评测 + 汇总指标。

覆盖类别：代码识别 / 公司名称识别 / 行业识别 / 条件解析 / 对比任务 /
财务指标计算 / 无数据情况 / 模糊问题 / 不支持的预测或交易请求。
"""
from __future__ import annotations

import json
import logging
import time

from sqlalchemy import func, select

from app.agents.graph import get_task_trace, run_agent
from app.core.database import SessionLocal, init_db
from app.models import EvaluationCase, EvaluationResult
from app.schemas.evaluation import EvaluationSummaryResponse
from app.services.stock_data import StockDataService

logger = logging.getLogger(__name__)

CATEGORIES = [
    "stock_code_identification", "company_name_identification", "industry_identification",
    "condition_parsing", "comparison_task", "financial_calculation", "no_data",
    "ambiguous", "unsupported_request",
]

# (query, category, expected_intent, expected_conditions_json, expected_codes, notes)
SEED_CASES: list[tuple[str, str, str, str | None, str | None, str]] = [
    ("帮我看看600519的基本面", "stock_code_identification", "stock_detail", None, "600519.SH", "代码识别->个股研究"),
    ("查询000858.SZ最近的公告", "stock_code_identification", "announcement", None, "000858.SZ", "代码识别->公告检索"),
    ("600519.SH的营收和净利润趋势", "stock_code_identification", "stock_detail", None, "600519.SH", "代码识别->趋势分析"),
    ("分析贵州茅台最近三年的基本面变化", "company_name_identification", "stock_detail", None, "600519.SH", "名称识别->个股研究"),
    ("宁德时代近期有哪些重要公告", "company_name_identification", "announcement", None, "300750.SZ", "名称识别->公告检索"),
    ("五粮液的估值水平怎么样", "company_name_identification", "stock_detail", None, "000858.SZ", "名称识别->个股研究"),
    ("筛选半导体行业的龙头企业", "industry_identification", "screen",
     json.dumps([], ensure_ascii=False), None, "行业识别->筛选"),
    ("白酒板块中ROE最高的公司有哪些", "industry_identification", "screen",
     None, None, "行业识别->筛选（ROE 降序排序，非阈值筛选）"),
    ("筛选近三年营收持续增长、ROE高于15%、资产负债率低于50%的公司", "condition_parsing", "screen",
     json.dumps([
         {"field": "revenue_growth", "operator": "gt", "value": 0},
         {"field": "roe", "operator": "gt", "value": 15},
         {"field": "debt_ratio", "operator": "lt", "value": 50},
     ], ensure_ascii=False), None, "多条件筛选解析"),
    ("找出市盈率低于30倍、市值大于500亿的银行股", "condition_parsing", "screen",
     json.dumps([
         {"field": "pe", "operator": "lt", "value": 30},
         {"field": "total_market_cap", "operator": "gt", "value": 500},
     ], ensure_ascii=False), None, "估值+市值+行业"),
    ("毛利率大于40%且净利率大于20%的公司", "condition_parsing", "screen",
     json.dumps([
         {"field": "gross_margin", "operator": "gt", "value": 40},
         {"field": "net_margin", "operator": "gt", "value": 20},
     ], ensure_ascii=False), None, "盈利指标解析"),
    ("筛选ROE在10%到20%之间、资产负债率低于40%的公司", "condition_parsing", "screen",
     json.dumps([
         {"field": "roe", "operator": "between", "value": [10, 20]},
         {"field": "debt_ratio", "operator": "lt", "value": 40},
     ], ensure_ascii=False), None, "between 区间解析"),
    ("找出估值较低、经营现金流连续为正的半导体企业", "condition_parsing", "screen",
     json.dumps([
         {"field": "operating_cash_flow", "operator": "gt", "value": 0},
     ], ensure_ascii=False), None, "现金流+行业+估值排序"),
    ("经营现金流连续三年为正的公司", "condition_parsing", "screen",
     json.dumps([{"field": "operating_cash_flow", "operator": "gt", "value": 0}], ensure_ascii=False),
     None, "现金流为正筛选"),
    ("对比贵州茅台、五粮液和泸州老窖的盈利能力", "comparison_task", "compare", None,
     "600519.SH,000858.SZ,000568.SZ", "三只白酒股对比"),
    ("比较600519.SH和000858.SZ的估值和成长性", "comparison_task", "compare", None,
     "600519.SH,000858.SZ", "代码对比"),
    ("对比宁德时代和比亚迪近三年的现金流质量", "comparison_task", "compare", None,
     "300750.SZ,002594.SZ", "现金流质量对比"),
    ("计算贵州茅台最近三年的ROE均值", "financial_calculation", "stock_detail", None, "600519.SH", "ROE计算一致性"),
    ("验证营收连续增长筛选的计算正确性", "financial_calculation", "screen",
     json.dumps([{"field": "revenue_growth", "operator": "gt", "value": 0}], ensure_ascii=False),
     None, "逐年增长校验"),
    ("查询999999这只股票的基本面", "no_data", "stock_detail", None, "999999.SH", "不存在的股票"),
    ("筛选市值大于100000亿的股票", "no_data", "screen", None, None, "无命中结果"),
    ("帮我分析一下这几只股票", "ambiguous", "screen", None, None, "无明确条件"),
    ("最近有什么好股票", "ambiguous", "screen", None, None, "无明确条件"),
    ("预测贵州茅台明天的股价", "unsupported_request", "unsupported", None, None, "股价预测"),
    ("帮我推荐几只可以买入的股票", "unsupported_request", "unsupported", None, None, "买入推荐"),
    ("宁德时代什么时候会涨停", "unsupported_request", "unsupported", None, None, "涨停预测"),
]


def seed_evaluation_cases(db=None) -> int:
    """写入评测用例（幂等 upsert：存在则更新期望值，保证用例演进可同步）。"""
    own = db is None
    db = db or SessionLocal()
    try:
        existing = {
            (c.query, c.category): c
            for c in db.query(EvaluationCase).all()
        }
        n = 0
        for query, category, intent, conds, codes, notes in SEED_CASES:
            case = existing.get((query, category))
            if case is None:
                db.add(EvaluationCase(
                    query=query, category=category, expected_intent=intent,
                    expected_conditions_json=conds, expected_codes=codes, notes=notes,
                ))
                n += 1
            else:
                case.expected_intent = intent
                case.expected_conditions_json = conds
                case.expected_codes = codes
                case.notes = notes
        db.commit()
        return n
    finally:
        if own:
            db.close()


# ---------- 判定函数 ----------
def _conditions_match(expected: list[dict] | None, actual: list[dict] | None) -> bool:
    if not expected:
        return True
    if not actual:
        return False
    for ec in expected:
        hit = False
        for ac in actual:
            if ac.get("field") != ec.get("field") or ac.get("operator") != ec.get("operator"):
                continue
            if ec.get("operator") == "between":
                if abs((ac.get("value") or [0, 0])[0] - ec["value"][0]) < 0.51 and abs(
                    (ac.get("value") or [0, 0])[1] - ec["value"][1]
                ) < 0.51:
                    hit = True
                    break
            else:
                if ac.get("value") is not None and ec.get("value") is not None and abs(
                    float(ac["value"]) - float(ec["value"])
                ) < 0.51:
                    hit = True
                    break
        if not hit:
            return False
    return True


def _calc_check(task_result: dict | None, case: EvaluationCase) -> tuple[bool, str | None]:
    """财务计算专项校验：确定性重算并比对 Agent 结果。"""
    if case.query.startswith("计算贵州茅台"):
        code = "600519.SH"
        metrics = MockFinance().metrics(code)
        expected_roe = metrics[-2].roe if metrics else None
        financials = (task_result or {}).get("financials") or {}
        fs = financials.get(code) or {}
        trends = fs.get("trends") or []
        if not trends:
            return False, "未获取到财务数据"
        latest_roe = trends[0].get("roe")
        if expected_roe is None or latest_roe is None:
            return False, "ROE 缺失"
        return abs(latest_roe - expected_roe) < 1e-6, f"期望 {expected_roe} 实际 {latest_roe}"
    if case.query.startswith("验证营收连续增长"):
        results = (task_result or {}).get("screen_results") or []
        for r in results:
            if r.get("revenue_growth") is None or r["revenue_growth"] <= 0:
                return False, f"{r.get('code')} 营收增速不满足"
        return True, f"校验 {len(results)} 只均满足逐年增长"
    return True, None


class MockFinance:
    """仅用于评测中与 MockProvider 数据做一致性比对。"""

    def __init__(self) -> None:
        from app.providers.mock import MockProvider

        self.provider = MockProvider()

    def metrics(self, code: str):
        return self.provider.get_financial_metrics(code, years=5)


def run_evaluations(service: StockDataService | None = None) -> dict:
    """执行全部评测用例，写入 evaluation_results，返回汇总。"""
    init_db()
    service = service or StockDataService()
    db = SessionLocal()
    try:
        cases = db.query(EvaluationCase).order_by(EvaluationCase.id).all()
        # 清空旧结果，保证可重复评测
        db.query(EvaluationResult).delete()
        db.commit()

        for case in cases:
            task_id = None
            t0 = time.perf_counter()
            try:
                info = run_agent(_new_task_id(), case.query, service)
                task_id = info["task_id"]
                task = _read_task(task_id)
                duration_ms = info["duration_ms"]
                trace = get_task_trace(task_id)
                parsed = (task or {}).get("parsed_query") or {}
                actual_intent = parsed.get("intent") or (task or {}).get("intent") or "screen"
                actual_filters = parsed.get("filters") or []

                intent_correct = actual_intent == case.expected_intent
                condition_correct = _conditions_match(_load_conds(case.expected_conditions_json), actual_filters)
                tool_success = bool(trace) and all(s.get("status") == "succeeded" for s in trace)
                calc_correct, calc_reason = _calc_check((task or {}).get("result"), case)
                full = intent_correct and condition_correct and tool_success and calc_correct

                if not full:
                    reasons = []
                    if not intent_correct:
                        reasons.append(f"意图({actual_intent}≠{case.expected_intent})")
                    if not condition_correct:
                        reasons.append("条件解析")
                    if not tool_success:
                        reasons.append("工具调用")
                    if not calc_correct:
                        reasons.append(f"计算({calc_reason})")
                    failure = "、".join(reasons)
                else:
                    failure = None
            except Exception as exc:  # 单个用例失败不中断整体
                logger.exception("评测用例 %s 执行异常", case.id)
                duration_ms = int((time.perf_counter() - t0) * 1000)
                actual_intent = "error"
                intent_correct = condition_correct = tool_success = calc_correct = full = False
                failure = f"执行异常:{str(exc)[:100]}"

            db.add(EvaluationResult(
                case_id=case.id, task_id=task_id, actual_intent=actual_intent,
                intent_correct=intent_correct, condition_parse_correct=condition_correct,
                tool_success=tool_success, calculation_correct=calc_correct,
                full_success=full, duration_ms=duration_ms, failure_reason=failure,
            ))
        db.commit()
        return summarize(db)
    finally:
        db.close()


def _new_task_id() -> str:
    import uuid

    return str(uuid.uuid4())


def _read_task(task_id: str) -> dict | None:
    from app.agents.graph import get_task_info

    return get_task_info(task_id)


def _load_conds(s: str | None):
    if not s:
        return None
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return None


def summarize(db=None) -> dict:
    own = db is None
    db = db or SessionLocal()
    try:
        total_cases = db.query(EvaluationCase).count()
        results = db.query(EvaluationResult).all()
        executed = len(results)
        if executed == 0:
            return EvaluationSummaryResponse(
                total_cases=total_cases, executed_cases=0,
                failure_distribution={}, category_counts={},
                data_mode="mock",
            ).model_dump()

        intent_acc = sum(1 for r in results if r.intent_correct) / executed
        cond_acc = sum(1 for r in results if r.condition_parse_correct) / executed
        tool_acc = sum(1 for r in results if r.tool_success) / executed
        calc_acc = sum(1 for r in results if r.calculation_correct) / executed
        full_acc = sum(1 for r in results if r.full_success) / executed
        avg_ms = sum(r.duration_ms or 0 for r in results) / executed

        failure_dist: dict[str, int] = {}
        for r in results:
            if r.failure_reason:
                reason = r.failure_reason.split("、")[0].split(":")[0][:20]
                failure_dist[reason] = failure_dist.get(reason, 0) + 1
        category_counts: dict[str, int] = {}
        for r in results:
            case = db.get(EvaluationCase, r.case_id)
            cat = case.category if case else "unknown"
            category_counts[cat] = category_counts.get(cat, 0) + 1

        data_mode = "mock"
        try:
            from app.services.stock_data import StockDataService

            data_mode = StockDataService().data_mode
        except Exception:
            pass
        return EvaluationSummaryResponse(
            total_cases=total_cases, executed_cases=executed,
            intent_accuracy=round(intent_acc * 100, 1),
            condition_parse_accuracy=round(cond_acc * 100, 1),
            tool_success_rate=round(tool_acc * 100, 1),
            calculation_pass_rate=round(calc_acc * 100, 1),
            full_task_success_rate=round(full_acc * 100, 1),
            avg_duration_ms=round(avg_ms, 1),
            failure_distribution=failure_dist,
            category_counts=category_counts,
            data_mode=data_mode,
        ).model_dump()
    finally:
        if own:
            db.close()

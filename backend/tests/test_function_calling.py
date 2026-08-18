"""Function-calling 工具声明与参数校验测试。

不依赖真实模型 Key：验证工具 Schema 结构、参数二次校验、
以及未配置 Key 时 Agent 自动回退确定性图调度。
"""
from __future__ import annotations

import pytest

from app.schemas.compare import CompareRequest
from app.schemas.screen import ScreenRequest
from app.tools.schemas import get_llm_tools, validate_tool_args


def test_tool_schemas_structure():
    tools = get_llm_tools()
    names = [t["function"]["name"] for t in tools]
    assert names == [
        "search_stocks", "screen_stocks", "get_financial_metrics",
        "get_company_announcements", "compare_stocks",
    ]
    for t in tools:
        assert t["type"] == "function"
        assert t["function"]["parameters"]["type"] == "object"
        assert "properties" in t["function"]["parameters"]


def test_screen_args_valid():
    args = {
        "markets": ["SH", "SZ"],
        "period_years": 3,
        "filters": [
            {"field": "roe", "operator": "gte", "value": 15},
            {"field": "debt_ratio", "operator": "lt", "value": 50},
        ],
        "sort_by": "fundamental_score",
        "descending": True,
        "limit": 30,
    }
    req = validate_tool_args("screen_stocks", args)
    assert isinstance(req, ScreenRequest)
    assert req.filters[0].value == 15


def test_screen_args_invalid_rejected():
    """模型生成非法字段/运算符必须被拒绝，不能带病执行。"""
    bad_field = validate_tool_args(
        "screen_stocks",
        {"markets": ["SH"], "period_years": 2, "filters": [{"field": "magic_ratio", "operator": "gt", "value": 1}]},
    )
    assert bad_field is None
    bad_op = validate_tool_args(
        "screen_stocks",
        {"markets": ["SH"], "period_years": 2, "filters": [{"field": "roe", "operator": "like", "value": 1}]},
    )
    assert bad_op is None
    bad_between = validate_tool_args(
        "screen_stocks",
        {"markets": ["SH"], "period_years": 2, "filters": [{"field": "roe", "operator": "between", "value": 15}]},
    )
    assert bad_between is None


def test_compare_args_validation():
    req = validate_tool_args("compare_stocks", {"codes": ["600519.SH", "000858.SZ"], "period_years": 3})
    assert isinstance(req, CompareRequest)
    # 少于 2 只被拒绝
    assert validate_tool_args("compare_stocks", {"codes": ["600519.SH"]}) is None
    # 非法代码被拒绝
    assert validate_tool_args("compare_stocks", {"codes": ["abc", "000858.SZ"]}) is None


def test_loose_tools_required_fields():
    assert validate_tool_args("get_financial_metrics", {"years": 3}) is None  # 缺 code
    assert validate_tool_args("get_company_announcements", {"code": "300750.SZ", "limit": 10}) is not None
    assert validate_tool_args("unknown_tool", {}) is None


def test_agent_function_calling_fallback(service):
    """未配置模型 Key 时，tool_router 自动回退确定性调度，全流程仍然成功。"""
    import uuid

    from app.agents.graph import get_task_info, get_task_trace, run_agent

    task_id = str(uuid.uuid4())
    info = run_agent(task_id, "筛选近三年营收持续增长、ROE高于15%的公司", service)
    assert info["status"] == "succeeded"
    task = get_task_info(task_id)
    assert task["result"]["tool_mode"] == "deterministic"
    assert len(task["result"]["screen_results"]) >= 1
    steps = get_task_trace(task_id)
    names = [s["node_name"] for s in steps]
    assert "tool_router" in names
    tool_router_step = next(s for s in steps if s["node_name"] == "tool_router")
    assert tool_router_step["status"] == "succeeded"
    assert "确定性" in (tool_router_step["output_summary"] or "")


def test_agent_unsupported_skips_function_calling(service):
    """不支持请求不触发 function-calling，直接走拒绝分支。"""
    import uuid

    from app.agents.graph import get_task_info, get_task_trace, run_agent

    task_id = str(uuid.uuid4())
    info = run_agent(task_id, "预测贵州茅台明天的股价", service)
    assert info["status"] == "succeeded"
    task = get_task_info(task_id)
    assert task["intent"] == "unsupported"
    assert task["result"]["tool_mode"] == "deterministic"

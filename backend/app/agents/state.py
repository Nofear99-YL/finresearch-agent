"""Agent 状态定义（LangGraph TypedDict）。"""
from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    # 输入
    query: str
    task_id: str

    # 解析结果
    parsed: dict | None          # ParsedQuery 序列化
    intent: str                  # screen / stock_detail / compare / announcement / unsupported
    plan: list[str]

    # 工具调度模式
    tool_mode: str               # deterministic（确定性图调度）/ function_calling（模型选工具）
    tool_call: dict | None       # 模型生成的 {name, arguments}
    tool_call_result: dict | None  # 工具执行结果（用于轨迹展示）

    # 数据
    stocks: list[dict]           # StockInfo 序列化
    screen_results: list[dict]   # 筛选结果行
    screen_notes: list[str]      # 筛选口径说明
    metrics_cache: dict[str, list]  # code -> 原始财务指标（筛选中间态）
    financials: dict[str, Any]   # code -> FinancialSummary 序列化
    announcements: dict[str, list[dict]]
    compare_rows: list[dict]         # 对比行
    compare_dimensions: list[dict]   # 五维对比
    compare_trends: dict[str, list]  # code -> 年度趋势
    validation: list[str]        # 校验结论

    # 报告与诊断
    report: str
    warnings: list[str]
    errors: list[str]
    data_mode: str

    # 节点执行记录（内存副本 + 持久化到 agent_steps）
    trace: list[dict]

    # 附加上下文
    extra: dict[str, Any]

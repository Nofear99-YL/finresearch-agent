"""评测相关 Schema。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class EvaluationSummaryResponse(BaseModel):
    total_cases: int = 0
    executed_cases: int = 0
    intent_accuracy: float = 0.0            # 意图识别准确率
    condition_parse_accuracy: float = 0.0   # 条件解析准确率
    tool_success_rate: float = 0.0          # 工具调用成功率
    calculation_pass_rate: float = 0.0      # 财务计算测试通过率
    full_task_success_rate: float = 0.0     # 完整任务成功率
    avg_duration_ms: float = 0.0            # 平均执行时间
    failure_distribution: dict[str, int] = Field(default_factory=dict)  # 失败原因 -> 次数
    category_counts: dict[str, int] = Field(default_factory=dict)
    data_mode: str = "mock"


class EvaluationCaseView(BaseModel):
    id: int
    query: str
    category: str
    expected_intent: str = ""
    notes: str | None = None
    last_result: dict | None = None


class EvaluationCaseList(BaseModel):
    items: list[EvaluationCaseView] = Field(default_factory=list)
    total: int = 0

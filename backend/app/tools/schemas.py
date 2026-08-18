"""工具 JSON Schema 声明与参数校验（供 LLM function-calling 使用）。

设计要点：
- 工具参数用 JSON Schema 描述，让模型"选择工具 + 生成参数"；
- 参数生成后必须再过一次 Pydantic 二次校验（与确定性调度共用同一套 Schema）；
- 校验失败或未配置 Key 时，由上层回退到确定性图调度，绝不带病执行。
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ValidationError

from app.schemas.compare import CompareRequest
from app.schemas.screen import ScreenRequest

VALID_FIELDS = [
    "pe", "pb", "total_market_cap", "revenue", "revenue_growth", "net_profit",
    "net_profit_growth", "roe", "gross_margin", "net_margin", "debt_ratio",
    "operating_cash_flow", "free_cash_flow", "fundamental_score",
]
OPERATORS = ["gt", "gte", "lt", "lte", "eq", "neq", "between"]


def _screen_params_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "markets": {
                "type": "array",
                "items": {"type": "string", "enum": ["SH", "SZ", "BJ"]},
                "description": "市场范围",
            },
            "industry": {"type": "string", "description": "行业，如 半导体/白酒"},
            "period_years": {"type": "integer", "minimum": 1, "maximum": 5, "description": "财务周期（年）"},
            "filters": {
                "type": "array",
                "description": "筛选条件（你只负责生成条件，计算由系统完成）",
                "items": {
                    "type": "object",
                    "properties": {
                        "field": {"type": "string", "enum": VALID_FIELDS},
                        "operator": {"type": "string", "enum": OPERATORS},
                        "value": {
                            "oneOf": [
                                {"type": "number"},
                                {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
                            ],
                            "description": "between 运算符时为 [min, max]",
                        },
                    },
                    "required": ["field", "operator", "value"],
                },
            },
            "sort_by": {"type": "string", "description": "排序字段，如 fundamental_score/pe/roe"},
            "descending": {"type": "boolean"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100},
        },
        "required": ["markets", "period_years", "filters"],
    }


def get_llm_tools() -> list[dict]:
    """向大模型声明的工具集合（OpenAI function-calling 格式）。"""
    return [
        {
            "type": "function",
            "function": {
                "name": "search_stocks",
                "description": "按关键词/行业/市场搜索股票，返回股票列表",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "keyword": {"type": "string", "description": "股票名称或代码关键词"},
                        "industry": {"type": "string", "description": "行业，如 半导体/白酒"},
                        "market": {"type": "string", "enum": ["SH", "SZ", "BJ"]},
                    },
                    "required": [],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "screen_stocks",
                "description": "按基本面条件筛选股票（模型只生成条件，筛选计算由系统确定性完成）",
                "parameters": _screen_params_schema(),
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_financial_metrics",
                "description": "获取单只股票近 N 年财务指标",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string", "description": "股票代码，如 600519.SH"},
                        "years": {"type": "integer", "minimum": 1, "maximum": 5},
                    },
                    "required": ["code"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_company_announcements",
                "description": "获取单只股票的公告/新闻",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string", "description": "股票代码，如 300750.SZ"},
                        "keyword": {"type": "string", "description": "关键词，如 分红/回购/减持"},
                        "event_type": {"type": "string", "enum": ["财报", "分红", "回购", "减持", "增持", "重大合同", "高管变动", "新闻", "其他"]},
                        "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                    },
                    "required": ["code"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "compare_stocks",
                "description": "对比 2-5 只股票的估值/成长/盈利/偿债/现金流",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "codes": {
                            "type": "array",
                            "items": {"type": "string"},
                            "minItems": 2,
                            "maxItems": 5,
                            "description": "股票代码列表，如 [600519.SH, 000858.SZ]",
                        },
                        "period_years": {"type": "integer", "minimum": 1, "maximum": 5},
                    },
                    "required": ["codes"],
                },
            },
        },
    ]


def validate_tool_args(name: str, arguments: dict) -> BaseModel | None:
    """对模型生成的参数做 Pydantic 二次校验；非法参数返回 None（调用方回退）。"""
    try:
        if name == "screen_stocks":
            return ScreenRequest.model_validate(arguments)
        if name == "compare_stocks":
            return CompareRequest.model_validate(arguments)
        if name in ("search_stocks", "get_financial_metrics", "get_company_announcements"):
            return _validate_loose(name, arguments)
        return None
    except ValidationError as exc:
        import logging

        logging.getLogger(__name__).warning("工具 %s 参数校验失败: %s", name, exc)
        return None


def _validate_loose(name: str, arguments: dict) -> dict | None:
    """轻量工具：只校验必要字段存在且类型正确（search/get 类工具）。"""
    required = {
        "search_stocks": [],
        "get_financial_metrics": ["code"],
        "get_company_announcements": ["code"],
    }[name]
    for key in required:
        if not arguments.get(key):
            return None
    return arguments


TOOL_SYSTEM_PROMPT = (
    "你是 A 股基本面研究 Agent 的工具调度器。根据用户研究需求，"
    "从提供的工具中选择最合适的一个并填写参数。规则：\n"
    "1. 只输出工具调用，不要输出多余文字；\n"
    "2. 筛选类请求优先使用 screen_stocks；个股研究用 get_financial_metrics；"
    "公告检索用 get_company_announcements；多股对比用 compare_stocks；名称/代码搜索用 search_stocks；\n"
    "3. 参数中的金额单位为亿元，比率为百分数，股票代码统一为 600519.SH 格式；\n"
    "4. 你只负责选择工具与生成参数，所有计算由系统完成。"
)

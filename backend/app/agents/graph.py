"""LangGraph 有状态工作流 + 任务执行与持久化。

图结构：
START -> intent_parser -> planner -> stock_search
  -> (按意图分支)
     screen      -> fundamental_fetcher -> screener -> data_validator
     stock_detail-> fundamental_fetcher -> announcement_search -> data_validator
     compare     -> fundamental_fetcher -> data_validator
     announcement-> announcement_search -> data_validator
     unsupported -> report_generator
  data_validator -> (有错误) fallback_handler -> report_generator
                 -> (无错误) report_generator
  report_generator -> END
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime

from langgraph.graph import END, START, StateGraph

from app.agents import nodes
from app.agents.state import AgentState
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import AgentStep, AgentTask
from app.services.stock_data import StockDataService
from app.tools.stock_tools import StockTools

logger = logging.getLogger(__name__)


def _route_by_intent(state: AgentState) -> str:
    intent = state.get("intent", "screen")
    if intent == "screen":
        return "fundamental_fetcher"
    if intent == "stock_detail":
        return "fundamental_fetcher"
    if intent == "compare":
        return "fundamental_fetcher"
    if intent == "announcement":
        return "announcement_search"
    return "report_generator"  # unsupported


def _route_after_fetcher(state: AgentState) -> str:
    intent = state.get("intent", "screen")
    if intent == "screen":
        return "screener"
    if intent == "stock_detail":
        return "announcement_search"
    if intent == "compare":
        return "data_validator"
    return "data_validator"


def _route_after_errors(state: AgentState) -> str:
    if state.get("errors"):
        return "fallback_handler"
    return "report_generator"


def _route_after_tool_router(state: AgentState) -> str:
    """function-calling 成功且已产出筛选/对比结果 → 直接进入数据校验；
    否则回退确定性调度（stock_search → …）。"""
    if state.get("tool_mode") == "function_calling":
        if state.get("screen_results") or state.get("compare_rows"):
            return "data_validator"
    return "stock_search"


def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("intent_parser", nodes.intent_parser)
    graph.add_node("planner", nodes.planner)
    graph.add_node("tool_router", nodes.tool_router)
    graph.add_node("stock_search", nodes.stock_search)
    graph.add_node("fundamental_fetcher", nodes.fundamental_fetcher)
    graph.add_node("screener", nodes.screener)
    graph.add_node("announcement_search", nodes.announcement_search)
    graph.add_node("data_validator", nodes.data_validator)
    graph.add_node("report_generator", nodes.report_generator)
    graph.add_node("fallback_handler", nodes.fallback_handler)

    graph.add_edge(START, "intent_parser")
    graph.add_edge("intent_parser", "planner")
    graph.add_edge("planner", "tool_router")
    graph.add_conditional_edges("tool_router", _route_after_tool_router)
    graph.add_conditional_edges("stock_search", _route_by_intent)
    graph.add_conditional_edges("fundamental_fetcher", _route_after_fetcher)
    graph.add_edge("screener", "data_validator")
    graph.add_edge("announcement_search", "data_validator")
    graph.add_conditional_edges("data_validator", _route_after_errors)
    graph.add_edge("fallback_handler", "report_generator")
    graph.add_edge("report_generator", END)

    return graph.compile()


def run_agent(task_id: str, query: str, service: StockDataService | None = None) -> dict:
    """同步执行一次 Agent 任务，结果持久化到 agent_tasks / agent_steps。"""
    service = service or StockDataService()
    settings = get_settings()
    graph = build_graph()

    initial: AgentState = {
        "query": query,
        "task_id": task_id,
        "parsed": None,
        "intent": "screen",
        "plan": [],
        "tool_mode": "deterministic",
        "tool_call": None,
        "tool_call_result": None,
        "stocks": [],
        "screen_results": [],
        "financials": {},
        "announcements": {},
        "validation": [],
        "warnings": [],
        "errors": [],
        "data_mode": service.data_mode,
        "trace": [],
        "extra": {},
    }

    token = nodes.set_runtime(service)  # 注入运行时上下文（不进入 LangGraph 状态）
    t0 = time.perf_counter()
    try:
        final_state = graph.invoke(initial)
        duration_ms = int((time.perf_counter() - t0) * 1000)
        status = "succeeded"
        error = None
    except Exception as exc:  # 图级异常
        duration_ms = int((time.perf_counter() - t0) * 1000)
        status = "failed"
        error = str(exc)[:500]
        logger.exception("Agent 任务 %s 失败", task_id)
        final_state = initial
    finally:
        nodes._runtime.reset(token)

    parsed = final_state.get("parsed") or {}
    result_payload: dict = {
        "intent": final_state.get("intent", "screen"),
        "plan": final_state.get("plan", []),
        "tool_mode": final_state.get("tool_mode", "deterministic"),
        "tool_call": final_state.get("tool_call"),
        "stocks": final_state.get("stocks", []),
        "screen_results": final_state.get("screen_results", []),
        "financials": final_state.get("financials", {}),
        "announcements": final_state.get("announcements", {}),
        "validation": final_state.get("validation", []),
        "warnings": final_state.get("warnings", []),
        "errors": final_state.get("errors", []),
        "data_mode": final_state.get("data_mode", "mock"),
        "compare_rows": final_state.get("compare_rows", []),
    }

    db = SessionLocal()
    try:
        task = db.get(AgentTask, task_id)
        if task is None:
            task = AgentTask(id=task_id, query=query)
            db.add(task)
        task.intent = final_state.get("intent", "screen")
        task.status = status
        task.parsed_query_json = json.dumps(parsed, ensure_ascii=False, default=str)
        task.result_json = json.dumps(result_payload, ensure_ascii=False, default=str)
        task.report = final_state.get("report")
        task.error = error
        task.data_mode = final_state.get("data_mode", "mock")
        task.duration_ms = duration_ms
        db.commit()
    finally:
        db.close()

    return {"task_id": task_id, "status": status, "duration_ms": duration_ms, "error": error}


def create_task_row(query: str) -> str:
    task_id = str(uuid.uuid4())
    db = SessionLocal()
    try:
        db.add(AgentTask(id=task_id, query=query, status="pending"))
        db.commit()
    finally:
        db.close()
    return task_id


def get_task_info(task_id: str) -> dict | None:
    db = SessionLocal()
    try:
        task = db.get(AgentTask, task_id)
        if task is None:
            return None
        return {
            "id": task.id, "query": task.query, "intent": task.intent, "status": task.status,
            "parsed_query": _load_json(task.parsed_query_json),
            "result": _load_json(task.result_json),
            "report": task.report, "error": task.error, "data_mode": task.data_mode,
            "duration_ms": task.duration_ms,
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "updated_at": task.updated_at.isoformat() if task.updated_at else None,
        }
    finally:
        db.close()


def list_task_info(page: int = 1, page_size: int = 20) -> dict:
    """按创建时间倒序分页返回任务列表（不含 report 大字段）。"""
    db = SessionLocal()
    try:
        total = db.query(AgentTask).count()
        rows = (
            db.query(AgentTask)
            .order_by(AgentTask.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        items = [
            {
                "id": t.id, "query": t.query, "intent": t.intent, "status": t.status,
                "data_mode": t.data_mode, "duration_ms": t.duration_ms,
                "error": t.error,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "updated_at": t.updated_at.isoformat() if t.updated_at else None,
            }
            for t in rows
        ]
        return {"items": items, "total": total, "page": page, "page_size": page_size}
    finally:
        db.close()


def get_task_trace(task_id: str) -> list[dict]:
    db = SessionLocal()
    try:
        steps = (
            db.query(AgentStep)
            .filter(AgentStep.task_id == task_id)
            .order_by(AgentStep.seq, AgentStep.id)
            .all()
        )
        return [
            {
                "node_name": s.node_name, "status": s.status, "tool_name": s.tool_name,
                "input_summary": s.input_summary, "output_summary": s.output_summary,
                "duration_ms": s.duration_ms, "retried": s.retried, "error": s.error,
                "seq": s.seq,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in steps
        ]
    finally:
        db.close()


def _load_json(s: str | None):
    if not s:
        return None
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return None

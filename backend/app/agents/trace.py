"""节点执行轨迹：写入 agent_steps 表，供前端实时展示。"""
from __future__ import annotations

import json
import time
from functools import wraps
from typing import Callable

from app.core.database import SessionLocal
from app.models import AgentStep


def _summarize(obj, max_len: int = 240) -> str | None:
    if obj is None:
        return None
    if isinstance(obj, str):
        s = obj
    else:
        try:
            s = json.dumps(obj, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            s = str(obj)
    return s[:max_len] if s else None


def record_step(task_id: str, node_name: str, status: str, tool_name: str = "",
                input_summary: str | None = None, output_summary: str | None = None,
                duration_ms: int | None = None, retried: int = 0, error: str | None = None,
                seq: int | None = None) -> None:
    """写入/更新步骤行：同一 (task, node) 的 running 行会被后续状态就地更新。"""
    db = SessionLocal()
    try:
        existing = None
        if status != "running":
            existing = (
                db.query(AgentStep)
                .filter(AgentStep.task_id == task_id, AgentStep.node_name == node_name, AgentStep.status == "running")
                .order_by(AgentStep.id.desc())
                .first()
            )
        if existing is not None:
            existing.status = status
            if tool_name:
                existing.tool_name = tool_name
            if input_summary is not None:
                existing.input_summary = input_summary
            if output_summary is not None:
                existing.output_summary = output_summary
            if duration_ms is not None:
                existing.duration_ms = duration_ms
            if retried:
                existing.retried = retried
            if error is not None:
                existing.error = error
        else:
            step = AgentStep(
                task_id=task_id, node_name=node_name, status=status, tool_name=tool_name,
                input_summary=input_summary, output_summary=output_summary,
                duration_ms=duration_ms, retried=retried, error=error, seq=seq or 0,
            )
            db.add(step)
        db.commit()
    finally:
        db.close()


def traced_node(node_name: str, tool_name: str = "",
                input_fn: Callable[[dict], str | None] = lambda s: None,
                output_fn: Callable[[dict], str | None] = lambda s: None,
                retried_fn: Callable[[dict], int] = lambda s: 0):
    """节点装饰器：记录执行开始/结束/失败，含耗时、输入输出摘要、重试与错误。

    节点返回的 partial state 中若包含 "_retried" 键，将被取出作为 retried 计数。
    """

    def decorator(fn: Callable):
        @wraps(fn)
        def wrapper(state: dict) -> dict:
            task_id = state.get("task_id", "")
            t0 = time.perf_counter()
            record_step(task_id, node_name, "running", tool_name, input_summary=input_fn(state))
            try:
                result = fn(state)
                result = dict(result or {})
                retried = int(result.pop("_retried", 0) or retried_fn(state))
                duration_ms = int((time.perf_counter() - t0) * 1000)
                new_state = dict(state)
                new_state.update(result)
                record_step(
                    task_id, node_name, "succeeded", tool_name,
                    input_summary=input_fn(state),
                    output_summary=output_fn(new_state),
                    duration_ms=duration_ms, retried=retried,
                )
                return result
            except Exception as exc:  # 节点异常 → 记录 failed，并注入 errors 供 fallback 处理
                duration_ms = int((time.perf_counter() - t0) * 1000)
                record_step(
                    task_id, node_name, "failed", tool_name,
                    input_summary=input_fn(state), duration_ms=duration_ms,
                    error=str(exc)[:500],
                )
                return {"errors": list(state.get("errors", [])) + [f"{node_name}: {exc}"]}
        return wrapper

    return decorator

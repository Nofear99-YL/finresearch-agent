"""Agent 任务路由：创建 / 查询 / 轨迹。"""
from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from app.agents.graph import (
    create_task_row,
    get_task_info,
    get_task_trace,
    list_task_info,
    run_agent,
)
from app.schemas.agent import AgentStepInfo, AgentTaskCreate, AgentTaskInfo, AgentTraceResponse
from app.services.stock_data import get_stock_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agent", tags=["agent"])


def _run_background(task_id: str, query: str) -> None:
    try:
        run_agent(task_id, query, get_stock_service())
    except Exception as exc:  # 后台任务异常必须记录，避免静默丢失
        logger.exception("后台 Agent 任务 %s 执行异常", task_id)
        from app.core.database import SessionLocal
        from app.models import AgentTask

        db = SessionLocal()
        try:
            task = db.get(AgentTask, task_id)
            if task:
                task.status = "failed"
                task.error = str(exc)[:500]
                db.commit()
        finally:
            db.close()


@router.get("/tasks", summary="任务列表（倒序分页）")
def list_tasks(page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100)):
    return list_task_info(page, page_size)


@router.post("/tasks", response_model=AgentTaskInfo, summary="创建 Agent 任务（后台执行）")
def create_task(payload: AgentTaskCreate, background_tasks: BackgroundTasks):
    task_id = create_task_row(payload.query)
    background_tasks.add_task(_run_background, task_id, payload.query)
    return get_task_info(task_id) or AgentTaskInfo(id=task_id, query=payload.query, status="pending")


@router.get("/tasks/{task_id}", response_model=AgentTaskInfo, summary="查询任务状态与结果")
def get_task(task_id: str):
    info = get_task_info(task_id)
    if info is None:
        raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
    return info


@router.get("/tasks/{task_id}/trace", response_model=AgentTraceResponse, summary="任务执行轨迹")
def task_trace(task_id: str):
    info = get_task_info(task_id)
    if info is None:
        raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
    steps = get_task_trace(task_id)
    return AgentTraceResponse(
        task=AgentTaskInfo(**info),
        steps=[AgentStepInfo(**s) for s in steps],
    )

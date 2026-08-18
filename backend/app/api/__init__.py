"""API 路由包。"""
from app.api.routes_stocks import router as stocks_router
from app.api.routes_agent import router as agent_router
from app.api.routes_evaluations import router as evaluations_router

__all__ = ["stocks_router", "agent_router", "evaluations_router"]

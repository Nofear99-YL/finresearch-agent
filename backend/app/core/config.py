"""应用配置：全部从环境变量读取，禁止硬编码密钥。"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录 = backend/ 的上一级
PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "FinResearch Agent"
    app_version: str = "0.1.0"
    debug: bool = False
    api_prefix: str = "/api/v1"

    # 数据库
    database_url: str = f"sqlite:///{(DEFAULT_DATA_DIR / 'finresearch.db').as_posix()}"

    # 数据源
    data_dir: str = str(DEFAULT_DATA_DIR)
    tushare_token: str = ""
    tushare_priority: int = 1
    akshare_priority: int = 2
    mock_priority: int = 3
    # 是否强制 Mock（用于演示/测试）；auto 表示按可用性自动选择
    data_mode: str = "auto"  # auto | mock | real

    # 缓存 TTL（天）
    cache_stock_ttl_days: int = 7
    cache_price_ttl_days: int = 1
    cache_financial_ttl_days: int = 3
    cache_announcement_ttl_days: int = 1

    # 大模型（OpenAI 兼容）
    llm_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    llm_base_url: str = Field(default="https://api.deepseek.com/v1", alias="OPENAI_BASE_URL")
    llm_model: str = Field(default="deepseek-chat", alias="OPENAI_MODEL")
    llm_temperature: float = 0.1
    llm_timeout_seconds: float = 60.0
    llm_max_retries: int = 1

    # 请求范围限制
    max_screen_results: int = 100
    max_compare_stocks: int = 5
    min_compare_stocks: int = 2
    max_history_years: int = 5
    max_announcement_limit: int = 50

    # 数据同步
    sync_top_n: int = 30  # 同步脚本默认处理的股票数上限

    # 前端 CORS
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]

    @property
    def llm_available(self) -> bool:
        key = (self.llm_api_key or "").strip()
        return bool(key) and not key.upper().startswith("YOUR_")

    @property
    def real_provider_available(self) -> bool:
        """是否有任一真实数据源可用。"""
        return bool((self.tushare_token or "").strip())

    @property
    def effective_data_mode(self) -> str:
        mode = (self.data_mode or "auto").strip().lower()
        if mode == "mock":
            return "mock"
        if mode == "real":
            return "real" if self.real_provider_available else "mock"
        return "real" if self.real_provider_available else "mock"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

"""LLM 客户端：OpenAI-compatible API 封装。

- 全部配置来自环境变量（OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL），不硬编码密钥；
- 未配置 Key 时 available()=False，系统自动走规则解析与模板报告；
- chat_json 输出必须通过 Pydantic Schema 校验，非法输出抛异常由上层回退。
"""
from __future__ import annotations

import json
import logging
from typing import Type, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

try:
    from openai import OpenAI

    _OPENAI_OK = True
except ImportError:  # pragma: no cover
    _OPENAI_OK = False


class LLMClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._client = None
        if _OPENAI_OK and self.settings.llm_available:
            try:
                self._client = OpenAI(
                    api_key=self.settings.llm_api_key,
                    base_url=self.settings.llm_base_url,
                    timeout=self.settings.llm_timeout_seconds,
                    max_retries=self.settings.llm_max_retries,
                )
            except Exception as exc:  # pragma: no cover
                logger.warning("LLM 客户端初始化失败: %s", exc)
                self._client = None

    @property
    def available(self) -> bool:
        return self._client is not None

    @property
    def model(self) -> str:
        return self.settings.llm_model

    def chat_json(self, system: str, user: str, schema: Type[T]) -> T | None:
        """要求模型输出符合 schema 的 JSON，并严格校验；失败返回 None（由调用方回退规则）。"""
        if not self.available:
            return None
        try:
            resp = self._client.chat.completions.create(
                model=self.settings.llm_model,
                temperature=self.settings.llm_temperature,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                response_format={"type": "json_object"},
            )
            raw = resp.choices[0].message.content or ""
            raw = raw.strip()
            if raw.startswith("```"):
                raw = raw.strip("`")
                if raw.startswith("json"):
                    raw = raw[4:]
            data = json.loads(raw)
            return schema.model_validate(data)
        except (ValidationError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            logger.warning("LLM 输出未通过 %s 校验: %s", schema.__name__, exc)
            return None
        except Exception as exc:  # 网络/限流等
            logger.warning("LLM 调用失败: %s", exc)
            return None

    def chat_with_tools(self, user: str, tools: list[dict], system: str | None = None) -> dict | None:
        """模型 function-calling：让模型选择工具并生成参数。

        返回 {"name": 工具名, "arguments": {参数}}；任何失败返回 None，
        由调用方回退到确定性图调度（工具参数仍需二次 Pydantic 校验）。
        """
        if not self.available:
            return None
        try:
            resp = self._client.chat.completions.create(
                model=self.settings.llm_model,
                temperature=0.1,
                messages=[
                    {"role": "system", "content": system or "你是 A 股基本面研究 Agent 的工具调度器。"},
                    {"role": "user", "content": user},
                ],
                tools=tools,
                tool_choice="auto",
            )
            msg = resp.choices[0].message
            if not getattr(msg, "tool_calls", None):
                logger.warning("function-calling：模型未返回工具调用")
                return None
            tc = msg.tool_calls[0]
            arguments = json.loads(tc.function.arguments or "{}")
            return {"name": tc.function.name, "arguments": arguments}
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            logger.warning("function-calling 输出解析失败: %s", exc)
            return None
        except Exception as exc:  # 网络/限流/不支持等
            logger.warning("function-calling 调用失败: %s", exc)
            return None

    def generate_report(self, context: dict) -> str | None:
        """生成研究报告（纯文本 Markdown）。不允许编造数据：context 外的数据一律不得引用。"""
        if not self.available:
            return None
        system = (
            "你是 A 股基本面研究助手。你只能基于用户提供的结构化数据写报告："
            "不得编造任何财务数字、日期、引用或来源；不得给出确定性买卖建议；"
            "数据缺失时明确说明；报告使用简体中文 Markdown。"
        )
        user = json.dumps(context, ensure_ascii=False)
        try:
            resp = self._client.chat.completions.create(
                model=self.settings.llm_model,
                temperature=0.2,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            )
            return (resp.choices[0].message.content or "").strip() or None
        except Exception as exc:  # pragma: no cover
            logger.warning("报告生成失败: %s", exc)
            return None


_llm: LLMClient | None = None


def get_llm_client() -> LLMClient:
    global _llm
    if _llm is None:
        _llm = LLMClient()
    return _llm

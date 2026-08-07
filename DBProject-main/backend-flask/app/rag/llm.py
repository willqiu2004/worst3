# ----------------------------------------------------------- #
# Description：负责根据配置创建DeepSeek聊天模型，并将RAG Prompt、
#              DeepSeek模型和输出解析器组成LangChain调用链，
#              根据已检索的知识上下文生成最终回答
# Date: 06/08/2026
# Author: Tian Qiu
# ----------------------------------------------------------- #

from flask import current_app
from langchain_core.output_parsers import StrOutputParser

from ..utils import APIError
from .prompt import RAG_PROMPT

PLACEHOLDER_KEYS = {
    "",
    "your_deepseek_api_key",
    "请在这里填写你自己的deepseek_api_key",
}


class DeepSeekClient:
    @staticmethod
    def _settings():
        key = str(current_app.config.get("DEEPSEEK_API_KEY") or "").strip()
        if key.lower() in PLACEHOLDER_KEYS:
            raise APIError(
                "DeepSeek API Key 尚未配置，请在后端 .env 中设置 DEEPSEEK_API_KEY",
                code="server_error",
                status=503,
            )
        return {
            "api_key": key,
            "base_url": current_app.config["DEEPSEEK_BASE_URL"],
            "model": current_app.config["DEEPSEEK_MODEL"],
            "timeout": current_app.config["DEEPSEEK_TIMEOUT_SECONDS"],
            "max_retries": current_app.config["DEEPSEEK_MAX_RETRIES"],
        }

    @classmethod
    def model(cls):
        settings = cls._settings()
        normalized_url = settings["base_url"].rstrip("/").lower()
        common = {
            "model": settings["model"],
            "api_key": settings["api_key"],
            "temperature": 0.2,
            "timeout": settings["timeout"],
            "max_retries": settings["max_retries"],
        }
        if normalized_url in {
            "https://api.deepseek.com",
            "https://api.deepseek.com/v1",
        }:
            from langchain_deepseek import ChatDeepSeek

            return ChatDeepSeek(**common)

        from langchain_openai import ChatOpenAI

        return ChatOpenAI(base_url=settings["base_url"], **common)


class RagChain:
    # Function: 把context、用户问题、历史消息组成prompt，再根据模型组成chain， 使用values调用DeepSeek并返回清理后的回答文本
    # Input: values{context, question, chat_history, risk_notice}
    # Output: answer string
    @staticmethod
    def invoke(values):
        chain = RAG_PROMPT | DeepSeekClient.model() | StrOutputParser()
        try:
            return str(chain.invoke(values)).strip()
        except APIError:
            raise
        except Exception as exc:
            raise APIError(
                "DeepSeek 服务暂时不可用，请稍后重试",
                code="server_error",
                status=503,
            ) from exc

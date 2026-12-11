"""大模型调用模块：支持 OpenAI 及所有 OpenAI 兼容接口（DeepSeek / 通义千问 / Kimi / Ollama 等）。"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any, Dict, List, Optional

from .config import AppConfig


STYLE_PROMPTS: Dict[str, str] = {
    "warm": (
        "风格：温暖口语、像老朋友聊天。多用短句、生活化比喻和适度的设问句，"
        "去掉“总而言之”“值得注意的是”“不仅如此”等常见 AI 套话，保留核心观点与信息量。"
    ),
    "sharp": (
        "风格：观点犀利、节奏紧凑。开门见山，多用反差与金句，删去冗长铺垫与模棱两可的套话，"
        "适合职场、商业与行业观察类公众号。"
    ),
    "story": (
        "风格：故事叙述、有画面感。通过具体场景或小案例切入，层层递进讲出结论，"
        "让读者有代入感而不是看教科书。"
    ),
    "tech": (
        "风格：科技解读、通俗专业。用大白话拆解复杂技术概念，保留准确术语但立刻配上一句人话解释，"
        "结构清晰、段落利落。"
    ),
}


@dataclass(frozen=True)
class ImageSuggestion:
    """单张配图建议。"""

    query_en: str
    caption_zh: str
    placement: str = ""


@dataclass(frozen=True)
class ArticleMetadata:
    """AI 生成的文章标题与摘要建议。"""

    titles: List[str]
    summary: str


class LLMService:
    """封装大模型文本处理能力。"""

    def __init__(self, config: AppConfig, client: Optional[Any] = None) -> None:
        self.config = config
        if client is not None:
            self.client = client
        else:
            if not config.openai_api_key:
                raise ValueError(
                    "未检测到有效的 OPENAI_API_KEY，请先复制 .env.example 为 .env 并填写密钥。"
                )
            kwargs: Dict[str, Any] = {
                "api_key": config.openai_api_key,
                "timeout": config.request_timeout,
            }
            if config.openai_base_url:
                kwargs["base_url"] = config.openai_base_url
            try:
                import openai
            except ImportError as exc:
                raise RuntimeError("缺少依赖 openai，请先运行：pip install -r requirements.txt") from exc
            self.client = openai.OpenAI(**kwargs)

    def _chat(self, system_prompt: str, user_prompt: str, temperature: float = 0.7) -> str:
        """统一聊天补全调用。"""
        response = self.client.chat.completions.create(
            model=self.config.openai_model,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = response.choices[0].message.content or ""
        return content.strip()

    def extract_image_suggestions(
        self, article_text: str, count: int = 3
    ) -> List[ImageSuggestion]:
        """提取适合 Unsplash 摄影图搜索的英文场景关键词与中文配图说明。"""
        count = max(1, min(count, 8))
        system_prompt = (
            "你是资深公众号视觉编辑。请根据文章内容设计适合在 Unsplash 搜索真实摄影作品的配图方案。\n"
            "要求：\n"
            f"1. 输出 {count} 组配图建议；\n"
            "2. query_en 必须是具体、有画面感的 2-4 个英文摄影场景词（例如 'minimalist desk coffee morning'），"
            "避免过于抽象的概念词；\n"
            "3. caption_zh 为简短的中文图注；\n"
            "4. placement 说明建议插入文章的位置（如“封面图”“第2段后”）；\n"
            "5. 严格返回 JSON 数组，不要输出任何额外解释，格式如下：\n"
            '[{"query_en": "...", "caption_zh": "...", "placement": "..."}]'
        )
        raw = self._chat(system_prompt, f"文章内容：\n{article_text}", temperature=0.4)
        return _parse_image_suggestions(raw, limit=count)

    def humanize_article(self, article_text: str, style: str = "warm") -> str:
        """将文章改写为更自然、有温度的公众号风格。"""
        style_desc = STYLE_PROMPTS.get(style, STYLE_PROMPTS["warm"])
        system_prompt = (
            "你是拥有十年经验的中文微信公众号主编，擅长把生硬、模板化的 AI 初稿改写成自然流畅、有真情实感的原创风格。\n"
            f"{style_desc}\n"
            "改写原则：\n"
            "1. 彻底清除“总而言之”“综上所述”“值得注意的是”“不可否认”“赋能”“抓手”等典型 AI 套话；\n"
            "2. 段落控制在 2-4 句，适合手机端微信阅读节奏；\n"
            "3. 保留原文核心事实与逻辑，不凭空编造虚假数据；\n"
            "4. 使用清晰的 Markdown 小标题排版，仅输出改写后的正文。"
        )
        return self._chat(system_prompt, f"请润色以下文章：\n\n{article_text}", temperature=0.75)

    def generate_metadata(self, article_text: str) -> ArticleMetadata:
        """为文章生成 3 个公众号备选标题和 1 句 50 字以内的推荐摘要。"""
        system_prompt = (
            "你是微信公众号运营专家。请为文章生成 3 个不同角度的备选标题（悬念型、痛点型、干货型，不标题党）"
            "以及 1 句 50 字以内的公众号摘要。\n"
            "严格返回 JSON 对象，不要输出其他内容：\n"
            '{"titles": ["标题1", "标题2", "标题3"], "summary": "摘要内容"}'
        )
        raw = self._chat(system_prompt, f"文章内容：\n{article_text}", temperature=0.6)
        return _parse_metadata(raw)


def _strip_code_fence(text: str) -> str:
    """去除模型可能包裹的 ```json ... ``` 代码块标记。"""
    cleaned = text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return cleaned


def _parse_image_suggestions(raw: str, limit: int) -> List[ImageSuggestion]:
    """解析配图建议 JSON；若模型返回逗号分隔文本则优雅降级。"""
    cleaned = _strip_code_fence(raw)
    try:
        data = json.loads(cleaned)
        if isinstance(data, list):
            suggestions: List[ImageSuggestion] = []
            for item in data:
                if isinstance(item, dict) and item.get("query_en"):
                    suggestions.append(
                        ImageSuggestion(
                            query_en=str(item["query_en"]).strip(),
                            caption_zh=str(item.get("caption_zh", "")).strip(),
                            placement=str(item.get("placement", "")).strip(),
                        )
                    )
            if suggestions:
                return suggestions[:limit]
    except json.JSONDecodeError:
        pass

    # 降级解析：按逗号或换行拆分关键词
    parts = [p.strip(" -•\t\r\n") for p in re.split(r"[,，\n]", cleaned) if p.strip()]
    return [ImageSuggestion(query_en=kw, caption_zh=kw) for kw in parts[:limit]]


def _parse_metadata(raw: str) -> ArticleMetadata:
    """解析标题与摘要 JSON。"""
    cleaned = _strip_code_fence(raw)
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            titles = [str(t).strip() for t in data.get("titles", []) if str(t).strip()]
            summary = str(data.get("summary", "")).strip()
            return ArticleMetadata(titles=titles[:5], summary=summary)
    except json.JSONDecodeError:
        pass
    return ArticleMetadata(titles=[], summary="")

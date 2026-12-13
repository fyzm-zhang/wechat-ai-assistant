"""去 AI 味体检评分与润色前后对比模块（纯规则引擎，零外部依赖）。"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
from typing import Dict, List, Tuple


# 重度 AI 腔套话（单次命中权重较高）
HEAVY_AI_CLICHES: Tuple[str, ...] = (
    "总而言之",
    "综上所述",
    "值得注意的是",
    "不可否认",
    "毋庸置疑",
    "众所周知",
    "是一把双刃剑",
    "在当今社会",
    "随着科技的不断发展",
    "随着时代的发展",
    "随着人工智能的快速发展",
    "赋能",
    "抓手",
    "闭环",
    "底层逻辑",
    "颗粒度",
    "痛点与难点",
    "不仅如此",
    "更重要的是",
    "换言之",
    "由此可见",
    "显而易见",
    "本文将探讨",
    "让我们一起",
    "带来了前所未有的",
    "发挥着至关重要的作用",
    "扮演着重要角色",
    "具有重要意义",
)

# 中度模板化书面连接词（适度出现正常，扎堆出现则显模板味）
MODERATE_AI_CLICHES: Tuple[str, ...] = (
    "首先",
    "其次",
    "最后",
    "此外",
    "同时",
    "因此",
    "然而",
    "与此同时",
    "另一方面",
    "一方面",
    "除此之外",
    "归根结底",
    "简而言之",
    "从某种意义上说",
    "在很大程度上",
    "总的来说",
)


@dataclass(frozen=True)
class AuditMetrics:
    """单篇文章的去 AI 味体检指标。"""

    char_count: int
    estimated_read_minutes: int
    ai_score: int
    grade: str
    cliche_hits: Dict[str, int] = field(default_factory=dict)
    cliche_total: int = 0
    long_sentence_ratio: float = 0.0
    long_paragraph_count: int = 0
    suggestions: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class AuditComparison:
    """润色前后的去 AI 味体检对比结果。"""

    before: AuditMetrics
    after: AuditMetrics
    score_delta: int
    removed_cliches: List[str] = field(default_factory=list)
    remaining_cliches: List[str] = field(default_factory=list)
    summary_text: str = ""


def _strip_markdown_noise(text: str) -> str:
    """移除代码块和 Markdown 符号，保留正文纯文本以便准确统计。"""
    cleaned = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"[#>*`~_]+", "", cleaned)
    return cleaned


def _split_sentences(text: str) -> List[str]:
    """按中英文句末标点切分句子。"""
    raw = re.split(r"[。！？!?；;\n]+", text)
    return [s.strip() for s in raw if len(s.strip()) >= 4]


def _split_paragraphs(text: str) -> List[str]:
    """按空行或换行切分正文段落。"""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    return paragraphs


def _score_to_grade(score: int) -> str:
    """根据 AI 味指数返回人类可读评级。"""
    if score <= 20:
        return "自然流畅"
    if score <= 45:
        return "轻微 AI 味"
    if score <= 70:
        return "明显 AI 味"
    return "重度 AI 塑料味"


def audit_article(text: str) -> AuditMetrics:
    """对单篇文章进行去 AI 味体检评分（0-100，越低越自然）。"""
    plain = _strip_markdown_noise(text)
    char_count = len(re.sub(r"\s+", "", plain))
    read_minutes = max(1, math.ceil(char_count / 400)) if char_count > 0 else 1

    if char_count == 0:
        return AuditMetrics(
            char_count=0,
            estimated_read_minutes=1,
            ai_score=0,
            grade="自然流畅",
            cliche_hits={},
            cliche_total=0,
            long_sentence_ratio=0.0,
            long_paragraph_count=0,
            suggestions=[],
        )

    # 1. 扫描高频 AI 套话
    heavy_hits: Dict[str, int] = {}
    moderate_hits: Dict[str, int] = {}

    for phrase in HEAVY_AI_CLICHES:
        cnt = plain.count(phrase)
        if cnt > 0:
            heavy_hits[phrase] = cnt

    for phrase in MODERATE_AI_CLICHES:
        cnt = plain.count(phrase)
        if cnt > 0:
            moderate_hits[phrase] = cnt

    all_hits: Dict[str, int] = {}
    for phrase, cnt in sorted(
        list(heavy_hits.items()) + list(moderate_hits.items()),
        key=lambda kv: (-kv[1], kv[0]),
    ):
        all_hits[phrase] = cnt

    heavy_total = sum(heavy_hits.values())
    moderate_total = sum(moderate_hits.values())
    cliche_total = heavy_total + moderate_total

    # 归一化到每 500 字密度，同时兼顾短文直接命中
    scale = max(char_count / 500.0, 0.5)
    weighted_hits = heavy_total * 11.0 + moderate_total * 3.5
    cliche_score = min(55.0, weighted_hits / scale)

    # 2. 长句与超长段落检测
    sentences = _split_sentences(plain)
    long_sentences = [s for s in sentences if len(re.sub(r"\s+", "", s)) > 45]
    long_sentence_ratio = (len(long_sentences) / len(sentences)) if sentences else 0.0

    paragraphs = _split_paragraphs(plain)
    long_paragraph_count = sum(
        1 for p in paragraphs if len(re.sub(r"\s+", "", p)) > 180
    )
    long_para_ratio = (long_paragraph_count / len(paragraphs)) if paragraphs else 0.0

    readability_score = min(25.0, long_sentence_ratio * 28.0 + long_para_ratio * 18.0)

    # 3. 模板化结构检测（如“首先/其次/最后”三件套、大量“**xx**：”机械要点）
    structure_score = 0.0
    if all(k in plain for k in ("首先", "其次", "最后")):
        structure_score += 10.0
    bold_colon_bullets = len(re.findall(r"(?m)^\s*[-*•\d.]+\s*\*\*[^*\n]{2,20}\*\*[：:]", text))
    if bold_colon_bullets >= 3:
        structure_score += min(10.0, bold_colon_bullets * 2.5)

    ai_score = int(round(min(100.0, max(0.0, cliche_score + readability_score + structure_score))))
    grade = _score_to_grade(ai_score)

    # 4. 生成针对性改进建议
    suggestions: List[str] = []
    if heavy_hits:
        top_heavy = "、".join(f"「{k}」" for k in list(heavy_hits.keys())[:4])
        suggestions.append(f"建议替换或删除高频 AI 套话：{top_heavy}。")
    if long_sentence_ratio >= 0.3:
        suggestions.append(
            f"长句占比偏高（{round(long_sentence_ratio * 100)}%），建议拆分为 15-30 字短句提升手机端阅读节奏。"
        )
    if long_paragraph_count > 0:
        suggestions.append(
            f"检测到 {long_paragraph_count} 个超过 180 字的长段落，建议拆分为 2-4 句的小段。"
        )
    if all(k in plain for k in ("首先", "其次", "最后")):
        suggestions.append("检测到“首先/其次/最后”八股式过渡，建议改用更自然的口语衔接或小标题。")
    if not suggestions:
        suggestions.append("语言整体自然流畅，未见明显 AI 模板痕迹，可直接排版发布。")

    return AuditMetrics(
        char_count=char_count,
        estimated_read_minutes=read_minutes,
        ai_score=ai_score,
        grade=grade,
        cliche_hits=all_hits,
        cliche_total=cliche_total,
        long_sentence_ratio=round(long_sentence_ratio, 3),
        long_paragraph_count=long_paragraph_count,
        suggestions=suggestions,
    )


def compare_articles(original_text: str, polished_text: str) -> AuditComparison:
    """对比润色前后的去 AI 味体检指标。"""
    before = audit_article(original_text)
    after = audit_article(polished_text)
    score_delta = before.ai_score - after.ai_score

    before_keys = set(before.cliche_hits.keys())
    after_keys = set(after.cliche_hits.keys())
    removed = sorted(before_keys - after_keys)
    remaining = sorted(after_keys)

    if score_delta > 0:
        summary = f"AI 味指数从 {before.ai_score} 分降至 {after.ai_score} 分（下降 {score_delta} 分，评级：{after.grade}）"
    elif score_delta == 0:
        summary = f"AI 味指数保持 {after.ai_score} 分（评级：{after.grade}）"
    else:
        summary = f"AI 味指数从 {before.ai_score} 分变为 {after.ai_score} 分（上升 {-score_delta} 分，建议二次微调）"

    if removed:
        sample = "、".join(f"「{w}」" for w in removed[:4])
        extra = f"等 {len(removed)} 处" if len(removed) > 4 else ""
        summary += f"，已清除 {sample}{extra}高频套话。"
    else:
        summary += "。"

    return AuditComparison(
        before=before,
        after=after,
        score_delta=score_delta,
        removed_cliches=removed,
        remaining_cliches=remaining,
        summary_text=summary,
    )

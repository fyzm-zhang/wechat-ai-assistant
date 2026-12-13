"""端到端公众号文章处理流水线与产物生成。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
import json
from pathlib import Path
from typing import List, Optional

from .ai_detector import AuditComparison, compare_articles
from .config import AppConfig
from .images import DownloadedImage, UnsplashClient
from .llm import ArticleMetadata, ImageSuggestion, LLMService
from .wechat_html import DEFAULT_THEME, render_wechat_html_page


@dataclass
class PipelineOptions:
    """单次运行参数。"""

    style: str = "warm"
    image_count: int = 3
    orientation: str = "landscape"
    wechat_theme: str = DEFAULT_THEME
    enable_polish: bool = True
    enable_images: bool = True
    enable_metadata: bool = True
    enable_wechat_html: bool = True
    enable_audit: bool = True
    dry_run: bool = False


@dataclass
class PipelineResult:
    """流水线执行结果。"""

    output_dir: Path
    markdown_path: Path
    report_path: Path
    polished_article: str
    html_path: Optional[Path] = None
    audit: Optional[AuditComparison] = None
    metadata: ArticleMetadata = field(default_factory=lambda: ArticleMetadata(titles=[], summary=""))
    suggestions: List[ImageSuggestion] = field(default_factory=list)
    images: List[DownloadedImage] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def run_pipeline(
    article_text: str,
    config: AppConfig,
    options: PipelineOptions,
    llm_service: Optional[LLMService] = None,
    unsplash_client: Optional[UnsplashClient] = None,
) -> PipelineResult:
    """执行完整处理流程：润色文章 -> 生成标题摘要 -> 提取关键词并下载配图 -> 导出 Markdown 与报告。"""
    cleaned_article = article_text.strip()
    if not cleaned_article:
        raise ValueError("文章内容不能为空。")

    run_dir = config.output_dir
    run_dir.mkdir(parents=True, exist_ok=True)
    images_dir = run_dir / "images"

    warnings: List[str] = []
    polished_article = cleaned_article
    metadata = ArticleMetadata(titles=[], summary="")
    suggestions: List[ImageSuggestion] = []
    downloaded_images: List[DownloadedImage] = []

    if options.dry_run:
        polished_article = f"[DRY-RUN 预览模式：未调用外部 API]\n\n{cleaned_article}"
        metadata = ArticleMetadata(
            titles=["[示例标题] 告别 AI 塑料味：公众号文章如何写出人情味？"],
            summary="Dry-run 预览模式生成的示例摘要，用于验证本地流水线与产物结构。",
        )
        suggestions = [
            ImageSuggestion(
                query_en="minimalist desk coffee notebook",
                caption_zh="创作者桌面与咖啡",
                placement="封面图",
            )
        ]
    else:
        service = llm_service or LLMService(config)

        if options.enable_polish:
            polished_article = service.humanize_article(cleaned_article, style=options.style)

        if options.enable_metadata:
            try:
                metadata = service.generate_metadata(polished_article)
            except Exception as exc:
                warnings.append(f"标题与摘要生成失败（已跳过）：{exc}")

        if options.enable_images:
            try:
                suggestions = service.extract_image_suggestions(
                    polished_article, count=options.image_count
                )
            except Exception as exc:
                warnings.append(f"配图关键词提取失败（已跳过）：{exc}")

            if suggestions:
                if unsplash_client is None and not config.unsplash_access_key:
                    warnings.append(
                        "未配置 UNSPLASH_ACCESS_KEY，已保留配图关键词建议但跳过图片下载。"
                    )
                else:
                    try:
                        client = unsplash_client or UnsplashClient(
                            access_key=config.unsplash_access_key or "",
                            timeout=config.request_timeout,
                        )
                        downloaded_images = client.download_for_suggestions(
                            suggestions,
                            save_dir=images_dir,
                            orientation=options.orientation,
                        )
                    except Exception as exc:
                        warnings.append(f"Unsplash 图片下载失败（已跳过）：{exc}")

    audit: Optional[AuditComparison] = None
    if options.enable_audit:
        audit = compare_articles(cleaned_article, polished_article)

    markdown_path = run_dir / "article_polished.md"
    report_path = run_dir / "report.json"

    markdown_content = _render_markdown(
        polished_article=polished_article,
        metadata=metadata,
        suggestions=suggestions,
        images=downloaded_images,
        output_dir=run_dir,
        audit=audit,
    )
    markdown_path.write_text(markdown_content, encoding="utf-8")

    # 兼容旧版输出文件名，方便老用户脚本无缝衔接
    legacy_txt_path = run_dir / "润色后文章.txt"
    legacy_txt_path.write_text(polished_article, encoding="utf-8")

    html_path: Optional[Path] = None
    if options.enable_wechat_html:
        html_path = run_dir / "article_wechat.html"
        html_content = render_wechat_html_page(
            markdown_text=polished_article,
            metadata=metadata,
            suggestions=suggestions,
            images=downloaded_images,
            output_dir=run_dir,
            theme_name=options.wechat_theme,
            audit=audit,
        )
        html_path.write_text(html_content, encoding="utf-8")

    report_payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "model": config.openai_model,
        "options": asdict(options),
        "outputs": {
            "markdown": str(markdown_path),
            "wechat_html": str(html_path) if html_path else None,
            "legacy_txt": str(legacy_txt_path),
        },
        "audit": asdict(audit) if audit else None,
        "metadata": asdict(metadata),
        "suggestions": [asdict(s) for s in suggestions],
        "images": [
            {
                **asdict(img),
                "local_path": str(img.local_path),
            }
            for img in downloaded_images
        ],
        "warnings": warnings,
    }
    report_path.write_text(
        json.dumps(report_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return PipelineResult(
        output_dir=run_dir,
        markdown_path=markdown_path,
        report_path=report_path,
        polished_article=polished_article,
        html_path=html_path,
        audit=audit,
        metadata=metadata,
        suggestions=suggestions,
        images=downloaded_images,
        warnings=warnings,
    )


def _render_markdown(
    polished_article: str,
    metadata: ArticleMetadata,
    suggestions: List[ImageSuggestion],
    images: List[DownloadedImage],
    output_dir: Path,
    audit: Optional[AuditComparison] = None,
) -> str:
    """将润色正文、去 AI 味体检、标题建议与配图清单整理为可直接排版使用的 Markdown。"""
    lines: List[str] = []

    if audit is not None:
        lines.append("## 🩺 去 AI 味体检报告\n")
        lines.append(f"- **AI 味指数变化**：`{audit.before.ai_score}` → `{audit.after.ai_score}`（评级：**{audit.after.grade}**）")
        lines.append(f"- **体量与阅读时长**：约 `{audit.after.char_count}` 字 · 预计阅读 `{audit.after.estimated_read_minutes}` 分钟")
        lines.append(f"- **综合结论**：{audit.summary_text}")
        if audit.removed_cliches:
            lines.append("- **已清除套话**：" + "、".join(f"`{w}`" for w in audit.removed_cliches))
        if audit.remaining_cliches:
            lines.append("- **残留套话提醒**：" + "、".join(f"`{w}`" for w in audit.remaining_cliches))
        lines.append("\n---\n")

    if metadata.titles or metadata.summary:
        lines.append("## 🏷️ 推荐标题与摘要\n")
        for idx, title in enumerate(metadata.titles, start=1):
            lines.append(f"{idx}. {title}")
        if metadata.summary:
            lines.append(f"\n> **推荐摘要**：{metadata.summary}")
        lines.append("\n---\n")

    lines.append("## ✍️ 润色后正文\n")
    lines.append(polished_article)
    lines.append("\n---\n")

    if images:
        lines.append("## 🖼️ 已下载配图与署名清单\n")
        for idx, img in enumerate(images, start=1):
            try:
                rel_path = img.local_path.relative_to(output_dir)
            except ValueError:
                rel_path = img.local_path
            placement_tag = f"（建议位置：{img.placement}）" if img.placement else ""
            lines.append(f"### 配图 {idx}：{img.caption_zh or img.query_en} {placement_tag}".strip())
            lines.append(f"\n![{img.caption_zh or img.query_en}]({rel_path.as_posix()})\n")
            credit = (
                f"[{img.photographer}]({img.photographer_url})"
                if img.photographer_url
                else img.photographer
            )
            lines.append(f"- 检索词：`{img.query_en}`")
            lines.append(f"- 摄影师：{credit} · [Unsplash 原图]({img.source_url})\n")
    elif suggestions:
        lines.append("## 💡 配图检索建议\n")
        for idx, item in enumerate(suggestions, start=1):
            placement_tag = f"（建议位置：{item.placement}）" if item.placement else ""
            lines.append(f"{idx}. **{item.caption_zh or item.query_en}** {placement_tag} — 检索词：`{item.query_en}`")
        lines.append("")

    return "\n".join(lines).strip() + "\n"

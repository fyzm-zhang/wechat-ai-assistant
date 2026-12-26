"""端到端公众号文章处理流水线与产物生成。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
import json
from pathlib import Path
from typing import Any, List, Optional

from .ai_detector import AuditComparison, compare_articles
from .config import AppConfig
from .images import DownloadedImage, create_image_client
from .llm import ArticleMetadata, ImageSuggestion, LLMService
from .wechat_html import DEFAULT_THEME, render_wechat_html_page


@dataclass
class PipelineOptions:
    """单次运行参数。"""

    style: str = "warm"
    image_count: int = 3
    orientation: str = "landscape"
    image_provider: str = "auto"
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
    unsplash_client: Optional[Any] = None,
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
                client = unsplash_client or create_image_client(
                    config, provider=options.image_provider
                )
                if client is None:
                    warnings.append(
                        f"未配置可用的配图密钥（当前图源：{options.image_provider}，请在 .env 配置 UNSPLASH_ACCESS_KEY 或 PEXELS_API_KEY），已保留配图关键词建议但跳过下载。"
                    )
                else:
                    try:
                        downloaded_images = client.download_for_suggestions(
                            suggestions,
                            save_dir=images_dir,
                            orientation=options.orientation,
                        )
                    except Exception as exc:
                        warnings.append(f"配图下载失败（已跳过）：{exc}")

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
            provider_label = "Pexels" if img.provider == "pexels" else "Unsplash"
            lines.append(f"- 检索词：`{img.query_en}`")
            lines.append(f"- 摄影师：{credit} · [{provider_label} 原图]({img.source_url})\n")
    elif suggestions:
        lines.append("## 💡 配图检索建议\n")
        for idx, item in enumerate(suggestions, start=1):
            placement_tag = f"（建议位置：{item.placement}）" if item.placement else ""
            lines.append(f"{idx}. **{item.caption_zh or item.query_en}** {placement_tag} — 检索词：`{item.query_en}`")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


SUPPORTED_BATCH_SUFFIXES = (".md", ".txt")


@dataclass
class BatchItemResult:
    """批量目录处理中的单篇文章结果。"""

    source_file: Path
    output_dir: Path
    success: bool
    result: Optional[PipelineResult] = None
    error: str = ""


@dataclass
class BatchPipelineResult:
    """批量目录处理汇总结果。"""

    input_dir: Path
    output_dir: Path
    report_path: Path
    items: List[BatchItemResult] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.items)

    @property
    def succeeded(self) -> int:
        return sum(1 for item in self.items if item.success)

    @property
    def failed(self) -> int:
        return sum(1 for item in self.items if not item.success)


def collect_article_files(input_dir: Path) -> List[Path]:
    """收集目录下所有支持的文章文件（.md / .txt，按文件名排序）。"""
    return sorted(
        p
        for p in input_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_BATCH_SUFFIXES
    )


def run_batch_pipeline(
    input_dir: Path,
    config: AppConfig,
    options: PipelineOptions,
    llm_service: Optional[LLMService] = None,
    unsplash_client: Optional[Any] = None,
) -> BatchPipelineResult:
    """批量处理目录中的多篇文章，为每篇生成独立输出目录与全局汇总 batch_report.json。"""
    files = collect_article_files(input_dir)
    if not files:
        raise ValueError(f"目录 {input_dir} 中未找到 .md 或 .txt 文章文件。")

    config.output_dir.mkdir(parents=True, exist_ok=True)
    items: List[BatchItemResult] = []
    used_stems: dict[str, int] = {}

    for src_file in files:
        base_stem = src_file.stem or "article"
        count = used_stems.get(base_stem, 0)
        used_stems[base_stem] = count + 1
        sub_name = base_stem if count == 0 else f"{base_stem}_{count + 1}"
        item_out_dir = config.output_dir / sub_name
        item_config = replace(config, output_dir=item_out_dir)

        try:
            text = src_file.read_text(encoding="utf-8")
            res = run_pipeline(
                article_text=text,
                config=item_config,
                options=options,
                llm_service=llm_service,
                unsplash_client=unsplash_client,
            )
            items.append(
                BatchItemResult(
                    source_file=src_file,
                    output_dir=item_out_dir,
                    success=True,
                    result=res,
                )
            )
        except Exception as exc:
            items.append(
                BatchItemResult(
                    source_file=src_file,
                    output_dir=item_out_dir,
                    success=False,
                    error=str(exc),
                )
            )

    batch_report_path = config.output_dir / "batch_report.json"
    batch_payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_dir": str(input_dir),
        "output_dir": str(config.output_dir),
        "total": len(items),
        "succeeded": sum(1 for i in items if i.success),
        "failed": sum(1 for i in items if not i.success),
        "items": [
            {
                "source_file": str(i.source_file),
                "output_dir": str(i.output_dir),
                "success": i.success,
                "error": i.error or None,
                "markdown": str(i.result.markdown_path) if i.result else None,
                "wechat_html": str(i.result.html_path) if (i.result and i.result.html_path) else None,
                "audit_summary": (
                    i.result.audit.summary_text if (i.result and i.result.audit) else None
                ),
            }
            for i in items
        ],
    }
    batch_report_path.write_text(
        json.dumps(batch_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return BatchPipelineResult(
        input_dir=input_dir,
        output_dir=config.output_dir,
        report_path=batch_report_path,
        items=items,
    )

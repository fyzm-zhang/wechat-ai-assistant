"""命令行入口：支持文件输入、交互式多行输入与丰富参数控制。"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import List, Optional

from . import __version__
from .ai_detector import audit_article
from .config import AppConfig
from .images import IMAGE_PROVIDERS
from .llm import STYLE_PROMPTS
from .pipeline import (
    PipelineOptions,
    collect_article_files,
    run_batch_pipeline,
    run_pipeline,
)
from .wechat_html import DEFAULT_THEME, WECHAT_THEMES


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器。"""
    parser = argparse.ArgumentParser(
        prog="wechat-ai",
        description="公众号文章实时配图与去 AI 味润色助手（支持 OpenAI 兼容模型与 Unsplash 高清配图）",
    )
    parser.add_argument(
        "-i",
        "--input",
        type=Path,
        help="输入文章文件（.md / .txt）或文章目录（传入目录将自动批量处理）；不填则进入交互式多行粘贴模式",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="输出目录（默认读取 .env 中的 OUTPUT_DIR 或 ./output）",
    )
    parser.add_argument(
        "-s",
        "--style",
        choices=sorted(STYLE_PROMPTS.keys()),
        default="warm",
        help="润色风格：warm(温暖口语) / sharp(犀利观点) / story(故事叙述) / tech(科技解读)，默认 warm",
    )
    parser.add_argument(
        "-n",
        "--images",
        type=int,
        default=3,
        help="配图数量（1-8，默认 3）",
    )
    parser.add_argument(
        "--orientation",
        choices=["landscape", "portrait", "squarish"],
        default="landscape",
        help="配图构图方向，默认 landscape（横图，适合公众号）",
    )
    parser.add_argument(
        "--image-provider",
        choices=list(IMAGE_PROVIDERS),
        default="auto",
        help="配图图源：auto(Unsplash 优先，自动兜底 Pexels) / unsplash / pexels，默认 auto",
    )
    parser.add_argument(
        "-t",
        "--theme",
        choices=sorted(WECHAT_THEMES.keys()),
        default=DEFAULT_THEME,
        help="公众号 HTML 排版主题：emerald(极简青) / business(商务蓝) / warm(温暖橙) / tech(科技深灰)，默认 emerald",
    )
    parser.add_argument(
        "-m",
        "--model",
        type=str,
        help="临时覆盖 .env 中的模型名称（如 deepseek-chat / qwen-plus / gpt-4o-mini）",
    )
    parser.add_argument(
        "--no-images",
        action="store_true",
        help="仅润色文章，跳过配图提取与下载",
    )
    parser.add_argument(
        "--no-polish",
        action="store_true",
        help="仅提取关键词并配图，不对正文进行润色",
    )
    parser.add_argument(
        "--no-metadata",
        action="store_true",
        help="跳过备选标题与摘要生成",
    )
    parser.add_argument(
        "--no-html",
        action="store_true",
        help="跳过生成微信公众号一键排版 HTML 页面",
    )
    parser.add_argument(
        "--no-audit",
        action="store_true",
        help="跳过润色前后的去 AI 味体检评分",
    )
    parser.add_argument(
        "--audit-only",
        action="store_true",
        help="仅执行本地去 AI 味体检评分并输出诊断建议（无需 API Key，不生成文件）",
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="启动本地 Web 可视化工作台（浏览器粘贴体检、润色与一键复制公众号排版）",
    )
    parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="Web 工作台监听地址，默认 127.0.0.1",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Web 工作台监听端口，默认 8765",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="启动 Web 工作台时不自动打开浏览器",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="本地演示模式：不调用外部 API，直接生成示例输出产物",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _read_interactive_article() -> str:
    """支持多行粘贴文章，避免单个回车误提交。"""
    print("请粘贴公众号文章内容（支持多行；输入单独一行 END 或按 Ctrl+D 结束）：")
    lines: List[str] = []
    try:
        while True:
            line = input()
            if line.strip().upper() == "END":
                break
            lines.append(line)
    except EOFError:
        pass
    return "\n".join(lines).strip()


def main(argv: Optional[List[str]] = None) -> int:
    """CLI 主函数。"""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.web:
        from .web import serve_web

        config = AppConfig.from_env(
            output_dir_override=args.output,
            model_override=args.model,
        )
        serve_web(
            host=args.host,
            port=args.port,
            config=config,
            open_browser=not args.no_browser,
        )
        return 0

    if args.input is not None:
        if not args.input.exists():
            print(f"❌ 找不到输入路径：{args.input}", file=sys.stderr)
            return 1
        if args.input.is_dir():
            if args.audit_only:
                files = collect_article_files(args.input)
                if not files:
                    print(f"❌ 目录 {args.input} 中未找到 .md 或 .txt 文章文件。", file=sys.stderr)
                    return 1
                print(f"🩺 批量去 AI 味体检报告（共 {len(files)} 篇，0-100 越低越自然）：")
                for src_file in files:
                    metrics = audit_article(src_file.read_text(encoding="utf-8"))
                    print(
                        f"   - {src_file.name}：{metrics.ai_score} 分（{metrics.grade}，{metrics.char_count} 字，套话 {metrics.cliche_total} 处）"
                    )
                return 0

            config = AppConfig.from_env(
                output_dir_override=args.output,
                model_override=args.model,
            )
            options = PipelineOptions(
                style=args.style,
                image_count=args.images,
                orientation=args.orientation,
                image_provider=args.image_provider,
                wechat_theme=args.theme,
                enable_polish=not args.no_polish,
                enable_images=not args.no_images,
                enable_metadata=not args.no_metadata,
                enable_wechat_html=not args.no_html,
                enable_audit=not args.no_audit,
                dry_run=args.dry_run,
            )
            print(
                f"🚀 开始批量处理目录 {args.input}（模型：{config.openai_model}，风格：{options.style}，排版主题：{options.wechat_theme}）..."
            )
            try:
                batch = run_batch_pipeline(
                    input_dir=args.input,
                    config=config,
                    options=options,
                )
            except Exception as exc:
                print(f"❌ 批量处理失败：{exc}", file=sys.stderr)
                return 1

            print(
                f"\n✅ 批量处理完成！总计 {batch.total} 篇，成功 {batch.succeeded} 篇，失败 {batch.failed} 篇。"
            )
            for item in batch.items:
                if item.success:
                    print(f"   - ✅ {item.source_file.name} -> {item.output_dir}")
                else:
                    print(f"   - ❌ {item.source_file.name}：{item.error}")
            print(f"   - 汇总报告：{batch.report_path}")
            return 0 if batch.failed == 0 else 1

        article_text = args.input.read_text(encoding="utf-8")
    elif not sys.stdin.isatty():
        article_text = sys.stdin.read()
    else:
        article_text = _read_interactive_article()

    if not article_text.strip():
        print("❌ 文章内容不能为空。", file=sys.stderr)
        return 1

    if args.audit_only:
        metrics = audit_article(article_text)
        print("🩺 去 AI 味体检报告（0-100，越低越自然）")
        print(f"   - AI 味指数：{metrics.ai_score} 分（评级：{metrics.grade}）")
        print(f"   - 有效字数：{metrics.char_count} 字（预计阅读 {metrics.estimated_read_minutes} 分钟）")
        print(f"   - 长句占比：{round(metrics.long_sentence_ratio * 100)}%（超长段落：{metrics.long_paragraph_count} 个）")
        if metrics.cliche_hits:
            hits_str = "、".join(f"{k}×{v}" for k, v in list(metrics.cliche_hits.items())[:10])
            print(f"   - 命中套话（共 {metrics.cliche_total} 处）：{hits_str}")
        else:
            print("   - 命中套话：0 处")
        if metrics.suggestions:
            print("   - 优化建议：")
            for tip in metrics.suggestions:
                print(f"     • {tip}")
        return 0

    config = AppConfig.from_env(
        output_dir_override=args.output,
        model_override=args.model,
    )
    options = PipelineOptions(
        style=args.style,
        image_count=args.images,
        orientation=args.orientation,
        image_provider=args.image_provider,
        wechat_theme=args.theme,
        enable_polish=not args.no_polish,
        enable_images=not args.no_images,
        enable_metadata=not args.no_metadata,
        enable_wechat_html=not args.no_html,
        enable_audit=not args.no_audit,
        dry_run=args.dry_run,
    )

    print(
        f"🚀 开始处理文章（模型：{config.openai_model}，风格：{options.style}，排版主题：{options.wechat_theme}）..."
    )
    try:
        result = run_pipeline(article_text=article_text, config=config, options=options)
    except Exception as exc:
        print(f"❌ 处理失败：{exc}", file=sys.stderr)
        return 1

    for warning in result.warnings:
        print(f"⚠️  {warning}")

    if result.audit is not None:
        print(f"\n🩺 去 AI 味体检：{result.audit.summary_text}")

    print("\n✅ 处理完成！输出文件：")
    print(f"   - Markdown 成稿：{result.markdown_path}")
    if result.html_path:
        print(f"   - 公众号排版页：{result.html_path}（浏览器打开可一键复制进微信后台）")
    print(f"   - 运行报告：{result.report_path}")
    if result.images:
        print(f"   - 已下载配图：{len(result.images)} 张（位于 {result.output_dir / 'images'}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

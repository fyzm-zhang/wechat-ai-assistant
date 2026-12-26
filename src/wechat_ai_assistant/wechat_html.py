"""微信公众号一键排版 HTML 导出模块（多主题内联样式 + 智能配图嵌入）。"""

from __future__ import annotations

from dataclasses import dataclass
import html
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

from .ai_detector import AuditComparison
from .images import DownloadedImage
from .llm import ArticleMetadata, ImageSuggestion


@dataclass(frozen=True)
class WeChatTheme:
    """微信公众号内联排版主题配置。"""

    key: str
    name: str
    description: str
    primary: str
    primary_dark: str
    accent_bg: str
    quote_border: str
    text: str
    muted: str
    border: str
    code_bg: str
    code_text: str
    inline_code_bg: str
    inline_code_text: str


WECHAT_THEMES: Dict[str, WeChatTheme] = {
    "emerald": WeChatTheme(
        key="emerald",
        name="极简青",
        description="微信经典清爽翠青色系，百搭耐看",
        primary="#07C160",
        primary_dark="#05964B",
        accent_bg="#F2FBF6",
        quote_border="#07C160",
        text="#2C2C2C",
        muted="#7A7A7A",
        border="#E6EFEA",
        code_bg="#F6F8FA",
        code_text="#24292F",
        inline_code_bg="#ECF9F2",
        inline_code_text="#047857",
    ),
    "business": WeChatTheme(
        key="business",
        name="商务蓝",
        description="沉稳专业蓝调，适合职场、商业与行业分析",
        primary="#1E6FD9",
        primary_dark="#1554A8",
        accent_bg="#F2F7FD",
        quote_border="#1E6FD9",
        text="#262D38",
        muted="#6E7B8C",
        border="#E2E9F2",
        code_bg="#F4F7FB",
        code_text="#1F2937",
        inline_code_bg="#EBF3FC",
        inline_code_text="#1554A8",
    ),
    "warm": WeChatTheme(
        key="warm",
        name="温暖橙",
        description="柔和暖阳橘调，适合随笔、故事与生活方式",
        primary="#E67E22",
        primary_dark="#C06111",
        accent_bg="#FDF6EE",
        quote_border="#E67E22",
        text="#332B24",
        muted="#8A796B",
        border="#F2E4D5",
        code_bg="#FAF5F0",
        code_text="#3B312B",
        inline_code_bg="#FCEEE0",
        inline_code_text="#B8560A",
    ),
    "tech": WeChatTheme(
        key="tech",
        name="科技深灰",
        description="极客冷峻灰紫调，适合 AI、技术解读与产品评测",
        primary="#4F46E5",
        primary_dark="#3730A3",
        accent_bg="#F5F5FF",
        quote_border="#4F46E5",
        text="#1F2937",
        muted="#6B7280",
        border="#E5E7EB",
        code_bg="#1E2430",
        code_text="#E5E7EB",
        inline_code_bg="#EEF2FF",
        inline_code_text="#4338CA",
    ),
}

DEFAULT_THEME = "emerald"

_CHINESE_NUMBERS = {
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}

_FONT_FAMILY = (
    '-apple-system, BlinkMacSystemFont, "Helvetica Neue", "PingFang SC", '
    '"Hiragino Sans GB", "Microsoft YaHei UI", "Microsoft YaHei", Arial, sans-serif'
)
_MONO_FONT_FAMILY = (
    'Menlo, Monaco, Consolas, "Courier New", monospace'
)


def get_theme(theme_name: str) -> WeChatTheme:
    """获取指定主题，未知主题回退为默认极简青。"""
    return WECHAT_THEMES.get(theme_name, WECHAT_THEMES[DEFAULT_THEME])


def render_wechat_article_fragment(
    markdown_text: str,
    theme_name: str = DEFAULT_THEME,
    images: Optional[List[DownloadedImage]] = None,
    output_dir: Optional[Path] = None,
) -> str:
    """将 Markdown 正文与已下载配图渲染为可直接粘贴进微信编辑器的内联样式 HTML 片段。"""
    theme = get_theme(theme_name)
    blocks = _parse_markdown_blocks(markdown_text)

    rendered_blocks: List[Tuple[str, str]] = []
    for block_type, payload in blocks:
        html_str = _render_block(block_type, payload, theme)
        if html_str:
            rendered_blocks.append((block_type, html_str))

    if images:
        rendered_blocks = _inject_images(
            rendered_blocks=rendered_blocks,
            images=images,
            theme=theme,
            output_dir=output_dir,
        )

    inner_html = "\n".join(fragment for _, fragment in rendered_blocks)
    container_style = (
        f"font-family: {_FONT_FAMILY}; "
        f"font-size: 15px; "
        f"line-height: 1.8; "
        f"letter-spacing: 0.05em; "
        f"color: {theme.text}; "
        f"word-break: break-word; "
        f"padding: 4px 2px;"
    )
    return (
        f'<section id="wechat-article-content" style="{container_style}">\n'
        f"{inner_html}\n"
        f"</section>"
    )


def render_wechat_html_page(
    markdown_text: str,
    metadata: Optional[ArticleMetadata] = None,
    suggestions: Optional[List[ImageSuggestion]] = None,
    images: Optional[List[DownloadedImage]] = None,
    output_dir: Optional[Path] = None,
    theme_name: str = DEFAULT_THEME,
    audit: Optional[AuditComparison] = None,
) -> str:
    """生成完整的本地可预览 HTML 页面（含一键复制微信排版按钮、去 AI 味体检卡片、标题与摘要卡片）。"""
    theme = get_theme(theme_name)
    article_fragment = render_wechat_article_fragment(
        markdown_text=markdown_text,
        theme_name=theme.key,
        images=images,
        output_dir=output_dir,
    )

    meta = metadata or ArticleMetadata(titles=[], summary="")
    page_title = meta.titles[0] if meta.titles else "公众号排版预览"

    meta_panel_parts: List[str] = []
    if audit is not None:
        delta_text = (
            f"下降 {audit.score_delta} 分"
            if audit.score_delta > 0
            else (f"上升 {-audit.score_delta} 分" if audit.score_delta < 0 else "无变化")
        )
        removed_tags = "".join(
            f'<span class="audit-tag audit-tag-removed">已清除：{html.escape(w)}</span>'
            for w in audit.removed_cliches[:8]
        )
        remaining_tags = "".join(
            f'<span class="audit-tag audit-tag-remain">仍残留：{html.escape(w)}</span>'
            for w in audit.remaining_cliches[:6]
        )
        tags_html = (
            f'<div class="audit-tags">{removed_tags}{remaining_tags}</div>'
            if (removed_tags or remaining_tags)
            else ""
        )
        meta_panel_parts.append(
            f'<div class="meta-block">'
            f'<div class="meta-label">🩺 去 AI 味体检评分（0-100，越低越自然）'
            f'<span class="audit-badge">{audit.before.ai_score} → {audit.after.ai_score}（{delta_text} · {html.escape(audit.after.grade)}）</span>'
            f"</div>"
            f'<p class="meta-summary">{html.escape(audit.summary_text)} '
            f'字数约 {audit.after.char_count} 字，预计阅读 {audit.after.estimated_read_minutes} 分钟。</p>'
            f"{tags_html}"
            f"</div>"
        )
    if meta.titles:
        title_items = "\n".join(
            f'<li class="meta-title-item"><span>{html.escape(title)}</span>'
            f'<button type="button" class="mini-copy-btn" data-copy-text="{html.escape(title, quote=True)}">复制</button></li>'
            for title in meta.titles
        )
        meta_panel_parts.append(
            f'<div class="meta-block">'
            f'<div class="meta-label">推荐备选标题</div>'
            f'<ul class="meta-title-list">{title_items}</ul>'
            f"</div>"
        )
    if meta.summary:
        meta_panel_parts.append(
            f'<div class="meta-block">'
            f'<div class="meta-label">推荐公众号摘要'
            f'<button type="button" class="mini-copy-btn" data-copy-text="{html.escape(meta.summary, quote=True)}">复制摘要</button>'
            f"</div>"
            f'<p class="meta-summary">{html.escape(meta.summary)}</p>'
            f"</div>"
        )
    if not images and suggestions:
        suggestion_items = "\n".join(
            f"<li><strong>{html.escape(s.caption_zh or s.query_en)}</strong>"
            f"{'（' + html.escape(s.placement) + '）' if s.placement else ''}"
            f" — <code>{html.escape(s.query_en)}</code></li>"
            for s in suggestions
        )
        meta_panel_parts.append(
            f'<div class="meta-block">'
            f'<div class="meta-label">配图检索建议（未下载本地图时参考）</div>'
            f'<ul class="meta-suggestion-list">{suggestion_items}</ul>'
            f"</div>"
        )

    meta_panel_html = (
        f'<aside class="meta-panel">{"".join(meta_panel_parts)}</aside>'
        if meta_panel_parts
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(page_title)} - 微信公众号排版预览</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 24px 16px 64px;
      background: #f3f5f7;
      color: #222;
      font-family: {_FONT_FAMILY};
    }}
    .toolbar {{
      max-width: 760px;
      margin: 0 auto 18px;
      padding: 14px 18px;
      background: #ffffff;
      border: 1px solid #e5e7eb;
      border-radius: 12px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.04);
      position: sticky;
      top: 12px;
      z-index: 10;
    }}
    .toolbar-info {{
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }}
    .theme-badge {{
      display: inline-block;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      color: #fff;
      background: {theme.primary};
    }}
    .toolbar-tip {{
      font-size: 13px;
      color: #666;
    }}
    .copy-btn {{
      border: none;
      border-radius: 8px;
      padding: 10px 18px;
      font-size: 14px;
      font-weight: 600;
      color: #fff;
      background: {theme.primary};
      cursor: pointer;
      transition: opacity 0.15s ease, transform 0.1s ease;
    }}
    .copy-btn:hover {{ opacity: 0.92; }}
    .copy-btn:active {{ transform: scale(0.98); }}
    .copy-status {{
      font-size: 13px;
      color: {theme.primary_dark};
      font-weight: 500;
      min-width: 96px;
      text-align: right;
    }}
    .meta-panel {{
      max-width: 760px;
      margin: 0 auto 18px;
      padding: 16px 20px;
      background: #ffffff;
      border: 1px solid #e5e7eb;
      border-radius: 12px;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.03);
    }}
    .meta-block + .meta-block {{
      margin-top: 14px;
      padding-top: 14px;
      border-top: 1px dashed #e5e7eb;
    }}
    .meta-label {{
      font-size: 13px;
      font-weight: 600;
      color: #4b5563;
      margin-bottom: 8px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    .meta-title-list, .meta-suggestion-list {{
      margin: 0;
      padding-left: 18px;
      font-size: 14px;
      line-height: 1.7;
    }}
    .meta-title-item {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      margin-bottom: 6px;
    }}
    .meta-summary {{
      margin: 0;
      font-size: 14px;
      line-height: 1.7;
      color: #374151;
    }}
    .mini-copy-btn {{
      border: 1px solid #d1d5db;
      background: #f9fafb;
      color: #374151;
      border-radius: 6px;
      padding: 2px 8px;
      font-size: 12px;
      cursor: pointer;
      flex-shrink: 0;
    }}
    .mini-copy-btn:hover {{
      border-color: {theme.primary};
      color: {theme.primary_dark};
    }}
    .audit-badge {{
      display: inline-block;
      padding: 2px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      color: {theme.primary_dark};
      background: {theme.accent_bg};
      border: 1px solid {theme.border};
    }}
    .audit-tags {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 8px;
    }}
    .audit-tag {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 6px;
      font-size: 12px;
    }}
    .audit-tag-removed {{
      background: #ecfdf5;
      color: #047857;
    }}
    .audit-tag-remain {{
      background: #fff7ed;
      color: #c2410c;
    }}
    .phone-frame {{
      max-width: 760px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #e5e7eb;
      border-radius: 14px;
      padding: 32px 28px;
      box-shadow: 0 6px 24px rgba(0, 0, 0, 0.05);
    }}
    @media (max-width: 640px) {{
      .phone-frame {{ padding: 20px 16px; }}
      .toolbar {{ position: static; }}
    }}
  </style>
</head>
<body>
  <div class="toolbar">
    <div class="toolbar-info">
      <span class="theme-badge">主题：{html.escape(theme.name)} ({html.escape(theme.key)})</span>
      <span class="toolbar-tip">点击右侧按钮复制，再直接粘贴到微信公众号编辑器即可保留全部样式</span>
    </div>
    <div style="display:flex;align-items:center;gap:10px;">
      <span id="copy-status" class="copy-status"></span>
      <button id="copy-wechat-btn" type="button" class="copy-btn">一键复制公众号排版</button>
    </div>
  </div>
  {meta_panel_html}
  <main class="phone-frame">
    {article_fragment}
  </main>
  <script>
    (function () {{
      var copyBtn = document.getElementById("copy-wechat-btn");
      var statusEl = document.getElementById("copy-status");
      var contentEl = document.getElementById("wechat-article-content");

      function showStatus(msg) {{
        statusEl.textContent = msg;
        window.setTimeout(function () {{
          if (statusEl.textContent === msg) statusEl.textContent = "";
        }}, 2800);
      }}

      function copyWithSelection(node) {{
        var selection = window.getSelection();
        var range = document.createRange();
        range.selectNodeContents(node);
        selection.removeAllRanges();
        selection.addRange(range);
        var ok = false;
        try {{
          ok = document.execCommand("copy");
        }} catch (e) {{
          ok = false;
        }}
        selection.removeAllRanges();
        return ok;
      }}

      copyBtn.addEventListener("click", function () {{
        if (!contentEl) return;
        if (navigator.clipboard && window.ClipboardItem) {{
          var htmlBlob = new Blob([contentEl.outerHTML], {{ type: "text/html" }});
          var textBlob = new Blob([contentEl.innerText], {{ type: "text/plain" }});
          navigator.clipboard.write([
            new ClipboardItem({{ "text/html": htmlBlob, "text/plain": textBlob }})
          ]).then(function () {{
            showStatus("已复制，快去微信粘贴！");
          }}).catch(function () {{
            showStatus(copyWithSelection(contentEl) ? "已复制，快去微信粘贴！" : "请手动全选正文复制");
          }});
        }} else {{
          showStatus(copyWithSelection(contentEl) ? "已复制，快去微信粘贴！" : "请手动全选正文复制");
        }}
      }});

      document.querySelectorAll(".mini-copy-btn").forEach(function (btn) {{
        btn.addEventListener("click", function () {{
          var text = btn.getAttribute("data-copy-text") || "";
          if (navigator.clipboard && navigator.clipboard.writeText) {{
            navigator.clipboard.writeText(text).then(function () {{
              var old = btn.textContent;
              btn.textContent = "已复制";
              window.setTimeout(function () {{ btn.textContent = old; }}, 1500);
            }});
          }}
        }});
      }});
    }})();
  </script>
</body>
</html>
"""


def _parse_markdown_blocks(markdown_text: str) -> List[Tuple[str, object]]:
    """将常见 Markdown 文本解析为结构化块列表（零第三方依赖）。"""
    lines = markdown_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: List[Tuple[str, object]] = []
    i = 0
    total = len(lines)

    while i < total:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 代码块 ```lang
        fence_match = re.match(r"^```([a-zA-Z0-9_+-]*)\s*$", stripped)
        if fence_match:
            lang = fence_match.group(1).strip()
            code_lines: List[str] = []
            i += 1
            while i < total and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < total:
                i += 1
            blocks.append(("code", (lang, "\n".join(code_lines))))
            continue

        # 分隔线 --- / *** / ___
        if re.match(r"^([-*_])\1{2,}\s*$", stripped):
            blocks.append(("hr", ""))
            i += 1
            continue

        # 标题 # ~ ####
        heading_match = re.match(r"^(#{1,4})\s+(.+?)\s*#*$", stripped)
        if heading_match:
            level = len(heading_match.group(1))
            blocks.append((f"h{level}", heading_match.group(2).strip()))
            i += 1
            continue

        # 独立图片行 ![alt](url)
        img_match = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$", stripped)
        if img_match:
            blocks.append(("image", (img_match.group(1).strip(), img_match.group(2).strip())))
            i += 1
            continue

        # 引用块 > ...
        if stripped.startswith(">"):
            quote_lines: List[str] = []
            while i < total and lines[i].strip().startswith(">"):
                quote_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            blocks.append(("blockquote", "\n".join(quote_lines)))
            continue

        # Markdown 表格
        if (
            "|" in stripped
            and i + 1 < total
            and re.match(r"^\|?[\s:-]+\|[\s|:-]*$", lines[i + 1].strip())
        ):
            header_cells = _split_table_row(stripped)
            i += 2
            body_rows: List[List[str]] = []
            while i < total and "|" in lines[i].strip() and lines[i].strip():
                body_rows.append(_split_table_row(lines[i].strip()))
                i += 1
            blocks.append(("table", (header_cells, body_rows)))
            continue

        # 无序列表 - / * / •
        if re.match(r"^[-*•]\s+.+", stripped):
            items: List[str] = []
            while i < total and re.match(r"^[-*•]\s+.+", lines[i].strip()):
                items.append(re.sub(r"^[-*•]\s+", "", lines[i].strip()))
                i += 1
            blocks.append(("ul", items))
            continue

        # 有序列表 1. ...
        if re.match(r"^\d+\.\s+.+", stripped):
            items = []
            while i < total and re.match(r"^\d+\.\s+.+", lines[i].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            blocks.append(("ol", items))
            continue

        # 普通段落：合并连续非特殊行
        para_lines: List[str] = []
        while i < total:
            cur = lines[i].strip()
            if not cur or _is_block_start(lines, i):
                break
            para_lines.append(cur)
            i += 1
        if para_lines:
            blocks.append(("p", " ".join(para_lines)))

    return blocks


def _is_block_start(lines: List[str], idx: int) -> bool:
    """判断当前行是否为新的 Markdown 块级元素起点。"""
    stripped = lines[idx].strip()
    if not stripped:
        return True
    if stripped.startswith("```") or stripped.startswith(">"):
        return True
    if re.match(r"^#{1,4}\s+", stripped):
        return True
    if re.match(r"^([-*_])\1{2,}\s*$", stripped):
        return True
    if re.match(r"^[-*•]\s+.+", stripped) or re.match(r"^\d+\.\s+.+", stripped):
        return True
    if re.match(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$", stripped):
        return True
    if (
        "|" in stripped
        and idx + 1 < len(lines)
        and re.match(r"^\|?[\s:-]+\|[\s|:-]*$", lines[idx + 1].strip())
    ):
        return True
    return False


def _split_table_row(row: str) -> List[str]:
    """拆分单行 Markdown 表格单元格。"""
    trimmed = row.strip().strip("|")
    return [cell.strip() for cell in trimmed.split("|")]


def _render_inline(text: str, theme: WeChatTheme) -> str:
    """渲染行内 Markdown 语法为内联样式 HTML。"""
    code_placeholders: List[str] = []
    link_placeholders: List[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        code_content = html.escape(match.group(1))
        styled = (
            f'<code style="font-family: {_MONO_FONT_FAMILY}; font-size: 13.5px; '
            f"background-color: {theme.inline_code_bg}; color: {theme.inline_code_text}; "
            f'padding: 2px 6px; border-radius: 4px; margin: 0 2px;">{code_content}</code>'
        )
        token = f"@@INLINECODE{len(code_placeholders)}@@"
        code_placeholders.append(styled)
        return token

    def _stash_link(match: re.Match[str]) -> str:
        label = html.escape(match.group(1), quote=False)
        url = html.escape(match.group(2).strip(), quote=True)
        styled = (
            f'<a href="{url}" style="color: {theme.primary_dark}; '
            f'text-decoration: none; border-bottom: 1px solid {theme.primary};">{label}</a>'
        )
        token = f"@@INLINELINK{len(link_placeholders)}@@"
        link_placeholders.append(styled)
        return token

    # 1. 先提取行内代码与链接并保护，避免 URL 被双重转义或被粗体/斜体正则误伤
    escaped = re.sub(r"`([^`]+)`", _stash_code, text)
    escaped = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", _stash_link, escaped)
    # 2. 对其余普通文本做 HTML 转义
    escaped = html.escape(escaped, quote=False)

    # 3. 粗体 **text** 或 __text__
    escaped = re.sub(
        r"\*\*(.+?)\*\*",
        rf'<strong style="font-weight: 700; color: {theme.text};">\1</strong>',
        escaped,
    )
    escaped = re.sub(
        r"__(.+?)__",
        rf'<strong style="font-weight: 700; color: {theme.text};">\1</strong>',
        escaped,
    )

    # 4. 删除线 ~~text~~
    escaped = re.sub(
        r"~~(.+?)~~",
        rf'<del style="color: {theme.muted}; text-decoration: line-through;">\1</del>',
        escaped,
    )

    # 5. 斜体 *text*
    escaped = re.sub(
        r"(?<!\*)\*([^*]+)\*(?!\*)",
        r'<em style="font-style: italic;">\1</em>',
        escaped,
    )

    # 6. 还原行内链接与行内代码
    for idx, link_html in enumerate(link_placeholders):
        escaped = escaped.replace(f"@@INLINELINK{idx}@@", link_html)
    for idx, code_html in enumerate(code_placeholders):
        escaped = escaped.replace(f"@@INLINECODE{idx}@@", code_html)

    return escaped


def _render_block(block_type: str, payload: object, theme: WeChatTheme) -> str:
    """将单个解析后的 Markdown 块渲染为微信内联样式 HTML。"""
    if block_type == "h1":
        content = _render_inline(str(payload), theme)
        return (
            f'<h1 style="font-size: 21px; font-weight: 700; color: {theme.text}; '
            f"line-height: 1.4; margin: 26px 0 16px; padding-bottom: 8px; "
            f'border-bottom: 2px solid {theme.primary};">{content}</h1>'
        )

    if block_type == "h2":
        content = _render_inline(str(payload), theme)
        return (
            f'<h2 style="font-size: 18px; font-weight: 700; color: {theme.text}; '
            f"line-height: 1.45; margin: 28px 0 14px; padding: 6px 12px; "
            f'border-left: 4px solid {theme.primary}; background-color: {theme.accent_bg}; '
            f'border-radius: 0 6px 6px 0;">{content}</h2>'
        )

    if block_type == "h3":
        content = _render_inline(str(payload), theme)
        return (
            f'<h3 style="font-size: 16px; font-weight: 700; color: {theme.primary_dark}; '
            f'line-height: 1.5; margin: 22px 0 10px;">{content}</h3>'
        )

    if block_type == "h4":
        content = _render_inline(str(payload), theme)
        return (
            f'<h4 style="font-size: 15px; font-weight: 700; color: {theme.text}; '
            f'line-height: 1.5; margin: 18px 0 8px;">{content}</h4>'
        )

    if block_type == "p":
        content = _render_inline(str(payload), theme)
        return f'<p style="margin: 0 0 16px; line-height: 1.8; color: {theme.text};">{content}</p>'

    if block_type == "blockquote":
        raw_lines = str(payload).split("\n")
        inner = "<br/>".join(_render_inline(line, theme) for line in raw_lines)
        return (
            f'<blockquote style="margin: 18px 0; padding: 12px 16px; '
            f"background-color: {theme.accent_bg}; border-left: 4px solid {theme.quote_border}; "
            f'border-radius: 0 6px 6px 0; color: {theme.muted}; font-size: 14.5px; line-height: 1.75;">'
            f"{inner}</blockquote>"
        )

    if block_type == "ul":
        items = payload if isinstance(payload, list) else []
        li_html = "".join(
            f'<li style="margin: 6px 0; line-height: 1.75;">{_render_inline(str(item), theme)}</li>'
            for item in items
        )
        return (
            f'<ul style="margin: 12px 0 18px; padding-left: 22px; color: {theme.text};">'
            f"{li_html}</ul>"
        )

    if block_type == "ol":
        items = payload if isinstance(payload, list) else []
        li_html = "".join(
            f'<li style="margin: 6px 0; line-height: 1.75;">{_render_inline(str(item), theme)}</li>'
            for item in items
        )
        return (
            f'<ol style="margin: 12px 0 18px; padding-left: 22px; color: {theme.text};">'
            f"{li_html}</ol>"
        )

    if block_type == "code":
        lang, code_text = payload if isinstance(payload, tuple) else ("", str(payload))
        escaped_code = html.escape(str(code_text))
        lang_tag = (
            f'<div style="font-size: 11px; color: {theme.muted}; margin-bottom: 6px; '
            f'text-transform: uppercase;">{html.escape(str(lang))}</div>'
            if lang
            else ""
        )
        return (
            f'<section style="margin: 18px 0; padding: 14px 16px; background-color: {theme.code_bg}; '
            f'border-radius: 8px; border: 1px solid {theme.border}; overflow-x: auto;">'
            f"{lang_tag}"
            f'<pre style="margin: 0; font-family: {_MONO_FONT_FAMILY}; font-size: 13px; '
            f'line-height: 1.65; color: {theme.code_text}; white-space: pre-wrap; word-break: break-all;">'
            f"<code>{escaped_code}</code></pre></section>"
        )

    if block_type == "table":
        headers, rows = payload if isinstance(payload, tuple) else ([], [])
        th_html = "".join(
            f'<th style="padding: 8px 10px; border: 1px solid {theme.border}; '
            f'background-color: {theme.accent_bg}; text-align: left; font-weight: 600;">'
            f"{_render_inline(str(cell), theme)}</th>"
            for cell in headers
        )
        tr_html = "".join(
            "<tr>"
            + "".join(
                f'<td style="padding: 8px 10px; border: 1px solid {theme.border};">'
                f"{_render_inline(str(cell), theme)}</td>"
                for cell in row
            )
            + "</tr>"
            for row in rows
        )
        return (
            f'<table style="width: 100%; border-collapse: collapse; margin: 18px 0; '
            f'font-size: 14px; line-height: 1.6;">'
            f"<thead><tr>{th_html}</tr></thead><tbody>{tr_html}</tbody></table>"
        )

    if block_type == "hr":
        return (
            f'<hr style="border: none; border-top: 1px solid {theme.border}; margin: 24px 0;" />'
        )

    if block_type == "image":
        alt, src = payload if isinstance(payload, tuple) else ("", "")
        return _render_figure(
            src=str(src),
            caption=str(alt),
            credit_html="",
            theme=theme,
        )

    return ""


def _render_figure(
    src: str,
    caption: str,
    credit_html: str,
    theme: WeChatTheme,
) -> str:
    """渲染微信公众号风格的配图卡片（含图注与可选摄影师署名）。"""
    safe_src = html.escape(src, quote=True)
    safe_alt = html.escape(caption or "文章配图", quote=True)
    caption_parts: List[str] = []
    if caption:
        caption_parts.append(html.escape(caption))
    if credit_html:
        caption_parts.append(credit_html)
    caption_html = (
        f'<figcaption style="margin-top: 8px; font-size: 12.5px; color: {theme.muted}; '
        f'text-align: center; line-height: 1.5;">{" · ".join(caption_parts)}</figcaption>'
        if caption_parts
        else ""
    )
    return (
        f'<figure style="margin: 22px 0; padding: 0; text-align: center;">'
        f'<img src="{safe_src}" alt="{safe_alt}" '
        f'style="max-width: 100%; height: auto; display: block; margin: 0 auto; border-radius: 6px;" />'
        f"{caption_html}"
        f"</figure>"
    )


def _build_image_figure(
    img: DownloadedImage,
    theme: WeChatTheme,
    output_dir: Optional[Path],
) -> str:
    """根据 DownloadedImage 构造内联样式配图卡片。"""
    src_path = img.local_path
    if output_dir is not None:
        try:
            src_path = img.local_path.relative_to(output_dir)
        except ValueError:
            src_path = img.local_path
    src = src_path.as_posix()

    caption = img.caption_zh or img.query_en
    provider_label = "Pexels" if img.provider == "pexels" else "Unsplash"
    credit_html = ""
    if img.photographer:
        safe_name = html.escape(img.photographer)
        if img.photographer_url:
            safe_url = html.escape(img.photographer_url, quote=True)
            credit_html = (
                f'图源 <a href="{safe_url}" style="color: {theme.muted}; '
                f'text-decoration: underline;">{safe_name}</a> / {provider_label}'
            )
        else:
            credit_html = f"图源 {safe_name} / {provider_label}"

    return _render_figure(src=src, caption=caption, credit_html=credit_html, theme=theme)


def _parse_placement_target(placement: str) -> Tuple[str, int]:
    """解析建议插入位置文本，返回 (kind, index)。

    kind:
      - "top": 封面图 / 首图 / 开头
      - "paragraph": 第 N 段后（index >= 1）
      - "bottom": 文末 / 结尾
      - "auto": 未明确指定，由系统均匀分布
    """
    text = (placement or "").strip()
    if not text:
        return ("auto", 0)
    if any(kw in text for kw in ("封面", "首图", "开头", "顶部")):
        return ("top", 0)
    if any(kw in text for kw in ("文末", "结尾", "末尾", "最后")):
        return ("bottom", 0)

    digit_match = re.search(r"第\s*(\d+)\s*[段节部分]", text)
    if digit_match:
        return ("paragraph", max(1, int(digit_match.group(1))))

    cn_match = re.search(r"第\s*([一二三四五六七八九十])\s*[段节部分]", text)
    if cn_match:
        return ("paragraph", _CHINESE_NUMBERS.get(cn_match.group(1), 1))

    return ("auto", 0)


def _inject_images(
    rendered_blocks: List[Tuple[str, str]],
    images: List[DownloadedImage],
    theme: WeChatTheme,
    output_dir: Optional[Path],
) -> List[Tuple[str, str]]:
    """按 placement 建议将配图自动嵌入正文合适位置。"""
    paragraph_indices = [
        idx for idx, (btype, _) in enumerate(rendered_blocks) if btype == "p"
    ]

    top_figures: List[Tuple[str, str]] = []
    after_block_figures: Dict[int, List[Tuple[str, str]]] = {}
    bottom_figures: List[Tuple[str, str]] = []
    auto_images: List[DownloadedImage] = []

    for img in images:
        kind, num = _parse_placement_target(img.placement)
        fig = ("figure", _build_image_figure(img, theme=theme, output_dir=output_dir))
        if kind == "top":
            top_figures.append(fig)
        elif kind == "bottom":
            bottom_figures.append(fig)
        elif kind == "paragraph" and paragraph_indices:
            target_p_idx = paragraph_indices[min(num - 1, len(paragraph_indices) - 1)]
            after_block_figures.setdefault(target_p_idx, []).append(fig)
        else:
            auto_images.append(img)

    # 未指定具体位置的配图按正文段落均匀分布
    if auto_images:
        if paragraph_indices:
            step = max(1, len(paragraph_indices) // (len(auto_images) + 1))
            for i, img in enumerate(auto_images, start=1):
                p_pos = min(i * step - 1, len(paragraph_indices) - 1)
                target_idx = paragraph_indices[p_pos]
                fig = ("figure", _build_image_figure(img, theme=theme, output_dir=output_dir))
                after_block_figures.setdefault(target_idx, []).append(fig)
        else:
            for img in auto_images:
                fig = ("figure", _build_image_figure(img, theme=theme, output_dir=output_dir))
                bottom_figures.append(fig)

    merged: List[Tuple[str, str]] = []
    merged.extend(top_figures)
    for idx, block in enumerate(rendered_blocks):
        merged.append(block)
        if idx in after_block_figures:
            merged.extend(after_block_figures[idx])
    merged.extend(bottom_figures)
    return merged

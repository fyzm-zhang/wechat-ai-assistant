"""微信公众号一键排版 HTML 导出模块单元测试。"""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from wechat_ai_assistant.cli import build_parser
from wechat_ai_assistant.images import DownloadedImage
from wechat_ai_assistant.llm import ArticleMetadata, ImageSuggestion
from wechat_ai_assistant.wechat_html import (
    WECHAT_THEMES,
    _parse_placement_target,
    render_wechat_article_fragment,
    render_wechat_html_page,
)


class TestWeChatHtmlRenderer(unittest.TestCase):
    def test_render_markdown_elements_with_inline_styles(self) -> None:
        md = """# 主标题

## 第一节：核心观点

这是一段包含 **加粗文字**、*斜体*、`inline_code`、~~旧说法~~ 和 [参考链接](https://example.com) 的正文。

> 这是一段引用金句。

- 要点一
- 要点二

1. 步骤一
2. 步骤二

```python
print("hello <wechat>")
```

| 维度 | 说明 |
| --- | --- |
| 排版 | 微信内联样式 |

---
"""
        fragment = render_wechat_article_fragment(md, theme_name="business")
        self.assertIn('id="wechat-article-content"', fragment)
        self.assertIn("#1E6FD9", fragment)  # business 主题主色
        self.assertIn("<h1 style=", fragment)
        self.assertIn("<h2 style=", fragment)
        self.assertIn("<strong style=", fragment)
        self.assertIn("<em style=", fragment)
        self.assertIn("<code style=", fragment)
        self.assertIn("<del style=", fragment)
        self.assertIn('href="https://example.com"', fragment)
        self.assertIn("<blockquote style=", fragment)
        self.assertIn("<ul style=", fragment)
        self.assertIn("<ol style=", fragment)
        self.assertIn("&lt;wechat&gt;", fragment)
        self.assertIn("<table style=", fragment)
        self.assertIn("<hr style=", fragment)

    def test_all_themes_render_distinct_primary_colors(self) -> None:
        for key, theme in WECHAT_THEMES.items():
            fragment = render_wechat_article_fragment("## 测试小标题\n\n正文段落。", theme_name=key)
            self.assertIn(theme.primary, fragment)

    def test_html_escaping_prevents_raw_script_injection(self) -> None:
        fragment = render_wechat_article_fragment(
            "正常内容 <script>alert(1)</script> 和 **<b>粗体</b>**",
            theme_name="emerald",
        )
        self.assertNotIn("<script>alert(1)</script>", fragment)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", fragment)

    def test_inline_link_preserves_query_params_and_underscores(self) -> None:
        fragment = render_wechat_article_fragment(
            "参考 [官方文档](https://example.com/a__b__c?x=1&y=2) 获取更多信息。",
            theme_name="emerald",
        )
        self.assertIn('href="https://example.com/a__b__c?x=1&amp;y=2"', fragment)
        self.assertNotIn("&amp;amp;", fragment)
        self.assertNotIn("<strong", fragment)

    def test_parse_placement_target(self) -> None:
        self.assertEqual(_parse_placement_target("封面图"), ("top", 0))
        self.assertEqual(_parse_placement_target("第2段后"), ("paragraph", 2))
        self.assertEqual(_parse_placement_target("第三段后"), ("paragraph", 3))
        self.assertEqual(_parse_placement_target("文末总结"), ("bottom", 0))
        self.assertEqual(_parse_placement_target("任意合适位置"), ("auto", 0))

    def test_inject_images_by_placement(self) -> None:
        md = "第一段正文。\n\n第二段正文。\n\n第三段正文。"
        out_dir = Path("/tmp/demo_out")
        images = [
            DownloadedImage(
                query_en="cover desk",
                caption_zh="封面图注",
                placement="封面图",
                local_path=out_dir / "images" / "01_cover.jpg",
                source_url="https://unsplash.com/photos/1",
                photographer="Alice",
                photographer_url="https://unsplash.com/@alice",
            ),
            DownloadedImage(
                query_en="middle coffee",
                caption_zh="中段配图",
                placement="第2段后",
                local_path=out_dir / "images" / "02_mid.jpg",
                source_url="https://unsplash.com/photos/2",
                photographer="Bob",
                photographer_url="",
            ),
            DownloadedImage(
                query_en="ending sunset",
                caption_zh="文末配图",
                placement="文末",
                local_path=out_dir / "images" / "03_end.jpg",
                source_url="https://unsplash.com/photos/3",
                photographer="Carol",
                photographer_url="",
            ),
        ]

        fragment = render_wechat_article_fragment(
            md,
            theme_name="warm",
            images=images,
            output_dir=out_dir,
        )
        pos_cover = fragment.index("images/01_cover.jpg")
        pos_p1 = fragment.index("第一段正文。")
        pos_p2 = fragment.index("第二段正文。")
        pos_mid = fragment.index("images/02_mid.jpg")
        pos_p3 = fragment.index("第三段正文。")
        pos_end = fragment.index("images/03_end.jpg")

        self.assertLess(pos_cover, pos_p1)
        self.assertLess(pos_p2, pos_mid)
        self.assertLess(pos_mid, pos_p3)
        self.assertLess(pos_p3, pos_end)
        self.assertIn("Alice", fragment)
        self.assertIn("Bob", fragment)

    def test_render_full_html_page_contains_copy_button_and_metadata(self) -> None:
        html_page = render_wechat_html_page(
            markdown_text="## 小标题\n\n测试正文。",
            metadata=ArticleMetadata(
                titles=["备选标题一", "备选标题二"],
                summary="这是一句 50 字以内的推荐摘要。",
            ),
            suggestions=[ImageSuggestion("warm coffee", "暖光咖啡", "封面图")],
            images=[],
            theme_name="tech",
        )
        self.assertIn("<!DOCTYPE html>", html_page)
        self.assertIn("一键复制公众号排版", html_page)
        self.assertIn("备选标题一", html_page)
        self.assertIn("这是一句 50 字以内的推荐摘要。", html_page)
        self.assertIn("科技深灰", html_page)
        self.assertIn("warm coffee", html_page)

    def test_cli_parser_supports_theme_and_no_html(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["-t", "tech", "--no-html"])
        self.assertEqual(args.theme, "tech")
        self.assertTrue(args.no_html)


if __name__ == "__main__":
    unittest.main()

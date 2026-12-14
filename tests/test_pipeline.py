"""wechat-ai-assistant 单元测试（使用 Mock，无需真实 API Key）。"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from wechat_ai_assistant.config import AppConfig
from wechat_ai_assistant.images import UnsplashClient, sanitize_filename
from wechat_ai_assistant.llm import (
    ArticleMetadata,
    ImageSuggestion,
    LLMService,
    _parse_image_suggestions,
    _parse_metadata,
)
from wechat_ai_assistant.pipeline import PipelineOptions, run_pipeline


class TestHelpers(unittest.TestCase):
    def test_sanitize_filename(self) -> None:
        self.assertEqual(sanitize_filename("Morning Coffee & Desk!"), "morning_coffee_desk")
        self.assertEqual(sanitize_filename("   "), "image")

    def test_parse_image_suggestions_json_with_fence(self) -> None:
        raw = """```json
        [
          {"query_en": "minimalist desk coffee", "caption_zh": "清晨书桌", "placement": "封面图"},
          {"query_en": "person writing notebook", "caption_zh": "手写笔记", "placement": "第2段后"}
        ]
        ```"""
        items = _parse_image_suggestions(raw, limit=3)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].query_en, "minimalist desk coffee")
        self.assertEqual(items[0].placement, "封面图")

    def test_parse_image_suggestions_fallback_csv(self) -> None:
        items = _parse_image_suggestions("coffee desk, laptop coding, city night", limit=2)
        self.assertEqual([i.query_en for i in items], ["coffee desk", "laptop coding"])

    def test_parse_metadata(self) -> None:
        raw = '{"titles": ["标题A", "标题B"], "summary": "一句简洁摘要"}'
        meta = _parse_metadata(raw)
        self.assertEqual(meta.titles, ["标题A", "标题B"])
        self.assertEqual(meta.summary, "一句简洁摘要")


class TestUnsplashAndPipeline(unittest.TestCase):
    def test_unsplash_download_deduplicates_photos(self) -> None:
        mock_session = MagicMock()
        search_resp = MagicMock()
        search_resp.json.return_value = {
            "results": [
                {
                    "id": "photo-1",
                    "urls": {"regular": "https://images.example.com/1.jpg"},
                    "links": {"html": "https://unsplash.com/photos/1"},
                    "user": {
                        "name": "Alice",
                        "links": {"html": "https://unsplash.com/@alice"},
                    },
                }
            ]
        }
        img_resp = MagicMock()
        img_resp.content = b"fake-jpeg-bytes"
        mock_session.get.side_effect = [search_resp, img_resp]

        client = UnsplashClient(access_key="test-key", session=mock_session)
        with tempfile.TemporaryDirectory() as tmp:
            downloaded = client.download_for_suggestions(
                [ImageSuggestion("coffee morning", "晨间咖啡", "封面图")],
                save_dir=Path(tmp) / "images",
            )
            self.assertEqual(len(downloaded), 1)
            self.assertTrue(downloaded[0].local_path.exists())
            self.assertEqual(downloaded[0].photographer, "Alice")

    def test_unsplash_download_skips_failed_image_and_continues(self) -> None:
        mock_session = MagicMock()
        good_search = MagicMock()
        good_search.json.return_value = {
            "results": [
                {
                    "id": "photo-ok",
                    "urls": {"regular": "https://images.example.com/ok.jpg"},
                    "links": {"html": "https://unsplash.com/photos/ok"},
                    "user": {
                        "name": "Dana",
                        "links": {"html": "https://unsplash.com/@dana"},
                    },
                }
            ]
        }
        good_img = MagicMock()
        good_img.content = b"ok-jpeg"
        mock_session.get.side_effect = [RuntimeError("network timeout"), good_search, good_img]

        client = UnsplashClient(access_key="test-key", session=mock_session)
        with tempfile.TemporaryDirectory() as tmp:
            downloaded = client.download_for_suggestions(
                [
                    ImageSuggestion("broken query", "失败配图", "封面图"),
                    ImageSuggestion("sunny desk", "成功配图", "第2段后"),
                ],
                save_dir=Path(tmp) / "images",
            )
            self.assertEqual(len(downloaded), 1)
            self.assertEqual(downloaded[0].photographer, "Dana")

    def test_run_pipeline_end_to_end_with_mocks(self) -> None:
        mock_llm = MagicMock(spec=LLMService)
        mock_llm.humanize_article.return_value = "润色后的温暖口语正文。"
        mock_llm.generate_metadata.return_value = ArticleMetadata(
            titles=["为什么你的公众号文章总像 AI 写的？"],
            summary="三步去掉文章塑料味，并配上高质量实拍图。",
        )
        mock_llm.extract_image_suggestions.return_value = [
            ImageSuggestion("warm desk lamp", "暖光书桌", "封面图")
        ]

        mock_session = MagicMock()
        search_resp = MagicMock()
        search_resp.json.return_value = {
            "results": [
                {
                    "id": "p-99",
                    "urls": {"regular": "https://images.example.com/99.jpg"},
                    "links": {"html": "https://unsplash.com/photos/99"},
                    "user": {"name": "Bob", "links": {"html": "https://unsplash.com/@bob"}},
                }
            ]
        }
        img_resp = MagicMock()
        img_resp.content = b"jpeg-data"
        mock_session.get.side_effect = [search_resp, img_resp]
        unsplash = UnsplashClient(access_key="demo", session=mock_session)

        with tempfile.TemporaryDirectory() as tmp:
            config = AppConfig(
                openai_api_key="sk-test",
                openai_base_url=None,
                openai_model="gpt-4o-mini",
                unsplash_access_key="demo",
                output_dir=Path(tmp),
            )
            result = run_pipeline(
                article_text="这是一篇测试文章初稿。",
                config=config,
                options=PipelineOptions(style="warm", image_count=1),
                llm_service=mock_llm,
                unsplash_client=unsplash,
            )

            self.assertTrue(result.markdown_path.exists())
            self.assertTrue(result.report_path.exists())
            self.assertIsNotNone(result.html_path)
            self.assertTrue(result.html_path.exists())
            self.assertTrue((Path(tmp) / "润色后文章.txt").exists())
            self.assertEqual(len(result.images), 1)

            md_text = result.markdown_path.read_text(encoding="utf-8")
            self.assertIn("润色后的温暖口语正文。", md_text)
            self.assertIn("Bob", md_text)

            html_text = result.html_path.read_text(encoding="utf-8")
            self.assertIn('id="wechat-article-content"', html_text)
            self.assertIn("润色后的温暖口语正文。", html_text)
            self.assertIn("images/01_warm_desk_lamp.jpg", html_text)
            self.assertIn("Bob", html_text)

            report = json.loads(result.report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["model"], "gpt-4o-mini")
            self.assertEqual(len(report["images"]), 1)
            self.assertEqual(report["outputs"]["wechat_html"], str(result.html_path))

    def test_run_pipeline_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = AppConfig(
                openai_api_key=None,
                openai_base_url=None,
                output_dir=Path(tmp),
            )
            result = run_pipeline(
                article_text="测试预览模式。",
                config=config,
                options=PipelineOptions(dry_run=True, wechat_theme="business"),
            )
            self.assertTrue(result.markdown_path.exists())
            self.assertIsNotNone(result.html_path)
            self.assertTrue(result.html_path.exists())
            self.assertIn("DRY-RUN", result.polished_article)
            self.assertIn("#1E6FD9", result.html_path.read_text(encoding="utf-8"))

    def test_run_pipeline_can_disable_wechat_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = AppConfig(
                openai_api_key=None,
                openai_base_url=None,
                output_dir=Path(tmp),
            )
            result = run_pipeline(
                article_text="跳过 HTML 导出测试。",
                config=config,
                options=PipelineOptions(dry_run=True, enable_wechat_html=False),
            )
            self.assertIsNone(result.html_path)
            self.assertFalse((Path(tmp) / "article_wechat.html").exists())


if __name__ == "__main__":
    unittest.main()

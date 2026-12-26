"""v0.6.0 新特性单元测试：Pexels 多图源兜底 + 批量目录处理。"""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from wechat_ai_assistant.cli import build_parser, main as cli_main
from wechat_ai_assistant.config import AppConfig
from wechat_ai_assistant.images import (
    MultiProviderImageClient,
    PexelsClient,
    UnsplashClient,
    create_image_client,
)
from wechat_ai_assistant.llm import ImageSuggestion
from wechat_ai_assistant.pipeline import PipelineOptions, run_batch_pipeline
from wechat_ai_assistant.wechat_html import render_wechat_article_fragment


class TestMultiProviderImages(unittest.TestCase):
    def test_pexels_client_downloads_and_sets_provider(self) -> None:
        mock_session = MagicMock()
        search_resp = MagicMock()
        search_resp.json.return_value = {
            "photos": [
                {
                    "id": 7788,
                    "url": "https://www.pexels.com/photo/7788",
                    "photographer": "Eva",
                    "photographer_url": "https://www.pexels.com/@eva",
                    "src": {"large2x": "https://images.pexels.com/photos/7788.jpeg"},
                }
            ]
        }
        img_resp = MagicMock()
        img_resp.content = b"pexels-jpeg-bytes"
        mock_session.get.side_effect = [search_resp, img_resp]

        client = PexelsClient(api_key="pexels-key", session=mock_session)
        with tempfile.TemporaryDirectory() as tmp:
            downloaded = client.download_for_suggestions(
                [ImageSuggestion("modern workspace", "现代办公桌", "封面图")],
                save_dir=Path(tmp) / "images",
                orientation="squarish",
            )
            self.assertEqual(len(downloaded), 1)
            self.assertEqual(downloaded[0].provider, "pexels")
            self.assertEqual(downloaded[0].photographer, "Eva")
            self.assertTrue(downloaded[0].local_path.exists())

            # 验证 squarish 正确映射为 Pexels 的 square
            first_call_kwargs = mock_session.get.call_args_list[0].kwargs
            self.assertEqual(first_call_kwargs["params"]["orientation"], "square")

            # 验证微信 HTML 中正确显示 Pexels 署名
            frag = render_wechat_article_fragment(
                "测试正文。",
                images=downloaded,
                output_dir=Path(tmp),
            )
            self.assertIn("Eva", frag)
            self.assertIn("/ Pexels", frag)

    def test_multi_provider_falls_back_from_unsplash_to_pexels(self) -> None:
        unsplash_session = MagicMock()
        unsplash_session.get.side_effect = RuntimeError("unsplash blocked")

        pexels_session = MagicMock()
        pexels_search = MagicMock()
        pexels_search.json.return_value = {
            "photos": [
                {
                    "id": 9001,
                    "url": "https://www.pexels.com/photo/9001",
                    "photographer": "Frank",
                    "photographer_url": "https://www.pexels.com/@frank",
                    "src": {"large": "https://images.pexels.com/9001.jpg"},
                }
            ]
        }
        pexels_img = MagicMock()
        pexels_img.content = b"fallback-bytes"
        pexels_session.get.side_effect = [pexels_search, pexels_img]

        multi = MultiProviderImageClient(
            [
                UnsplashClient(access_key="u-key", session=unsplash_session),
                PexelsClient(api_key="p-key", session=pexels_session),
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            downloaded = multi.download_for_suggestions(
                [ImageSuggestion("coffee shop", "咖啡馆", "封面图")],
                save_dir=Path(tmp) / "images",
            )
            self.assertEqual(len(downloaded), 1)
            self.assertEqual(downloaded[0].provider, "pexels")
            self.assertEqual(downloaded[0].photographer, "Frank")

    def test_create_image_client_factory(self) -> None:
        cfg_both = AppConfig(
            openai_api_key="k",
            openai_base_url=None,
            unsplash_access_key="u",
            pexels_api_key="p",
        )
        self.assertIsInstance(create_image_client(cfg_both, "auto"), MultiProviderImageClient)
        self.assertIsInstance(create_image_client(cfg_both, "unsplash"), UnsplashClient)
        self.assertIsInstance(create_image_client(cfg_both, "pexels"), PexelsClient)

        cfg_only_pexels = AppConfig(
            openai_api_key="k",
            openai_base_url=None,
            unsplash_access_key=None,
            pexels_api_key="p",
        )
        self.assertIsInstance(create_image_client(cfg_only_pexels, "auto"), PexelsClient)
        self.assertIsNone(create_image_client(cfg_only_pexels, "unsplash"))


class TestBatchDirectoryProcessing(unittest.TestCase):
    def test_run_batch_pipeline_processes_multiple_files_and_handles_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "drafts"
            out_dir = Path(tmp) / "out"
            in_dir.mkdir()
            (in_dir / "01_first.md").write_text("第一篇文章正文，用于测试批量处理。", encoding="utf-8")
            (in_dir / "02_second.txt").write_text("总而言之，这是第二篇测试文章。", encoding="utf-8")
            (in_dir / "03_empty.md").write_text("   \n  ", encoding="utf-8")
            (in_dir / "ignore.json").write_text("{}", encoding="utf-8")

            config = AppConfig(
                openai_api_key=None,
                openai_base_url=None,
                output_dir=out_dir,
            )
            batch = run_batch_pipeline(
                input_dir=in_dir,
                config=config,
                options=PipelineOptions(dry_run=True),
            )

            self.assertEqual(batch.total, 3)
            self.assertEqual(batch.succeeded, 2)
            self.assertEqual(batch.failed, 1)
            self.assertTrue((out_dir / "01_first" / "article_wechat.html").exists())
            self.assertTrue((out_dir / "02_second" / "article_polished.md").exists())
            self.assertTrue(batch.report_path.exists())

            report = json.loads(batch.report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["succeeded"], 2)
            self.assertEqual(report["failed"], 1)

    def test_cli_batch_audit_only_and_provider_flag(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--image-provider", "pexels"])
        self.assertEqual(args.image_provider, "pexels")

        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "drafts"
            in_dir.mkdir()
            (in_dir / "a.md").write_text("总而言之，值得注意的是，测试文章一。", encoding="utf-8")
            (in_dir / "b.txt").write_text("周末去楼下买了杯咖啡，很舒服。", encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli_main(["-i", str(in_dir), "--audit-only"])
            self.assertEqual(code, 0)
            out = buf.getvalue()
            self.assertIn("批量去 AI 味体检报告", out)
            self.assertIn("a.md", out)
            self.assertIn("b.txt", out)


if __name__ == "__main__":
    unittest.main()

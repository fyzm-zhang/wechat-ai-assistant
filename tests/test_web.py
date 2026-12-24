"""本地 Web 工作台 HTTP 接口与 CLI 参数单元测试。"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from wechat_ai_assistant.cli import build_parser
from wechat_ai_assistant.config import AppConfig
from wechat_ai_assistant.web import create_server


class TestWebWorkbench(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.output_dir = Path(self._tmp.name)
        config = AppConfig(
            openai_api_key=None,
            openai_base_url=None,
            openai_model="gpt-4o-mini",
            unsplash_access_key=None,
            output_dir=self.output_dir,
        )
        self.server = create_server(host="127.0.0.1", port=0, config=config)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self._tmp.cleanup()

    def _post_json(self, path: str, payload: dict) -> tuple[int, dict]:
        req = Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_index_and_meta_endpoints(self) -> None:
        with urlopen(f"{self.base_url}/", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            body = resp.read().decode("utf-8")
            self.assertIn("WeChat AI Assistant", body)
            self.assertIn("一键复制公众号排版", body)

        with urlopen(f"{self.base_url}/api/meta", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            meta = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(meta["model"], "gpt-4o-mini")
            self.assertFalse(meta["has_openai_key"])
            self.assertIn("warm", meta["styles"])
            self.assertGreaterEqual(len(meta["themes"]), 4)

    def test_audit_endpoint_scores_text_and_validates_empty(self) -> None:
        status, data = self._post_json(
            "/api/audit",
            {
                "article_text": "## 行业观察\n\n总而言之，值得注意的是，AI 正在赋能千行百业。",
                "theme": "business",
            },
        )
        self.assertEqual(status, 200)
        self.assertGreater(data["metrics"]["ai_score"], 0)
        self.assertIn("总而言之", data["metrics"]["cliche_hits"])
        self.assertIn('id="wechat-article-content"', data["html_fragment"])
        self.assertIn("#1E6FD9", data["html_fragment"])

        bad_status, bad_data = self._post_json("/api/audit", {"article_text": "   "})
        self.assertEqual(bad_status, 400)
        self.assertIn("不能为空", bad_data["error"])

    def test_process_endpoint_dry_run(self) -> None:
        status, data = self._post_json(
            "/api/process",
            {
                "article_text": "## 标题\n\n测试正文段落。",
                "style": "sharp",
                "theme": "tech",
                "dry_run": True,
            },
        )
        self.assertEqual(status, 200)
        self.assertIn("DRY-RUN", data["polished_article"])
        self.assertIn('id="wechat-article-content"', data["html_fragment"])
        self.assertIn("#4F46E5", data["html_fragment"])
        self.assertIsNotNone(data["audit"])
        self.assertTrue((self.output_dir / "article_wechat.html").exists())

    def test_outputs_path_traversal_is_blocked(self) -> None:
        with self.assertRaises(HTTPError) as ctx:
            urlopen(f"{self.base_url}/outputs/..%2F..%2Fetc%2Fpasswd", timeout=5)
        self.assertEqual(ctx.exception.code, 403)

    def test_cli_parser_supports_web_flags(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--web", "--host", "0.0.0.0", "--port", "9000", "--no-browser"])
        self.assertTrue(args.web)
        self.assertEqual(args.host, "0.0.0.0")
        self.assertEqual(args.port, 9000)
        self.assertTrue(args.no_browser)


if __name__ == "__main__":
    unittest.main()

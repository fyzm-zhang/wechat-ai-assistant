"""去 AI 味体检评分与对比模块单元测试。"""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from wechat_ai_assistant.ai_detector import audit_article, compare_articles
from wechat_ai_assistant.cli import main as cli_main
from wechat_ai_assistant.config import AppConfig
from wechat_ai_assistant.llm import ArticleMetadata, LLMService
from wechat_ai_assistant.pipeline import PipelineOptions, run_pipeline


AI_HEAVY_DRAFT = """
在当今社会，随着科技的不断发展，人工智能正在赋能各行各业，扮演着重要角色。
值得注意的是，AI 写作是一把双刃剑。首先，它能够显著提升创作效率；其次，它带来了前所未有的内容生产力；最后，不可否认的是，它也存在同质化风险。
总而言之，综上所述，我们要找准抓手，打通底层逻辑，形成内容闭环。
"""

HUMAN_POLISHED = """
昨晚和做公众号的朋友聊天，他吐槽现在刷十篇文章，八篇长得一模一样。

不是工具不好用，而是大家直接把初稿复制发了出去。读者其实很敏感，看到“总而言之”四个字，手指就已经划走了。

想写出人味儿，秘诀反而简单：多讲自己踩过的坑，少说正确但空洞的大道理。
"""


class TestAIDetector(unittest.TestCase):
    def test_heavy_ai_text_scores_high_and_detects_cliches(self) -> None:
        metrics = audit_article(AI_HEAVY_DRAFT)
        self.assertGreaterEqual(metrics.ai_score, 50)
        self.assertIn(metrics.grade, ("明显 AI 味", "重度 AI 塑料味"))
        self.assertIn("总而言之", metrics.cliche_hits)
        self.assertIn("值得注意的是", metrics.cliche_hits)
        self.assertIn("赋能", metrics.cliche_hits)
        self.assertGreater(metrics.cliche_total, 5)
        self.assertTrue(len(metrics.suggestions) >= 1)

    def test_natural_human_text_scores_low(self) -> None:
        clean_text = (
            "周末去楼下咖啡馆坐了一会儿。老板换了新豆子，喝起来带点柑橘味。\n\n"
            "写文章其实也一样，不需要每句都端着。想到什么有意思的小事，直接聊出来就行。"
        )
        metrics = audit_article(clean_text)
        self.assertLessEqual(metrics.ai_score, 20)
        self.assertEqual(metrics.grade, "自然流畅")
        self.assertEqual(metrics.cliche_total, 0)

    def test_compare_articles_calculates_delta_and_removed_cliches(self) -> None:
        comparison = compare_articles(AI_HEAVY_DRAFT, HUMAN_POLISHED)
        self.assertGreater(comparison.score_delta, 30)
        self.assertIn("值得注意的是", comparison.removed_cliches)
        self.assertIn("赋能", comparison.removed_cliches)
        self.assertIn("下降", comparison.summary_text)

    def test_pipeline_includes_audit_in_md_html_and_report(self) -> None:
        mock_llm = MagicMock(spec=LLMService)
        mock_llm.humanize_article.return_value = HUMAN_POLISHED
        mock_llm.generate_metadata.return_value = ArticleMetadata(
            titles=["为什么大家一眼就能看出 AI 写的文章？"],
            summary="别让模板套话毁掉好观点。",
        )

        with tempfile.TemporaryDirectory() as tmp:
            config = AppConfig(
                openai_api_key="sk-test",
                openai_base_url=None,
                openai_model="gpt-4o-mini",
                output_dir=Path(tmp),
            )
            result = run_pipeline(
                article_text=AI_HEAVY_DRAFT,
                config=config,
                options=PipelineOptions(enable_images=False, enable_audit=True),
                llm_service=mock_llm,
            )

            self.assertIsNotNone(result.audit)
            self.assertGreater(result.audit.score_delta, 30)

            md_text = result.markdown_path.read_text(encoding="utf-8")
            self.assertIn("去 AI 味体检报告", md_text)
            self.assertIn("已清除套话", md_text)

            html_text = result.html_path.read_text(encoding="utf-8")
            self.assertIn("去 AI 味体检评分", html_text)
            self.assertIn("已清除：", html_text)

            report = json.loads(result.report_path.read_text(encoding="utf-8"))
            self.assertIsNotNone(report["audit"])
            self.assertEqual(report["audit"]["score_delta"], result.audit.score_delta)

    def test_pipeline_can_disable_audit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = AppConfig(
                openai_api_key=None,
                openai_base_url=None,
                output_dir=Path(tmp),
            )
            result = run_pipeline(
                article_text=AI_HEAVY_DRAFT,
                config=config,
                options=PipelineOptions(dry_run=True, enable_audit=False),
            )
            self.assertIsNone(result.audit)

    def test_cli_audit_only_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "draft.md"
            sample.write_text(AI_HEAVY_DRAFT, encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli_main(["-i", str(sample), "--audit-only"])
            self.assertEqual(code, 0)
            output = buf.getvalue()
            self.assertIn("去 AI 味体检报告", output)
            self.assertIn("AI 味指数", output)
            self.assertIn("总而言之", output)


if __name__ == "__main__":
    unittest.main()

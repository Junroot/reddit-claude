#!/usr/bin/env python3
"""LLM 입력 파일 생성 테스트."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import common  # noqa: E402
import llm_input  # noqa: E402
import seen  # noqa: E402


def item(item_id, source="hn", body="", repo=None, **extra):
    return dict({
        "item_id": item_id, "source": source, "title": f"title {item_id}",
        "url": f"https://example.com/{item_id}", "author": "a",
        "published_at": "2026-11-29T00:00:00Z", "published_raw": "2026-11-29T00:00:00Z",
        "body": body, "target_key": repo or item_id, "signals": {"repo": repo},
    }, **extra)


class JudgeInputTest(unittest.TestCase):
    def test_판정_입력은_항목당_한_줄(self):
        with tempfile.TemporaryDirectory() as work:
            common.write_json(os.path.join(work, "items.json"), {"items": [
                item("hn_1", body="multi\nline\nbody", repo="foo/bar"), item("cl_2.1.1_0", "changelog"),
            ]})
            sys.argv = ["llm_input.py", "judge", "--work", work]
            llm_input.main()
            with open(os.path.join(work, "judge_input.jsonl"), encoding="utf-8") as f:
                lines = f.read().splitlines()
            self.assertTrue(os.path.exists(os.path.join(work, "judge_context.json")))
        self.assertEqual(len(lines), 2)
        first = json.loads(lines[0])
        self.assertEqual(set(first), {"item_id", "source", "title", "excerpt", "repo"})
        self.assertEqual(first["repo"], "foo/bar")
        self.assertIsNone(json.loads(lines[1])["repo"])

    def test_본문은_300자로_자른다(self):
        rows = llm_input.build_judge_input({"items": [item("hn_1", body="가" * 1000)]})
        self.assertEqual(len(rows[0]["excerpt"]), llm_input.JUDGE_BODY_CHARS + 1)  # 말줄임표 포함
        self.assertEqual(llm_input.JUDGE_BODY_CHARS, 300)

    def test_최근_7일_실은_항목이_맥락으로_간다(self):
        entries = [
            {"item_id": "sk_a/b", "target_key": "a/b", "title": "A", "published_on": "2026-11-25"},
            {"item_id": "hn_9", "target_key": "hn_9", "title": "B", "published_on": "2026-11-20"},
        ]
        got = llm_input.build_judge_context(entries, date(2026, 11, 30))
        self.assertEqual(got, {"recent_published": [{"target_key": "a/b", "title": "A"}]})

    def test_맥락의_오늘은_KST_기준이다(self):
        # UTC 11-29 20:00은 KST 11-30 05:00이다.
        self.assertEqual(common.kst_today(datetime(2026, 11, 29, 20, 0, tzinfo=timezone.utc)), date(2026, 11, 30))


if __name__ == "__main__":
    unittest.main()

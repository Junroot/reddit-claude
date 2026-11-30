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


def arranged_doc():
    return {"generated_at": "2026-11-30T00:00:00Z", "sections": {
        "official": [{"item_id": "cl_2.1.1_0", "merged": ["hn_1"], "warned_by": []}],
        "skills": [{"item_id": "sk_a/b", "merged": [], "warned_by": ["hn_2"]},
                   {"item_id": "sk_c/d", "merged": [], "warned_by": []}],
        "discussion": [{"item_id": "hn_2", "merged": [], "warned_by": []}],
    }}


def items_doc():
    return {"items": [
        item("cl_2.1.1_0", "changelog"), item("hn_1"), item("hn_2", body="본문" * 2000),
        item("sk_a/b", "skill_list", repo="a/b"), item("sk_c/d", "skill_list", repo="c/d"),
    ]}


class SummaryInputTest(unittest.TestCase):
    def build(self):
        materials = {"by_item": {"sk_a/b": {"docs": [], "readme": "", "skill_md": "# Skill", "comments": []}}}
        return llm_input.build_summary_input(arranged_doc(), items_doc(), materials)

    def test_요약_입력에_URL과_시각이_없다(self):
        built = self.build()
        text = json.dumps(built, ensure_ascii=False)
        self.assertNotIn("https://example.com", text)
        self.assertNotIn("2026-11-29", text)
        for section in built["sections"]:
            for e in section["entries"]:
                self.assertNotIn("url", e)
                self.assertNotIn("published_at", e)

    def test_섹션_순서와_항목_순서를_지킨다(self):
        built = self.build()
        self.assertEqual([s["key"] for s in built["sections"]], ["official", "skills", "discussion"])
        self.assertEqual([e["item_id"] for e in built["sections"][1]["entries"]], ["sk_a/b", "sk_c/d"])

    def test_병합과_경고가_제목과_함께_간다(self):
        built = self.build()
        official = built["sections"][0]["entries"][0]
        self.assertEqual(official["merged"], [{"item_id": "hn_1", "source": "hn", "title": "title hn_1"}])
        skill = built["sections"][1]["entries"][0]
        self.assertEqual(skill["warned_by"], [{"item_id": "hn_2", "title": "title hn_2"}])
        self.assertEqual(skill["materials"]["skill_md"], "# Skill")

    def test_재료가_없으면_빈_재료(self):
        entry = self.build()["sections"][1]["entries"][1]
        self.assertEqual(entry["materials"], {"docs": [], "readme": "", "skill_md": "", "comments": []})

    def test_본문은_2000자로_자른다(self):
        body = self.build()["sections"][2]["entries"][0]["body"]
        self.assertEqual(len(body), llm_input.SUMMARY_BODY_CHARS + 1)  # 말줄임표 포함


if __name__ == "__main__":
    unittest.main()

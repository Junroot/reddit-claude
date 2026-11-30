#!/usr/bin/env python3
"""원문 보강(enrich) 테스트. 네트워크는 쓰지 않는다."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import common  # noqa: E402
import enrich  # noqa: E402


def entry(item_id):
    return {"item_id": item_id, "merged": [], "warned_by": []}


def arranged(official=(), skills=(), discussion=()):
    return {"sections": {"official": [entry(i) for i in official], "skills": [entry(i) for i in skills],
                         "discussion": [entry(i) for i in discussion]}}


def cl(item_id, docs, keywords=("hook",)):
    return {"item_id": item_id, "source": "changelog", "signals": {"docs": list(docs), "keywords": list(keywords)}}


class SkillMdUrlTest(unittest.TestCase):
    def test_tree_주소를_SKILL_md_raw로(self):
        self.assertEqual(enrich.skill_md_url("https://github.com/Foo/Bar/tree/main/skills/review"),
                         "https://raw.githubusercontent.com/Foo/Bar/main/skills/review/SKILL.md")

    def test_blob_주소는_그대로_raw로(self):
        self.assertEqual(enrich.skill_md_url("https://github.com/Foo/Bar/blob/v1/skills/review/SKILL.md"),
                         "https://raw.githubusercontent.com/Foo/Bar/v1/skills/review/SKILL.md")

    def test_루트_주소는_None(self):
        self.assertIsNone(enrich.skill_md_url("https://github.com/Foo/Bar"))
        self.assertIsNone(enrich.skill_md_url("https://officialskills.sh/a/b"))


class ClipDocTest(unittest.TestCase):
    DOC = "# Title\n\nintro\n\n## Hooks\n\nhook body\n\n## Other\n\nother body\n"

    def test_키워드_절만_남긴다(self):
        got = enrich.clip_doc(self.DOC, ["hook"])
        self.assertIn("hook body", got)
        self.assertNotIn("other body", got)

    def test_키워드가_없으면_앞부분(self):
        got = enrich.clip_doc("x" * 9000, ["nothing"])
        self.assertEqual(got, "x" * enrich.DOC_CHARS)


class PlanTest(unittest.TestCase):
    def test_요청_상한(self):
        items = {f"cl_{n}": cl(f"cl_{n}", ["skills", "hooks", "plugins/overview"]) for n in range(20)}
        plan = enrich.plan_requests(arranged(official=list(items)), items)
        self.assertEqual(len(plan), enrich.MAX_REQUESTS)

    def test_소스별_요청(self):
        items = {
            "cl_1": cl("cl_1", ["skills"]),
            "mp_x": {"item_id": "mp_x", "source": "marketplace", "signals": {"readme_url": "https://raw/x/README.md"}},
            "sk_a/b": {"item_id": "sk_a/b", "source": "skill_list",
                       "signals": {"repo": "a/b", "skill_url": "https://github.com/a/b"}},
            "hn_7": {"item_id": "hn_7", "source": "hn", "signals": {"repo": "c/d"}},
        }
        plan = enrich.plan_requests(arranged(official=["mp_x", "cl_1"], skills=["sk_a/b"], discussion=["hn_7"]), items)
        self.assertEqual(plan, [
            ("mp_x", "readme", "https://raw/x/README.md"),
            ("cl_1", "doc:skills", "https://code.claude.com/docs/en/skills.md"),
            ("sk_a/b", "readme", "repo:a/b"),
            ("hn_7", "comments", "https://hn.algolia.com/api/v1/items/7"),
            ("hn_7", "readme", "repo:c/d"),
        ])


class HnCommentsTest(unittest.TestCase):
    def test_HN_댓글을_평문으로(self):
        doc = {"children": [{"text": "<p>Works <i>great</i> &amp; fast</p>"}, {"text": None}, {"text": "second"}]}
        self.assertEqual(enrich.parse_hn_comments(doc), ["Works great & fast", "second"])


class MainTest(unittest.TestCase):
    def test_실패해도_계속한다(self):
        items = {"cl_1": cl("cl_1", ["hooks"]), "cl_2": cl("cl_2", ["hooks"])}
        with tempfile.TemporaryDirectory() as work:
            common.write_json(os.path.join(work, "items.json"), {"items": list(items.values())})
            common.write_json(os.path.join(work, "arranged.json"), arranged(official=["cl_1", "cl_2"]))
            with patch.object(common, "http_get", side_effect=[OSError("down"), b"## Hooks\n\nhook doc\n"]):
                sys.argv = ["enrich.py", "--work", work]
                self.assertEqual(enrich.main(), 0)
            materials = common.read_json(os.path.join(work, "materials.json"))
            status = common.load_status(work)
        self.assertEqual(materials["by_item"]["cl_2"]["docs"][0]["page"], "hooks")
        self.assertIn("hook doc", materials["by_item"]["cl_2"]["docs"][0]["text"])
        self.assertEqual(status["enrich"], {"requested": 2, "ok": 1, "failed": 1})


    def test_SKILL_md가_없으면_저장소_README로(self):
        item = {"item_id": "sk_a/b", "source": "skill_list",
                "signals": {"repo": "a/b", "skill_url": "https://github.com/a/b/tree/main/skills/x"}}
        with tempfile.TemporaryDirectory() as work:
            common.write_json(os.path.join(work, "items.json"), {"items": [item]})
            common.write_json(os.path.join(work, "arranged.json"), arranged(skills=["sk_a/b"]))
            with patch.object(common, "http_get", side_effect=OSError("404")), \
                    patch.object(common, "github_readme", return_value="# readme") as readme:
                sys.argv = ["enrich.py", "--work", work]
                enrich.main()
            materials = common.read_json(os.path.join(work, "materials.json"))
        readme.assert_called_once_with("a/b")
        self.assertEqual(materials["by_item"]["sk_a/b"]["readme"], "# readme")


if __name__ == "__main__":
    unittest.main()

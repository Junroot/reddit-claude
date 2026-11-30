#!/usr/bin/env python3
"""소스 모듈 네 개의 수집 규칙 테스트. 네트워크는 쓰지 않는다."""

from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import common  # noqa: E402
from sources import changelog  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 11, 30, 0, 0, tzinfo=UTC)

CHANGELOG = """# Changelog

## 2.1.332

- Added skills from MCP servers (beta). They show as `server:skill` in the `/` menu
- Added a `PreSkillShellCommand` hook event that can refuse a skill's inline shell commands
- Fixed a skill failing to load when its name had a dot
- Fixed `opus` failing on Google Cloud's Agent Platform behind a gateway

## 2.1.331

- Improved `/agents` list to show each subagent's model
- Changed the status line refresh interval
"""


def release(version, published_at):
    return {
        "tag_name": f"v{version}",
        "published_at": published_at,
        "html_url": f"https://github.com/anthropics/claude-code/releases/tag/v{version}",
        "draft": False,
    }


def new_entry():
    return {"collected": False, "items": 0, "filtered": 0, "already_seen": 0}


class ChangelogTest(unittest.TestCase):
    def _collect(self, releases):
        out, entry = [], new_entry()
        with patch.object(common, "http_get", return_value=CHANGELOG.encode()), \
                patch.object(common, "github_api_json", return_value=releases):
            changelog.collect(entry, NOW, out)
        return out, entry

    def test_절별로_항목을_나눈다(self):
        parsed = changelog.parse_changelog(CHANGELOG)
        self.assertEqual(len(parsed["2.1.332"]), 4)
        self.assertEqual(len(parsed["2.1.331"]), 2)
        self.assertTrue(parsed["2.1.332"][0].startswith("Added skills"))

    def test_Fixed는_통과하지_않는다(self):
        self.assertEqual(changelog.matched_keywords("Fixed a skill failing to load when its name had a dot"), [])

    def test_Agent_Platform은_주제로_걸리지_않는다(self):
        self.assertEqual(changelog.matched_keywords("Changed routing on Google Cloud's Agent Platform"), [])

    def test_훅과_스킬이_함께_걸린다(self):
        line = changelog.parse_changelog(CHANGELOG)["2.1.332"][1]
        keywords = changelog.matched_keywords(line)
        self.assertEqual(keywords, ["hook", "skill"])
        self.assertEqual(changelog.doc_pages(keywords), ["skills", "hooks"])

    def test_서브에이전트_키워드는_sub_agents_문서(self):
        keywords = changelog.matched_keywords("Improved `/agents` list to show each subagent's model")
        self.assertEqual(changelog.doc_pages(keywords), ["sub-agents"])

    def test_창_밖_릴리스는_제외(self):
        start = datetime(2026, 11, 27, tzinfo=UTC)
        got = changelog.releases_in_window(
            [release("2.1.330", "2026-11-25T10:00:00Z"), release("2.1.331", "2026-11-28T10:00:00Z")], start
        )
        self.assertEqual([r["version"] for r in got], ["2.1.331"])

    def test_절이_없는_릴리스는_건너뛴다(self):
        out, entry = self._collect([release("2.1.333", "2026-11-29T10:00:00Z")])
        self.assertEqual(out, [])
        self.assertEqual(entry["filtered"], 0)

    def test_항목_형식(self):
        out, entry = self._collect([
            release("2.1.332", "2026-11-29T10:00:00Z"),
            release("2.1.331", "2026-11-28T10:00:00Z"),
        ])
        first = out[0]
        self.assertEqual(first["item_id"], "cl_2.1.332_0")
        self.assertEqual(first["source"], "changelog")
        self.assertEqual(first["url"], "https://github.com/anthropics/claude-code/releases/tag/v2.1.332")
        self.assertEqual(first["signals"]["docs"], ["skills"])
        self.assertEqual(first["target_key"], first["item_id"])
        self.assertEqual(first["published_at"], "2026-11-29T10:00:00Z")
        self.assertEqual([i["item_id"] for i in out], ["cl_2.1.332_0", "cl_2.1.332_1", "cl_2.1.331_0"])
        self.assertEqual(entry["filtered"], 3)


if __name__ == "__main__":
    unittest.main()

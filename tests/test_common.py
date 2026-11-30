#!/usr/bin/env python3
"""공통 도구 테스트: GitHub 저장소 URL 해석, 시간 창, GitHub API 인증 헤더."""

from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import common  # noqa: E402

UTC = timezone.utc


class ParseGithubRepoTest(unittest.TestCase):
    def test_저장소_루트_URL(self):
        self.assertEqual(common.parse_github_repo("https://github.com/Owner/Repo"), "owner/repo")

    def test_tree_blob_git_꼬리(self):
        for url in (
            "https://github.com/Owner/Repo/tree/main/skills/x",
            "https://github.com/Owner/Repo/blob/main/SKILL.md",
            "https://github.com/Owner/Repo.git",
        ):
            with self.subTest(url=url):
                self.assertEqual(common.parse_github_repo(url), "owner/repo")

    def test_GitHub이_아니면_None(self):
        for url in ("https://gitlab.com/a/b", "https://github.com/onlyowner", ""):
            with self.subTest(url=url):
                self.assertIsNone(common.parse_github_repo(url))


class GithubTargetTest(unittest.TestCase):
    def test_저장소_루트는_저장소가_대상(self):
        self.assertEqual(common.github_target("https://github.com/Foo/Bar"), ("foo/bar", "foo/bar"))

    def test_tree와_blob은_경로까지_대상(self):
        self.assertEqual(common.github_target("https://github.com/Foo/Bar/tree/main/skills/Review"),
                         ("foo/bar", "foo/bar/skills/review"))
        self.assertEqual(common.github_target("https://github.com/Foo/Bar/blob/main/skills/review/SKILL.md"),
                         ("foo/bar", "foo/bar/skills/review"))

    def test_이슈_PR_릴리스는_저장소_대상이_아니다(self):
        for url in ("https://github.com/anthropics/claude-code/issues/107757",
                    "https://github.com/anthropics/claude-code/pull/5",
                    "https://github.com/anthropics/claude-code/releases/tag/v1",
                    "https://github.com/anthropics/claude-code/discussions/9",
                    "https://github.com/anthropics/claude-code/commit/abc"):
            with self.subTest(url=url):
                self.assertEqual(common.github_target(url), (None, None))

    def test_GitHub이_아니면_None(self):
        self.assertEqual(common.github_target("https://example.com/a/b"), (None, None))


class WindowTest(unittest.TestCase):
    def test_창_시작은_72시간_전(self):
        self.assertEqual(
            common.window_start(datetime(2026, 11, 30, 0, 0, tzinfo=UTC)),
            datetime(2026, 11, 27, 0, 0, tzinfo=UTC),
        )


class GithubApiTest(unittest.TestCase):
    def test_토큰이_있으면_인증_헤더(self):
        with patch.dict(os.environ, {"GITHUB_TOKEN": "abc"}), \
                patch.object(common, "http_get", return_value=b"{}") as get:
            common.github_api("repos/a/b")
        url, headers = get.call_args[0][0], get.call_args[0][1]
        self.assertEqual(url, "https://api.github.com/repos/a/b")
        self.assertEqual(headers["Authorization"], "Bearer abc")


if __name__ == "__main__":
    unittest.main()

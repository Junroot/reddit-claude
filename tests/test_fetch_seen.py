#!/usr/bin/env python3
"""gh-pages에서 이전 seen.json을 받는 스크립트 테스트. 로컬 git 저장소만 쓴다.

"브랜치나 파일이 없음"(첫 실행)과 "가져오기 실패"(네트워크·인증 오류)를 가려야 한다.
실패를 첫 실행으로 보면 30일치 중복 방지 기록이 오늘 실은 항목만으로 덮어써진다.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "fetch_seen.sh")
EMPTY = {"version": 1, "entries": []}


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                   env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                            GIT_COMMITTER_EMAIL="t@t"))


class FetchSeenTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.origin = os.path.join(self.root, "origin.git")
        git(self.root, "init", "-q", "--bare", self.origin)
        self.clone = os.path.join(self.root, "clone")
        git(self.root, "init", "-q", self.clone)
        git(self.clone, "remote", "add", "origin", self.origin)
        self.work = os.path.join(self.root, "work")

    def push_gh_pages(self, files: dict):
        pages = os.path.join(self.root, "pages")
        git(self.root, "init", "-q", "-b", "gh-pages", pages)
        for name, text in files.items():
            with open(os.path.join(pages, name), "w", encoding="utf-8") as f:
                f.write(text)
        git(pages, "add", "-A")
        git(pages, "commit", "-q", "-m", "pages")
        git(pages, "push", "-q", self.origin, "gh-pages")

    def run_script(self):
        return subprocess.run(["bash", SCRIPT, self.work], cwd=self.clone, capture_output=True, text=True)

    def read(self):
        with open(os.path.join(self.work, "seen_prev.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_gh_pages가_없으면_빈_목록(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read(), EMPTY)

    def test_seen_json이_없으면_빈_목록(self):
        self.push_gh_pages({"index.html": "<p>x</p>"})
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read(), EMPTY)

    def test_seen_json이_있으면_그대로_받는다(self):
        doc = {"version": 1, "entries": [{"item_id": "a", "target_key": "a", "title": "t", "published_on": "2026-11-29"}]}
        self.push_gh_pages({"seen.json": json.dumps(doc)})
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read(), doc)

    def test_원격에_닿지_못하면_실패한다(self):
        git(self.clone, "remote", "set-url", "origin", os.path.join(self.root, "nowhere.git"))
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.work, "seen_prev.json")))


if __name__ == "__main__":
    unittest.main()

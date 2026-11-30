#!/usr/bin/env python3
"""Discord 알림 문구 테스트."""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import common  # noqa: E402
import notify  # noqa: E402


def status(failed=()):
    built = common.blank_status("2026-11-30T00:00:00Z")
    for key, _ in common.SOURCE_LABELS:
        built["sources"][key]["collected"] = key not in failed
        built["sources"][key]["items"] = 0 if key in failed else 2
    return built


def message(st, sections, published=True):
    return notify.build_message(st, {"publish": published, "reason": ""}, "success",
                                brief_url="https://x/", run_url="", detail="", sections=sections)


class NotifyTest(unittest.TestCase):
    def test_항목_수_요약(self):
        text = message(status(), {"official": 2, "skills": 1, "discussion": 3})
        self.assertIn("📰 **오늘의 Claude Code 스킬·에이전트 브리프**", text)
        self.assertIn("실은 항목 6건 (공식 2 · 새 스킬 1 · 논의 3)", text)

    def test_0건이면_통과_항목_없음(self):
        text = message(status(), {"official": 0, "skills": 0, "discussion": 0})
        self.assertIn("통과한 항목 없음", text)
        self.assertNotIn("실은 항목", text)

    def test_실패한_소스를_적는다(self):
        text = message(status(failed=("marketplace",)), {"official": 1, "skills": 0, "discussion": 0})
        self.assertIn("· 공식 마켓플레이스 — **수집 실패**", text)
        self.assertIn("· 변경 기록 — 2건", text)

    def test_판정_보정_건수(self):
        st = status()
        st["judge"].update({"missing": 2, "unknown_refs": 1, "invalid_merges": 0})
        text = message(st, {"official": 1, "skills": 0, "discussion": 0})
        self.assertIn("**판정 보정** — 판정 없음 2건, 없는 항목 참조 1건", text)

    def test_섹션_수는_arranged에서_센다(self):
        doc = {"sections": {"official": [{}, {}], "skills": [], "discussion": [{}]}}
        self.assertEqual(notify.section_counts(doc), {"official": 2, "skills": 0, "discussion": 1})


if __name__ == "__main__":
    unittest.main()

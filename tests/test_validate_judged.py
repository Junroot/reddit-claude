#!/usr/bin/env python3
"""judged.json(LLM 1차 판정) 형식 검증 테스트."""

from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import validate_judged  # noqa: E402


def decision(**over):
    base = {"item_id": "hn_1", "decision": "accept", "section": "discussion", "merge_into": None, "warns_about": []}
    base.update(over)
    return base


def raw(*decisions):
    return json.dumps({"decisions": list(decisions)})


class ValidateJudgedTest(unittest.TestCase):
    def bad(self, text):
        with self.assertRaises(ValueError):
            validate_judged.validate(text)

    def test_JSON이_아니면_실패(self):
        self.bad("{not json")

    def test_최상위가_객체가_아니면_실패(self):
        self.bad("[]")

    def test_decisions가_배열이_아니면_실패(self):
        self.bad('{"decisions": {}}')

    def test_원소가_객체가_아니면_실패(self):
        self.bad('{"decisions": ["hn_1"]}')

    def test_item_id가_문자열이_아니면_실패(self):
        self.bad(raw(decision(item_id=1)))

    def test_decision_값이_틀리면_실패(self):
        self.bad(raw(decision(decision="maybe")))

    def test_section_값이_틀리면_실패(self):
        self.bad(raw(decision(section="official")))

    def test_merge_into가_문자열이나_null이_아니면_실패(self):
        self.bad(raw(decision(merge_into=["cl_1"])))

    def test_warns_about이_문자열_배열이_아니면_실패(self):
        self.bad(raw(decision(warns_about="sk_a/b")))
        self.bad(raw(decision(warns_about=[1])))

    def test_item_id가_중복이면_실패(self):
        self.bad(raw(decision(), decision(decision="reject")))

    def test_warns_about이_없으면_빈_배열(self):
        d = decision()
        del d["warns_about"]
        got = validate_judged.validate(raw(d))
        self.assertEqual(got["decisions"][0]["warns_about"], [])

    def test_warns_about이_null이면_빈_배열(self):
        got = validate_judged.validate(raw(decision(warns_about=None)))
        self.assertEqual(got["decisions"][0]["warns_about"], [])

    def test_정상_입력은_통과(self):
        got = validate_judged.validate(raw(
            decision(),
            decision(item_id="sk_a/b", section="skills"),
            decision(item_id="hn_2", decision="already_published", section=None),
            decision(item_id="hn_3", merge_into="cl_2.1.1_0", warns_about=["sk_a/b"]),
        ))
        self.assertEqual(len(got["decisions"]), 4)


if __name__ == "__main__":
    unittest.main()

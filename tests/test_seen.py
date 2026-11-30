#!/usr/bin/env python3
"""이미 실은 항목 목록(seen.json) 테스트.

첫 실행이거나 파일이 깨졌어도 빈 목록으로 보고 발행을 이어가야 한다. 목록이
없다고 발행을 멈추면 고정 주소에 어제 페이지가 남는다.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import seen  # noqa: E402


def entry(item_id, target_key=None, on="2026-11-30", title="t"):
    return {"item_id": item_id, "target_key": target_key or item_id, "title": title, "published_on": on}


class LoadTest(unittest.TestCase):
    def _write(self, text):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "seen.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def test_파일이_없으면_빈_목록(self):
        self.assertEqual(seen.load_seen(os.path.join(tempfile.mkdtemp(), "none.json")), [])

    def test_JSON이_깨졌으면_빈_목록(self):
        self.assertEqual(seen.load_seen(self._write("{not json")), [])

    def test_entries가_배열이_아니면_빈_목록(self):
        self.assertEqual(seen.load_seen(self._write('{"version": 1, "entries": {}}')), [])

    def test_필드가_빠진_원소는_버린다(self):
        p = self._write('{"version":1,"entries":[{"item_id":"a"},'
                        '{"item_id":"b","target_key":"b","title":"t","published_on":"2026-11-30"}]}')
        self.assertEqual([e["item_id"] for e in seen.load_seen(p)], ["b"])

    def test_저장하고_다시_읽는다(self):
        p = os.path.join(tempfile.mkdtemp(), "seen.json")
        seen.save_seen(p, [entry("a")])
        self.assertEqual(seen.load_seen(p), [entry("a")])


class QueryTest(unittest.TestCase):
    def test_ID와_대상_키를_모두_대조한다(self):
        self.assertEqual(seen.seen_keys([entry("sk_a/b", "a/b")]), {"sk_a/b", "a/b"})

    def test_최근_7일만_넘긴다(self):
        got = seen.recent_published(
            [entry("a", on="2026-11-23", title="A"), entry("b", on="2026-11-22", title="B")],
            date(2026, 11, 30),
        )
        self.assertEqual(got, [{"target_key": "a", "title": "A"}])


class UpdateTest(unittest.TestCase):
    def test_30일_지난_항목을_지운다(self):
        got = seen.updated(
            [entry("old", on="2026-10-30"), entry("keep", on="2026-10-31")], [], date(2026, 11, 30)
        )
        self.assertEqual([e["item_id"] for e in got], ["keep"])

    def test_같은_ID는_새_날짜로_바뀐다(self):
        got = seen.updated(
            [entry("a", on="2026-11-28")],
            [{"item_id": "a", "target_key": "a", "title": "t"}],
            date(2026, 11, 30),
        )
        self.assertEqual(got, [entry("a", on="2026-11-30")])

    def test_날짜와_ID_순으로_정렬한다(self):
        got = seen.updated(
            [entry("z", on="2026-11-29")],
            [{"item_id": "b", "target_key": "b", "title": "t"}, {"item_id": "a", "target_key": "a", "title": "t"}],
            date(2026, 11, 30),
        )
        self.assertEqual([e["item_id"] for e in got], ["z", "a", "b"])


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""수집 진입점의 실행 기록과 이미 실은 항목 제외 테스트.

거르는 규칙은 조용히 틀리기 쉽다. 요청은 성공하고 로그도 깨끗한데 항목만
사라지므로, 잘못 걸러도 "그날 논의가 적었다"와 구분되지 않는다. 그래서 제외
건수를 status.json에 남기는 것까지 함께 확인한다.

    python3 -m unittest discover -s tests
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import collect  # noqa: E402
import common  # noqa: E402
import seen  # noqa: E402

SOURCE_KEYS = [key for key, _ in common.SOURCE_LABELS]


def item(item_id, source, target_key=None):
    return {"item_id": item_id, "source": source, "target_key": target_key or item_id}


def adds(*items):
    def run(entry, now_dt, out):
        out.extend(items)
    return run


def quiet(entry, now_dt, out):
    return


def failed(entry, now_dt, out):
    raise OSError("HTTP 503")


class SourceRecordTest(unittest.TestCase):
    def run_main(self, fns: dict, seen_entries=None) -> tuple:
        original = collect.SOURCES
        collect.SOURCES = tuple((key, fns.get(key, quiet)) for key in SOURCE_KEYS)
        try:
            with tempfile.TemporaryDirectory() as work:
                argv = ["collect.py", "--work", work]
                if seen_entries is not None:
                    path = os.path.join(work, "seen_prev.json")
                    seen.save_seen(path, seen_entries)
                    argv += ["--seen", path]
                sys.argv = argv
                collect.main()
                return (common.read_json(common.status_path(work)),
                        common.read_json(os.path.join(work, "items.json")))
        finally:
            collect.SOURCES = original

    def test_소스_네_개가_기록된다(self):
        status, _ = self.run_main({})
        self.assertEqual(set(status["sources"]), {"changelog", "marketplace", "skill_list", "hn"})
        self.assertEqual(set(status["sources"]["hn"]), {"collected", "items", "filtered", "already_seen"})

    def test_한_소스가_실패해도_나머지는_수집된다(self):
        status, items = self.run_main({
            "marketplace": failed,
            "changelog": adds(item("cl_1_0", "changelog")),
            "hn": adds(item("hn_1", "hn")),
        })
        self.assertFalse(status["sources"]["marketplace"]["collected"])
        for key in ("changelog", "skill_list", "hn"):
            self.assertTrue(status["sources"][key]["collected"], key)
        self.assertEqual([i["item_id"] for i in items["items"]], ["cl_1_0", "hn_1"])

    def test_성공했으나_0건인_날과_실패한_날이_구별된다(self):
        status, _ = self.run_main({"changelog": failed})
        self.assertTrue(status["sources"]["hn"]["collected"])
        self.assertFalse(status["sources"]["changelog"]["collected"])
        self.assertEqual(status["sources"]["hn"]["items"], 0)

    def test_이미_실은_항목은_빠지고_건수가_남는다(self):
        status, items = self.run_main(
            {"skill_list": adds(item("sk_a/b", "skill_list", "x/y"), item("sk_c/d", "skill_list", "c/d"))},
            [{"item_id": "sk_a/b", "target_key": "other", "title": "t", "published_on": "2026-11-29"}],
        )
        self.assertEqual([i["item_id"] for i in items["items"]], ["sk_c/d"])
        self.assertEqual(status["sources"]["skill_list"]["already_seen"], 1)
        self.assertEqual(status["sources"]["skill_list"]["items"], 1)
        self.assertEqual(status["judge"]["items"], 1)

    def test_대상_키로도_빠진다(self):
        status, items = self.run_main(
            {"hn": adds(item("hn_9", "hn", "foo/bar"), item("hn_10", "hn"))},
            [{"item_id": "sk_foo/bar", "target_key": "foo/bar", "title": "t", "published_on": "2026-11-29"}],
        )
        self.assertEqual([i["item_id"] for i in items["items"]], ["hn_10"])
        self.assertEqual(status["sources"]["hn"]["already_seen"], 1)

    def test_seen_파일이_없어도_수집한다(self):
        # --seen 기본값(<work>/seen_prev.json)이 없는 첫 실행
        status, items = self.run_main({"hn": adds(item("hn_1", "hn"))})
        self.assertEqual(len(items["items"]), 1)
        self.assertEqual(status["sources"]["hn"]["already_seen"], 0)


if __name__ == "__main__":
    unittest.main()

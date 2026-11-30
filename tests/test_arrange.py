#!/usr/bin/env python3
"""섹션 정리(arrange) 테스트: 판정 해석, 병합, 경고, 정렬, 상한.

같은 입력이면 언제나 같은 페이지가 나와야 한다. LLM 판정의 결함(빠진 판정,
없는 ID, 이상한 병합)은 실행을 멈추지 않고 결정론적으로 복구하며 건수를 남긴다.
"""

from __future__ import annotations

import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import arrange  # noqa: E402
import common  # noqa: E402


def cl(version, index, published_at):
    return {"item_id": f"cl_{version}_{index}", "source": "changelog", "published_at": published_at,
            "signals": {"version": version, "index": index}}


def mp(name):
    return {"item_id": f"mp_{name}", "source": "marketplace", "published_at": None, "signals": {"name": name}}


def sk(key, stars):
    return {"item_id": f"sk_{key}", "source": "skill_list", "published_at": None, "signals": {"stars": stars}}


def hn(n, points=30, stars=None):
    return {"item_id": f"hn_{n}", "source": "hn", "published_at": "2026-11-29T00:00:00Z",
            "signals": {"points": points, "stars": stars}}


def d(item_id, decision="accept", section="discussion", merge_into=None, warns_about=()):
    return {"item_id": item_id, "decision": decision, "section": section,
            "merge_into": merge_into, "warns_about": list(warns_about)}


def run(items, decisions):
    return arrange.run({"generated_at": "2026-11-30T00:00:00Z", "items": items}, {"decisions": decisions})


def ids(arranged, section):
    return [e["item_id"] for e in arranged["sections"][section]]


class JudgementTest(unittest.TestCase):
    def test_공식_항목은_판정_없이_실린다(self):
        got, counts = run([cl("2.1.1", 0, "2026-11-29T00:00:00Z"), mp("x")], [])
        self.assertEqual(ids(got, "official"), ["mp_x", "cl_2.1.1_0"])
        self.assertEqual(counts["missing"], 0)
        self.assertEqual(counts["accepted"], 2)

    def test_판정이_없는_커뮤니티_항목은_싣지_않는다(self):
        got, counts = run([sk("a/b", 500), hn(1)], [d("hn_1")])
        self.assertEqual(ids(got, "skills"), [])
        self.assertEqual(ids(got, "discussion"), ["hn_1"])
        self.assertEqual(counts["missing"], 1)

    def test_거절과_이미_실음은_싣지_않고_센다(self):
        got, counts = run([hn(1), hn(2), hn(3)],
                          [d("hn_1", "reject", None), d("hn_2", "already_published", None), d("hn_3")])
        self.assertEqual(ids(got, "discussion"), ["hn_3"])
        self.assertEqual((counts["rejected"], counts["already_published"]), (1, 1))

    def test_없는_ID의_판정은_무시하고_센다(self):
        _, counts = run([hn(1)], [d("hn_1"), d("hn_404")])
        self.assertEqual(counts["unknown_refs"], 1)

    def test_스타가_없는_스킬은_논의로_간다(self):
        got, _ = run([hn(1, stars=None), hn(2, stars=300)], [d("hn_1", section="skills"), d("hn_2", section="skills")])
        self.assertEqual(ids(got, "skills"), ["hn_2"])
        self.assertEqual(ids(got, "discussion"), ["hn_1"])

    def test_section이_null이면_논의로_본다(self):
        got, _ = run([hn(1)], [d("hn_1", section=None)])
        self.assertEqual(ids(got, "discussion"), ["hn_1"])


class MergeTest(unittest.TestCase):
    def test_HN_글이_변경_기록에_합쳐진다(self):
        got, _ = run([cl("2.1.332", 0, "2026-11-29T00:00:00Z"), hn(1)], [d("hn_1", merge_into="cl_2.1.332_0")])
        self.assertEqual(got["sections"]["official"], [{"item_id": "cl_2.1.332_0", "merged": ["hn_1"], "warned_by": []}])
        self.assertEqual(ids(got, "discussion"), [])

    def test_하위_섹션_뿌리에_상위_구성원이_붙으면_상위가_대표(self):
        got, _ = run([sk("a/b", 500), hn(1)],
                     [d("sk_a/b", section="skills", merge_into="hn_1"), d("hn_1")])
        self.assertEqual(got["sections"]["skills"], [{"item_id": "sk_a/b", "merged": ["hn_1"], "warned_by": []}])
        self.assertEqual(ids(got, "discussion"), [])

    def test_사슬을_따라_뿌리에_모인다(self):
        got, _ = run([cl("2.1.1", 0, "2026-11-29T00:00:00Z"), hn(1), hn(2)],
                     [d("hn_2", merge_into="hn_1"), d("hn_1", merge_into="cl_2.1.1_0")])
        self.assertEqual(got["sections"]["official"][0]["merged"], ["hn_1", "hn_2"])

    def test_잘못된_병합은_단독으로_남는다(self):
        cases = {
            "자기 자신": ([hn(1)], [d("hn_1", merge_into="hn_1")], ["hn_1"], 1),
            "없는 ID": ([hn(1)], [d("hn_1", merge_into="hn_404")], ["hn_1"], 1),
            "거절된 대상": ([hn(1), hn(2)], [d("hn_1", merge_into="hn_2"), d("hn_2", "reject", None)], ["hn_1"], 1),
            "순환": ([hn(1), hn(2)], [d("hn_1", merge_into="hn_2"), d("hn_2", merge_into="hn_1")], ["hn_1", "hn_2"], 2),
        }
        for name, (items, decisions, expected, invalid) in cases.items():
            with self.subTest(name):
                got, counts = run(items, decisions)
                self.assertEqual(sorted(ids(got, "discussion")), expected)
                self.assertTrue(all(e["merged"] == [] for e in got["sections"]["discussion"]))
                self.assertEqual(counts["invalid_merges"], invalid)

    def test_순환으로_들어가는_사슬은_순환_끝에_붙는다(self):
        # hn_3 → hn_1 ↔ hn_2. 순환 두 지시만 버려지고 hn_3은 hn_1에 붙는다.
        got, counts = run([hn(1), hn(2), hn(3)],
                          [d("hn_1", merge_into="hn_2"), d("hn_2", merge_into="hn_1"), d("hn_3", merge_into="hn_1")])
        self.assertEqual(counts["invalid_merges"], 2)
        by_id = {e["item_id"]: e for e in got["sections"]["discussion"]}
        self.assertEqual(by_id["hn_1"]["merged"], ["hn_3"])


class WarningTest(unittest.TestCase):
    def test_경고가_대표에_붙는다(self):
        got, _ = run([sk("a/b", 500), hn(1), hn(2, points=300)],
                     [d("sk_a/b", section="skills"), d("hn_1", merge_into="sk_a/b"),
                      d("hn_2", warns_about=["hn_1", "sk_a/b"])])
        self.assertEqual(got["sections"]["skills"][0]["warned_by"], ["hn_2"])
        self.assertEqual(ids(got, "discussion"), ["hn_2"])

    def test_싣지_않는_대상의_경고는_버린다(self):
        got, _ = run([sk("a/b", 500), hn(2)], [d("sk_a/b", "reject", None), d("hn_2", warns_about=["sk_a/b"])])
        self.assertEqual(got["sections"]["discussion"][0]["warned_by"], [])


class OrderTest(unittest.TestCase):
    def test_마켓플레이스가_변경_기록보다_앞선다(self):
        got, _ = run([cl("2.1.1", 1, "2026-11-28T00:00:00Z"), cl("2.1.2", 3, "2026-11-29T00:00:00Z"),
                      cl("2.1.2", 0, "2026-11-29T00:00:00Z"), mp("zeta"), mp("alpha")], [])
        self.assertEqual(ids(got, "official"), ["mp_alpha", "mp_zeta", "cl_2.1.2_0", "cl_2.1.2_3", "cl_2.1.1_1"])

    def test_스킬은_스타순_논의는_점수순(self):
        got, _ = run([sk("a/a", 100), sk("b/b", 900), hn(1, points=50), hn(2, points=500), hn(3, points=50)],
                     [d("sk_a/a", section="skills"), d("sk_b/b", section="skills"), d("hn_1"), d("hn_2"), d("hn_3")])
        self.assertEqual(ids(got, "skills"), ["sk_b/b", "sk_a/a"])
        self.assertEqual(ids(got, "discussion"), ["hn_2", "hn_1", "hn_3"])

    def test_섹션당_5건(self):
        items = [sk(f"o/{n}", 100 + n) for n in range(7)]
        got, counts = run(items, [d(i["item_id"], section="skills") for i in items])
        self.assertEqual(len(got["sections"]["skills"]), 5)
        self.assertEqual(counts["overflow"], 2)

    def test_나열_순서를_섞어도_결과가_같다(self):
        items = [cl("2.1.1", 0, "2026-11-29T00:00:00Z"), mp("m"), sk("a/b", 500), sk("c/d", 500),
                 hn(1), hn(2, points=99), hn(3, stars=50)]
        decisions = [d("sk_a/b", section="skills"), d("sk_c/d", section="skills", merge_into="hn_3"),
                     d("hn_1", merge_into="cl_2.1.1_0"), d("hn_2", warns_about=["sk_a/b"]),
                     d("hn_3", section="skills")]
        expected = run(items, decisions)
        rng = random.Random(7)
        for _ in range(20):
            i2, d2 = items[:], decisions[:]
            rng.shuffle(i2)
            rng.shuffle(d2)
            self.assertEqual(run(i2, d2), expected)


class MainTest(unittest.TestCase):
    def test_arranged_json과_judge_절을_쓴다(self):
        with tempfile.TemporaryDirectory() as work:
            common.write_json(os.path.join(work, "items.json"), {"generated_at": "g", "items": [hn(1)]})
            common.write_json(os.path.join(work, "judged.json"), {"decisions": [d("hn_1")]})
            sys.argv = ["arrange.py", "--work", work]
            arrange.main()
            arranged = common.read_json(os.path.join(work, "arranged.json"))
            status = common.load_status(work)
        self.assertEqual(list(arranged["sections"]), ["official", "skills", "discussion"])
        self.assertEqual(status["judge"]["accepted"], 1)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""judged.json(LLM 1차 판정) 형식 검증 — 형식이 무너졌을 때만 실행을 중단시킨다.

형식 붕괴(JSON이 아님, 구조가 다름, 값의 종류가 틀림, 같은 항목의 판정이 두 개)는
뒤 단계가 억지로 해석하면 실패 원인을 찾기 어려워지므로 여기서 세운다. 반대로
판단의 결함(없는 항목 ID, 빠진 판정, 이상한 병합 지시)은 결정론적으로 복구할 수
있으므로 세우지 않는다. arrange 단계가 보정하고 status.json에 건수를 남긴다.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

DECISIONS = ("accept", "reject", "already_published")
SECTIONS = ("skills", "discussion", None)


def validate(raw: str) -> dict:
    """검증을 통과하면 파싱된 객체를, 실패하면 ValueError를 돌려준다."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"유효한 JSON이 아니다: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("기대 구조가 아니다: 최상위가 객체여야 한다")
    decisions = data.get("decisions")
    if not isinstance(decisions, list):
        raise ValueError("기대 구조가 아니다: decisions가 배열이어야 한다")

    ids: set[str] = set()
    for i, d in enumerate(decisions):
        where = f"decisions[{i}]"
        if not isinstance(d, dict):
            raise ValueError(f"기대 구조가 아니다: {where}가 객체여야 한다")
        if not isinstance(d.get("item_id"), str):
            raise ValueError(f"기대 구조가 아니다: {where}.item_id가 문자열이어야 한다")
        if d.get("decision") not in DECISIONS:
            raise ValueError(f"{where}.decision이 {DECISIONS} 중 하나여야 한다: {d.get('decision')!r}")
        if d.get("section") not in SECTIONS:
            raise ValueError(f"{where}.section이 skills·discussion·null 중 하나여야 한다: {d.get('section')!r}")
        merge_into = d.get("merge_into")
        if merge_into is not None and not isinstance(merge_into, str):
            raise ValueError(f"{where}.merge_into가 문자열이나 null이어야 한다")
        # 빠졌거나 null이면 "경고 없음"으로 본다. 자연스러운 LLM 출력 하나로 실행이 멈추면 안 된다.
        if d.get("warns_about") is None:
            d["warns_about"] = []
        warns = d["warns_about"]
        if not isinstance(warns, list) or not all(isinstance(w, str) for w in warns):
            raise ValueError(f"{where}.warns_about이 문자열 배열이어야 한다")
        if d["item_id"] in ids:
            raise ValueError(f"같은 항목의 판정이 두 번 나온다: {d['item_id']!r}")
        ids.add(d["item_id"])
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description="judged.json 형식을 검증한다")
    parser.add_argument("--work", default="work", help="작업 디렉터리")
    args = parser.parse_args()

    path = os.path.join(args.work, "judged.json")
    if not os.path.exists(path):
        print(f"✗ {path} 이 없다. 판정 단계가 파일을 남기지 못했다", file=sys.stderr)
        return 1
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    try:
        data = validate(raw)
    except ValueError as exc:
        print(f"✗ 형식 검증 실패 — {exc}", file=sys.stderr)
        return 1

    counts = {k: sum(1 for d in data["decisions"] if d["decision"] == k) for k in DECISIONS}
    print(f"✓ 형식 검증 통과 — 판정 {len(data['decisions'])}건 {counts}")
    print("  없는 ID·빠진 판정·잘못된 병합은 arrange 단계가 보정한다")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

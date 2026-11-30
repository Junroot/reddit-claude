#!/usr/bin/env python3
"""[1] collect — 네 소스에서 72시간 창의 항목을 모아 공통 스키마로 정규화한다.

산출물은 두 개다.

    work/items.json    정규화된 항목 목록
    work/status.json   실행 기록

공통 항목 스키마:

    {
      "item_id":       "hn_38210",         소스 접두사가 붙은 고유 ID
      "source":        "changelog"|"marketplace"|"skill_list"|"hn",
      "title":         "...",              원문 제목. 번역하지 않는다
      "url":           "https://...",      원문 URL
      "author":        "...",
      "published_at":  "2026-11-29T12:00:00Z" | null,   해석된 게시 시각
      "published_raw": "...",              소스가 준 원본 시각 문자열
      "body":          "...",              자르지 않은 본문
      "target_key":    "owner/repo"|...,   같은 대상을 가리키는 키(중복 방지)
      "signals":       { ... }             소스별 원시 신호
    }

소스별 통과 조건과 ID 규칙은 `scripts/sources/` 아래 각 모듈에 있다. 한 소스가
실패해도 나머지 소스의 수집을 계속한다. 이전 브리프에 실린 항목(seen.json)은
소스 ID나 대상 키가 같으면 여기서 뺀다.
"""

from __future__ import annotations

import argparse
import os
import sys

import common
import seen
from sources import changelog, hn, marketplace, skill_list

SOURCES = (
    ("changelog", changelog.collect),
    ("marketplace", marketplace.collect),
    ("skill_list", skill_list.collect),
    ("hn", hn.collect),
)


def main() -> int:
    parser = argparse.ArgumentParser(description="네 소스에서 스킬·에이전트 항목을 수집한다")
    parser.add_argument("--work", default="work", help="작업 디렉터리")
    parser.add_argument("--seen", default=None, help="이전 seen.json (기본 <work>/seen_prev.json)")
    args = parser.parse_args()

    seen_path = args.seen or os.path.join(args.work, "seen_prev.json")
    known = seen.seen_keys(seen.load_seen(seen_path))

    now_dt = common.now()
    status = common.blank_status(common.to_iso(now_dt))
    items: list = []

    for name, collect in SOURCES:
        entry = status["sources"][name]
        got: list = []
        try:
            collect(entry, now_dt, got)
            entry["collected"] = True
        except Exception as exc:
            # 한 소스가 죽어도 나머지 소스는 계속 수집한다. 이미 받아 둔 항목은
            # 버리지 않는다. `collected`가 거짓으로 남아 배너와 알림에 실패로 나온다.
            print(f"[{name}] 수집 실패: {type(exc).__name__}: {exc}", file=sys.stderr)
        fresh = [i for i in got if i.get("item_id") not in known and i.get("target_key") not in known]
        entry["already_seen"] = len(got) - len(fresh)
        entry["items"] = len(fresh)
        items.extend(fresh)

    common.write_json(os.path.join(args.work, "items.json"), {
        "generated_at": status["generated_at"],
        "items": items,
    })
    status["judge"]["items"] = len(items)
    common.save_status(args.work, status)

    print(f"\n총 {len(items)}건을 items.json에 썼다")
    for name, _ in SOURCES:
        s = status["sources"][name]
        mark = "정상" if s["collected"] else "수집 실패"
        print(f"  {name:11s} {mark} 항목 {s['items']} 제외 {s['filtered']} 이미 실음 {s['already_seen']}")

    # 전부 실패해도 여기서 세우지 않는다. 발행 여부 판정은 [6] publish가
    # status.json을 보고 한 곳에서 내린다.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""이미 실은 항목 목록(seen.json)을 읽고 갱신한다.

gh-pages에 페이지와 함께 올라가는 작은 파일이다. 실은 항목의 소스 ID와 대상 키
(스킬·플러그인은 원본 저장소)를 날짜와 함께 남겨, 같은 대상이 며칠 연속 실리지
않게 한다. 브리프 본문은 남기지 않는다.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import common

FIELDS = ("item_id", "target_key", "title", "published_on")


def load_seen(path: str) -> list[dict]:
    """목록을 읽는다. 없거나 깨졌으면 빈 목록이다(첫 실행과 같게 본다)."""
    try:
        data = common.read_json(path)
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return []
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return []
    return [
        {k: e[k] for k in FIELDS}
        for e in entries
        if isinstance(e, dict) and all(isinstance(e.get(k), str) for k in FIELDS)
    ]


def seen_keys(entries: list[dict]) -> set[str]:
    keys = set()
    for e in entries:
        keys.add(e["item_id"])
        keys.add(e["target_key"])
    return keys


def recent_published(entries: list[dict], today: date, days: int = 7) -> list[dict]:
    cutoff = (today - timedelta(days=days)).isoformat()
    return [
        {"target_key": e["target_key"], "title": e["title"]}
        for e in entries
        if e["published_on"] >= cutoff
    ]


def updated(entries: list[dict], published: list[dict], today: date, keep_days: int = 30) -> list[dict]:
    cutoff = (today - timedelta(days=keep_days)).isoformat()
    by_id = {e["item_id"]: dict(e) for e in entries if e["published_on"] >= cutoff}
    for p in published:
        by_id[p["item_id"]] = {
            "item_id": p["item_id"],
            "target_key": p["target_key"],
            "title": p["title"],
            "published_on": today.isoformat(),
        }
    return sorted(by_id.values(), key=lambda e: (e["published_on"], e["item_id"]))


def save_seen(path: str, entries: list[dict]) -> None:
    common.write_json(path, {"version": 1, "entries": entries})

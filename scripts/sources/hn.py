#!/usr/bin/env python3
"""Hacker News → "새 스킬" 또는 "커뮤니티 논의" 섹션.

관련도순 `search`를 여러 검색어로 부르고 objectID로 중복을 뺀다. 점수 하한은
API 조건으로 건다. 글이 GitHub 저장소를 가리키면 스타를 조회해 둔다. 섹션 분류와
범위 판정은 LLM 1차가 한다.
"""

from __future__ import annotations

import urllib.parse
from datetime import datetime

import common

QUERIES = ("Claude Code", "skill", "skills", "subagent", "subagents", "agent teams", "Claude Code hooks")
MIN_POINTS = 20
SEARCH = "https://hn.algolia.com/api/v1/search"


def search_url(query: str, start_ts: int) -> str:
    return SEARCH + "?" + urllib.parse.urlencode({
        "query": query,
        "tags": "story",
        "numericFilters": f"created_at_i>={start_ts},points>={MIN_POINTS}",
        "hitsPerPage": 50,
    })


def merge_hits(hit_lists: list[list[dict]]) -> list[dict]:
    seen, got = set(), []
    for hits in hit_lists:
        for h in hits:
            oid = str(h.get("objectID") or "")
            if oid and oid not in seen:
                seen.add(oid)
                got.append(h)
    return got


def to_item(hit: dict, stars: int | None) -> dict:
    oid = str(hit["objectID"])
    item_id = f"hn_{oid}"
    story_url = hit.get("url") or ""
    repo, target = common.github_target(story_url)
    published_raw = hit.get("created_at") or ""
    published = common.parse_iso(published_raw)
    return {
        "item_id": item_id,
        "source": "hn",
        "title": hit.get("title") or "",
        # 독자가 눌러 갈 곳은 논의가 붙은 HN 스레드다. 외부 주소는 신호에 남긴다.
        "url": f"https://news.ycombinator.com/item?id={oid}",
        "author": hit.get("author") or "",
        "published_at": common.to_iso(published) if published else None,
        "published_raw": published_raw,
        "body": hit.get("story_text") or "",
        "target_key": target or item_id,
        "signals": {
            "points": hit.get("points") or 0,
            "num_comments": hit.get("num_comments") or 0,
            "story_url": story_url,
            "repo": repo,
            "stars": stars,
        },
    }


def collect(entry: dict, now_dt: datetime, out: list) -> None:
    start_ts = int(common.window_start(now_dt).timestamp())
    # 한 요청이라도 실패하면 예외를 그대로 올린다. 일부 검색어만 빠진 결과를
    # 정상 수집으로 기록하면 그날 HN이 조용했던 것처럼 보인다.
    hit_lists = [(common.http_get_json(search_url(q, start_ts)) or {}).get("hits") or [] for q in QUERIES]
    hits = merge_hits(hit_lists)
    for h in hits:
        repo, _ = common.github_target(h.get("url") or "")
        out.append(to_item(h, common.github_stars(repo) if repo else None))
    print(f"[hn] 검색어 {len(QUERIES)}개 → 중복 제외 {len(hits)}건")

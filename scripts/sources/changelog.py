#!/usr/bin/env python3
"""Claude Code 변경 기록 → "공식 변경" 섹션.

변경 기록(CHANGELOG.md)에는 날짜가 없어 릴리스 시각은 Releases API에서 얻는다.
창 안 릴리스의 항목 중, 새 기능·변경을 알리는 동사로 시작하고 범위 안 주제를
다루는 줄만 받는다. 판정은 전부 이 스크립트가 한다.
"""

from __future__ import annotations

import re
from datetime import datetime

import common

CHANGELOG_URL = "https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md"
RELEASES_PATH = "repos/anthropics/claude-code/releases?per_page=30"

VERB = re.compile(r"^(Added|Changed|Improved)\b")
# `agent` 하나로 거르면 "Agent Platform", "Agent SDK"가 걸린다. 그래서 서브에이전트·
# 에이전트 팀·`/agents` 명령만 주제로 본다.
TOPIC = re.compile(r"\b(skills?|sub-?agents?|agent teams?|plugins?|hooks?)\b|/agents\b", re.I)

_SECTION = re.compile(r"^##\s+(\S+)\s*$")

# 키워드 머리 → 공식 문서 페이지(https://code.claude.com/docs/en/<page>.md). 순서가 출력 순서다.
DOC_MAP = (
    ("skill", "skills"),
    ("subagent", "sub-agents"),
    ("sub-agent", "sub-agents"),
    ("/agents", "sub-agents"),
    ("agent team", "agent-teams"),
    ("plugin", "plugins/overview"),
    ("hook", "hooks"),
)


def parse_changelog(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        m = _SECTION.match(line)
        if m:
            current = m.group(1)
            sections.setdefault(current, [])
        elif current is not None and line.startswith("- "):
            sections[current].append(line[2:].strip())
    return sections


def releases_in_window(releases: list[dict], start: datetime) -> list[dict]:
    got = []
    for r in releases or []:
        if not isinstance(r, dict) or r.get("draft"):
            continue
        published = common.parse_iso(r.get("published_at"))
        tag = str(r.get("tag_name") or "")
        if published is None or published < start or not tag:
            continue
        got.append({
            "version": tag[1:] if tag.startswith("v") else tag,
            "published_at": common.to_iso(published),
            "url": r.get("html_url") or "",
        })
    return got


def matched_keywords(line: str) -> list[str]:
    if not VERB.match(line):
        return []
    found: list[str] = []
    for m in TOPIC.finditer(line):
        word = m.group(0).lower()
        if word not in found:
            found.append(word)
    return found


def doc_pages(keywords: list[str]) -> list[str]:
    pages: list[str] = []
    for head, page in DOC_MAP:
        if page not in pages and any(k.startswith(head) for k in keywords):
            pages.append(page)
    return pages


def collect(entry: dict, now_dt: datetime, out: list) -> None:
    releases = releases_in_window(common.github_api_json(RELEASES_PATH), common.window_start(now_dt))
    sections = parse_changelog(common.http_get(CHANGELOG_URL).decode("utf-8", "replace"))
    filtered = 0
    for rel in sorted(releases, key=lambda r: r["published_at"], reverse=True):
        lines = sections.get(rel["version"])
        if lines is None:
            # 릴리스는 나왔는데 변경 기록에 절이 아직 없다. 다음 실행에서 다시 본다.
            print(f"[changelog] {rel['version']} 절이 변경 기록에 없어 건너뛴다")
            continue
        for index, line in enumerate(lines):
            keywords = matched_keywords(line)
            if not keywords:
                filtered += 1
                continue
            item_id = f"cl_{rel['version']}_{index}"
            out.append({
                "item_id": item_id,
                "source": "changelog",
                "title": line,
                "url": rel["url"],
                "author": "Anthropic",
                "published_at": rel["published_at"],
                "published_raw": rel["published_at"],
                "body": "",
                "target_key": item_id,
                "signals": {
                    "version": rel["version"],
                    "index": index,
                    "docs": doc_pages(keywords),
                    "keywords": keywords,
                },
            })
    entry["filtered"] = filtered
    print(f"[changelog] 창 안 릴리스 {len(releases)}건 → 통과 {len(out)}건, 제외 {filtered}건")

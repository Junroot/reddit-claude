#!/usr/bin/env python3
"""커뮤니티 스킬 목록 신규 등록 → "새 스킬" 섹션.

VoltAgent/awesome-agent-skills README의 항목 줄을, 창 시작 직전 커밋의 README와
비교해 새로 생긴 키만 받는다. 원본 GitHub 저장소를 확인할 수 있고 스타가
MIN_STARS 이상인 것만 남긴다. 개발 관련성은 LLM 1차가 판정한다.
"""

from __future__ import annotations

import re
from datetime import datetime

import common

REPO = "VoltAgent/awesome-agent-skills"
README = "README.md"
MIN_STARS = 100
UNDATED = "72시간 이내 등재"

ENTRY = re.compile(r"^- \*\*\[([^\]]+)\]\(([^)]+)\)\*\* - (.*)$", re.M)


def parse_entries(readme: str) -> dict[str, tuple[str, str]]:
    got: dict[str, tuple[str, str]] = {}
    for key, url, desc in ENTRY.findall(readme or ""):
        got.setdefault(key.strip(), (url.strip(), desc.strip()))
    return got


def new_keys(old: dict, new: dict) -> list[str]:
    return sorted(k for k in new if k not in old)


def _stars(repo: str) -> int | None:
    try:
        data = common.github_api_json(f"repos/{repo}")
    except Exception as exc:  # 한 건의 조회 실패는 그 항목만 뺀다
        print(f"[skill_list] {repo} 스타 조회 실패: {type(exc).__name__}: {exc}")
        return None
    value = data.get("stargazers_count") if isinstance(data, dict) else None
    return value if isinstance(value, int) else None


def collect(entry: dict, now_dt: datetime, out: list) -> None:
    sha = common.github_base_commit(REPO, README, now_dt)
    if not sha:
        print("[skill_list] 기준 커밋이 없어 신규 0건으로 본다")
        return
    old = parse_entries(common.github_raw(REPO, sha, README).decode("utf-8", "replace"))
    new = parse_entries(common.github_raw(REPO, "main", README).decode("utf-8", "replace"))
    keys = new_keys(old, new)
    filtered = 0
    for key in keys:
        url, desc = new[key]
        repo = common.parse_github_repo(url)
        stars = _stars(repo) if repo else None
        if repo is None or stars is None or stars < MIN_STARS:
            filtered += 1
            continue
        out.append({
            "item_id": f"sk_{key}",
            "source": "skill_list",
            "title": key,
            "url": url,
            "author": key.split("/", 1)[0],
            "published_at": None,
            "published_raw": UNDATED,
            "body": desc,
            "target_key": repo,
            "signals": {"repo": repo, "stars": stars, "skill_url": url},
        })
    entry["filtered"] = filtered
    print(f"[skill_list] 기준 {sha[:7]} 대비 신규 {len(keys)}건 → 통과 {len(keys) - filtered}건")

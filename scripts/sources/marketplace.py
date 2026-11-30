#!/usr/bin/env python3
"""공식 플러그인 마켓플레이스 신규 등재 → "공식 변경" 섹션.

창 시작 직전 커밋의 marketplace.json과 지금 파일을 플러그인 이름으로 비교한다.
상태를 남기지 않아도 되는 방식이다. `renames`에 적힌 이름 변경은 신규로 보지
않는다. 설치 명령은 마켓플레이스 이름과 플러그인 이름으로 스크립트가 만든다.
"""

from __future__ import annotations

import json
import urllib.parse
from datetime import datetime

import common

REPO = "anthropics/claude-plugins-official"
MANIFEST = ".claude-plugin/marketplace.json"
MARKETPLACE_NAME = "claude-plugins-official"
RAW = "https://raw.githubusercontent.com"
UNDATED = "72시간 이내 등재"


def _names(doc: dict) -> set[str]:
    return {p.get("name") for p in (doc or {}).get("plugins") or [] if isinstance(p, dict)}


def new_plugins(old: dict, new: dict) -> list[dict]:
    old_names = _names(old)
    renamed_to = {
        to for frm, to in ((new or {}).get("renames") or {}).items() if frm in old_names
    }
    got = [
        p for p in (new or {}).get("plugins") or []
        if isinstance(p, dict) and p.get("name")
        and p["name"] not in old_names and p["name"] not in renamed_to
    ]
    return sorted(got, key=lambda p: p["name"])


def repo_of(plugin: dict) -> str | None:
    source = plugin.get("source")
    if isinstance(source, dict) and source.get("url"):
        return common.parse_github_repo(source["url"])
    return None


def readme_url(plugin: dict) -> str | None:
    source = plugin.get("source")
    if isinstance(source, str) and source.startswith("./"):
        path = source[2:].strip("/")
        return f"{RAW}/{REPO}/main/{path}/README.md"
    if not isinstance(source, dict):
        return None
    repo = repo_of(plugin)
    if repo is None:
        return None
    kind = source.get("source")
    if kind == "url":
        return f"{RAW}/{repo}/{source.get('sha') or 'HEAD'}/README.md"
    if kind == "git-subdir" and source.get("path"):
        ref = source.get("sha") or source.get("ref") or "HEAD"
        return f"{RAW}/{repo}/{ref}/{source['path'].strip('/')}/README.md"
    return None


def target_key_of(plugin: dict) -> str:
    source = plugin.get("source")
    repo = repo_of(plugin)
    if repo and isinstance(source, dict) and source.get("source") == "git-subdir" and source.get("path"):
        return f"{repo}/{source['path'].strip('/')}".lower()
    if repo:
        return repo
    return f"mp:{plugin.get('name', '')}".lower()


def _page_url(plugin: dict) -> str:
    if plugin.get("homepage"):
        return plugin["homepage"]
    repo = repo_of(plugin)
    if repo:
        return f"https://github.com/{repo}"
    source = plugin.get("source")
    if isinstance(source, str) and source.startswith("./"):
        return f"https://github.com/{REPO}/tree/main/{source[2:].strip('/')}"
    return f"https://github.com/{REPO}"


def _author(plugin: dict) -> str:
    author = plugin.get("author")
    if isinstance(author, dict):
        return str(author.get("name") or "")
    return str(author or "")


def to_item(plugin: dict) -> dict:
    name = plugin["name"]
    return {
        "item_id": f"mp_{name}",
        "source": "marketplace",
        "title": plugin.get("displayName") or name,
        "url": _page_url(plugin),
        "author": _author(plugin),
        "published_at": None,
        "published_raw": UNDATED,
        "body": plugin.get("description") or "",
        "target_key": target_key_of(plugin),
        "signals": {
            "name": name,
            "category": plugin.get("category") or "",
            "install": f"/plugin install {name}@{MARKETPLACE_NAME}",
            "readme_url": readme_url(plugin),
            "repo": repo_of(plugin),
        },
    }


def base_commit(path: str, now_dt: datetime) -> str | None:
    """창 시작 시점에 `path`를 마지막으로 바꾼 커밋. 없으면 None."""
    query = urllib.parse.urlencode({
        "path": path, "until": common.to_iso(common.window_start(now_dt)), "per_page": 1,
    })
    commits = common.github_api_json(f"repos/{REPO}/commits?{query}")
    if isinstance(commits, list) and commits and isinstance(commits[0], dict):
        return commits[0].get("sha")
    return None


def collect(entry: dict, now_dt: datetime, out: list) -> None:
    sha = base_commit(MANIFEST, now_dt)
    if not sha:
        print("[marketplace] 기준 커밋이 없어 신규 0건으로 본다")
        return
    old = json.loads(common.github_raw(REPO, sha, MANIFEST).decode("utf-8", "replace"))
    new = json.loads(common.github_raw(REPO, "main", MANIFEST).decode("utf-8", "replace"))
    added = new_plugins(old, new)
    out.extend(to_item(p) for p in added)
    print(f"[marketplace] 기준 {sha[:7]} 대비 신규 {len(added)}건")

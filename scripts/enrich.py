#!/usr/bin/env python3
"""[4] enrich — 요약 단계가 읽을 원문을 미리 받아 둔다.

입력  work/arranged.json, work/items.json
출력  work/materials.json, status.json의 enrich 절

요약 단계 LLM은 파일 읽기·쓰기 도구만 있고 네트워크가 없다. 그래서 설치·적용
방법의 근거가 될 원문을 스크립트가 받는다.

    변경 기록     관련 공식 문서 페이지의 .md 원문(키워드가 든 절만)
    마켓플레이스  플러그인 README
    스킬 목록     SKILL.md, 없으면 저장소 README
    HN            상위 댓글, 글이 저장소를 가리키면 그 README

보강은 선정에 영향을 주지 않는다. 몇 건이 빠져도 요약 재료가 얇아질 뿐이므로
실패해도 계속하고, 이 단계가 통째로 실패해도 발행을 막지 않는다.
"""

from __future__ import annotations

import argparse
import os
import re
import sys

import common
import llm_input

MAX_REQUESTS = 40
DOC_CHARS = 6000
README_CHARS = 6000
MAX_COMMENTS = 8
COMMENT_CHARS = 500

DOCS_BASE = "https://code.claude.com/docs/en"
HN_ITEM = "https://hn.algolia.com/api/v1/items"
REPO_PREFIX = "repo:"

_TREE = re.compile(r"^https?://github\.com/([^/]+)/([^/]+)/tree/([^/]+)/(.+?)/?$", re.I)
_BLOB = re.compile(r"^https?://github\.com/([^/]+)/([^/]+)/blob/([^/]+)/(.+\.md)$", re.I)


def skill_md_url(skill_url: str) -> str | None:
    m = _TREE.match(skill_url or "")
    if m:
        owner, repo, ref, path = m.groups()
        return f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{path}/SKILL.md"
    m = _BLOB.match(skill_url or "")
    if m:
        owner, repo, ref, path = m.groups()
        return f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{path}"
    return None


def clip_doc(markdown: str, keywords: list[str]) -> str:
    """키워드가 든 `## ` 절만 이어 붙인다. 문서 페이지는 수백 KB가 되기도 한다."""
    parts = (markdown or "").split("\n## ")
    sections = [parts[0]] + ["## " + p for p in parts[1:]]
    lowered = [k.lower() for k in keywords]
    hits = [s for s in sections[1:] if any(k in s.lower() for k in lowered)]
    text = "\n\n".join(hits) if hits else (markdown or "")
    return text[:DOC_CHARS]


def plan_requests(arranged: dict, items_by_id: dict) -> list[tuple[str, str, str]]:
    plan: list = []
    sections = arranged.get("sections") or {}
    for name in ("official", "skills", "discussion"):
        for entry in sections.get(name) or []:
            item = items_by_id.get(entry["item_id"])
            if not item:
                continue
            s = item.get("signals") or {}
            source = item["source"]
            if source == "changelog":
                for page in s.get("docs") or []:
                    plan.append((item["item_id"], f"doc:{page}", f"{DOCS_BASE}/{page}.md"))
            elif source == "marketplace":
                if s.get("readme_url"):
                    plan.append((item["item_id"], "readme", s["readme_url"]))
            elif source == "skill_list":
                url = skill_md_url(s.get("skill_url") or "")
                if url:
                    plan.append((item["item_id"], "skill_md", url))
                elif s.get("repo"):
                    plan.append((item["item_id"], "readme", REPO_PREFIX + s["repo"]))
            elif source == "hn":
                oid = item["item_id"].split("_", 1)[-1]
                plan.append((item["item_id"], "comments", f"{HN_ITEM}/{oid}"))
                if s.get("repo"):
                    plan.append((item["item_id"], "readme", REPO_PREFIX + s["repo"]))
    return plan[:MAX_REQUESTS]


def parse_hn_comments(doc: dict) -> list[str]:
    got = []
    for child in (doc or {}).get("children") or []:
        text = llm_input.to_text((child or {}).get("text") or "")
        if text:
            got.append(text[:COMMENT_CHARS])
        if len(got) >= MAX_COMMENTS:
            break
    return got


def _fetch_text(url: str) -> str:
    if url.startswith(REPO_PREFIX):
        return common.github_readme(url[len(REPO_PREFIX):])
    return common.http_get(url).decode("utf-8", "replace")


def _blank() -> dict:
    return {"docs": [], "readme": "", "skill_md": "", "comments": []}


def main() -> int:
    parser = argparse.ArgumentParser(description="요약 재료로 원문을 받는다")
    parser.add_argument("--work", default="work", help="작업 디렉터리")
    args = parser.parse_args()

    arranged = common.read_json(os.path.join(args.work, "arranged.json"), {"sections": {}})
    items_doc = common.read_json(os.path.join(args.work, "items.json"), {"items": []})
    items_by_id = {it["item_id"]: it for it in items_doc.get("items") or []}
    queue = plan_requests(arranged, items_by_id)

    by_item: dict = {}
    requested = ok = failed = 0
    print(f"보강 요청 {len(queue)}건 (상한 {MAX_REQUESTS}건)")

    while queue:
        item_id, kind, url = queue.pop(0)
        material = by_item.setdefault(item_id, _blank())
        requested += 1
        try:
            if kind == "comments":
                material["comments"] = parse_hn_comments(common.http_get_json(url))
            else:
                text = _fetch_text(url)
                if kind.startswith("doc:"):
                    keywords = (items_by_id[item_id].get("signals") or {}).get("keywords") or []
                    material["docs"].append({"page": kind[4:], "text": clip_doc(text, keywords)})
                elif kind == "skill_md":
                    material["skill_md"] = text[:README_CHARS]
                else:
                    material["readme"] = text[:README_CHARS]
        except Exception as exc:
            failed += 1
            print(f"  ✗ {item_id} {kind}  {type(exc).__name__}: {exc}")
            repo = (items_by_id[item_id].get("signals") or {}).get("repo")
            # SKILL.md를 찾지 못하면 저장소 README로 한 번 더 시도한다.
            if kind == "skill_md" and repo and requested + len(queue) < MAX_REQUESTS:
                queue.insert(0, (item_id, "readme", REPO_PREFIX + repo))
            continue
        ok += 1
        print(f"  ✓ {item_id} {kind}")

    common.write_json(os.path.join(args.work, "materials.json"), {"by_item": by_item})
    common.record_section(args.work, "enrich", {"requested": requested, "ok": ok, "failed": failed})

    print(f"\n요청 {requested}건 중 {ok}건 성공, {failed}건 실패")
    if failed and not ok:
        print("모두 실패했지만 요약 단계를 정상 진행한다", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

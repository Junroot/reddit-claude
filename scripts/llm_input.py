#!/usr/bin/env python3
"""두 LLM 호출에 넣을 입력 파일을 만든다.

    llm_input.py judge       items.json + seen_prev.json   → judge_input.jsonl, judge_context.json
    llm_input.py summarize   arranged.json + materials.json → summary_input.json

판정 입력을 **항목당 한 줄(JSONL)**로 쓰는 것은 읽는 쪽 사정 때문이다.
들여쓴 JSON으로 쓰면 항목 하나가 여러 줄을 차지하는데, Claude Code의 Read는
기본 2천 줄까지만 준다. 한 줄 형식이면 한 번의 Read로 전부 읽힌다.

`items.json`을 통째로 넣으면 컨텍스트가 커진다. 그래서 여기서만 본문 길이를
자른다 — `items.json` 자체는 원문을 그대로 보존한다.

요약 입력에는 **원문 URL과 게시 시각을 넣지 않는다.** 2차 LLM은 항목을 가리킬
때 `[[item:<항목 ID>]]` 자리표시자만 쓰고, 링크와 시각은 발행 스크립트가
`items.json`에서 읽어 채운다. 애초에 주지 않으면 옮겨 적다 틀릴 일도 없다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from html.parser import HTMLParser

import common
import seen

# 통과 판정에는 제목과 도입부면 충분하다. 72시간 창의 후보는 수십 건이다.
JUDGE_BODY_CHARS = 300

# 2차에는 섹션당 5건, 최대 15건만 들어가므로 더 긴 본문을 넣어도 여유가 있다.
SUMMARY_BODY_CHARS = 2000


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list = []

    def handle_data(self, data):
        self.parts.append(data)


def to_text(raw: str) -> str:
    """HN 본문과 댓글은 HTML로 온다. 태그를 걷어내고 공백을 정리한다."""
    if not raw:
        return ""
    parser = _TextExtractor()
    try:
        parser.feed(raw)
        parser.close()
        text = "".join(parser.parts)
    except Exception:
        text = raw
    return re.sub(r"\s+", " ", text).strip()


def clip(text: str, limit: int) -> str:
    text = to_text(text)
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "…"


# ── 1차: 통과 판정 입력 ─────────────────────────────────────────────────────

def build_judge_input(items_doc: dict) -> list:
    """항목당 한 줄로 쓸 dict 목록. 줄 순서는 items.json 순서를 따른다."""
    return [
        {
            "item_id": it["item_id"],
            "source": it["source"],
            "title": it.get("title") or "",
            "excerpt": clip(it.get("body") or "", JUDGE_BODY_CHARS),
            "repo": (it.get("signals") or {}).get("repo"),
        }
        for it in (items_doc.get("items") or [])
    ]


def build_judge_context(seen_entries: list, today) -> dict:
    """최근 7일 동안 실은 항목. 대상 키로 못 잡는 같은 대상을 LLM이 가려낸다."""
    return {"recent_published": seen.recent_published(seen_entries, today)}


def write_jsonl(path: str, rows: list) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            # 항목 하나가 정확히 한 줄을 차지해야 한다. separators로 군더더기 공백을
            # 없애 줄 길이를 줄인다.
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


# ── 2차: 요약 입력 ──────────────────────────────────────────────────────────

SECTION_ORDER = ("official", "skills", "discussion")


def _blank_materials() -> dict:
    return {"docs": [], "readme": "", "skill_md": "", "comments": []}


def build_summary_input(arranged: dict, items_doc: dict, materials_doc: dict) -> dict:
    """섹션과 항목을 받은 순서 그대로 담는다. 순서를 다시 정하지 않는다."""
    by_id = {it["item_id"]: it for it in (items_doc.get("items") or [])}
    materials = materials_doc.get("by_item") or {}
    sections_in = arranged.get("sections") or {}

    sections = []
    for key in SECTION_ORDER:
        entries = []
        for entry in sections_in.get(key) or []:
            item = by_id.get(entry["item_id"])
            if not item:
                continue
            entries.append({
                "item_id": item["item_id"],
                "source": item["source"],
                "title": item.get("title") or "",
                "author": item.get("author") or "",
                "body": clip(item.get("body") or "", SUMMARY_BODY_CHARS),
                "materials": dict(_blank_materials(), **(materials.get(item["item_id"]) or {})),
                "merged": [
                    {"item_id": m, "source": by_id[m]["source"], "title": by_id[m].get("title") or ""}
                    for m in entry.get("merged") or [] if m in by_id
                ],
                "warned_by": [
                    {"item_id": w, "title": by_id[w].get("title") or ""}
                    for w in entry.get("warned_by") or [] if w in by_id
                ],
            })
        sections.append({"key": key, "entries": entries})

    return {"generated_at": arranged.get("generated_at") or "", "sections": sections}


# ── 실행 ────────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(description="LLM 입력 파일을 만든다")
    parser.add_argument("stage", choices=("judge", "summarize"))
    parser.add_argument("--work", default="work", help="작업 디렉터리")
    parser.add_argument("--seen", default=None, help="이전 seen.json (기본 <work>/seen_prev.json)")
    args = parser.parse_args()

    if args.stage == "judge":
        items_doc = common.read_json(os.path.join(args.work, "items.json"), {"items": []})
        rows = build_judge_input(items_doc)
        out = os.path.join(args.work, "judge_input.jsonl")
        write_jsonl(out, rows)
        seen_path = args.seen or os.path.join(args.work, "seen_prev.json")
        context = build_judge_context(seen.load_seen(seen_path), common.kst_today(common.now()))
        common.write_json(os.path.join(args.work, "judge_context.json"), context)
        print(f"항목 {len(rows)}건을 한 줄씩 {out}에 썼다 "
              f"({os.path.getsize(out) / 1024:.0f} KB), 최근 실은 항목 {len(context['recent_published'])}건")
        return 0

    arranged = common.read_json(os.path.join(args.work, "arranged.json"), {"sections": {}})
    items_doc = common.read_json(os.path.join(args.work, "items.json"), {"items": []})
    materials_doc = common.read_json(os.path.join(args.work, "materials.json"), {"by_item": {}})
    built = build_summary_input(arranged, items_doc, materials_doc)
    out = os.path.join(args.work, "summary_input.json")
    common.write_json(out, built)
    total = sum(len(s["entries"]) for s in built["sections"])
    print(f"항목 {total}건을 {out}에 썼다 ({os.path.getsize(out) / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""[3] arrange — LLM 1차 판정을 해석해 세 섹션으로 정리한다.

    items.json + judged.json → arranged.json, status.json의 judge 절

서로 다른 소스를 한 줄에 세우지 않으므로 교차 소스 점수는 없다. 섹션 안은 그
섹션 소스의 신호로만 정렬하고, 같은 값이면 항목 ID로 가른다. 같은 입력이면
나열 순서와 관계없이 언제나 같은 결과가 나온다.

LLM 판정의 결함은 멈추지 않고 복구한다. 빠진 판정은 거절로, 없는 ID의 판정은
무시로, 잘못된 병합 지시는 버림으로 처리하고 각각 건수를 남긴다.
"""

from __future__ import annotations

import argparse
import os

import common

SECTIONS = ("official", "skills", "discussion")
SECTION_CAP = 5
OFFICIAL_SOURCES = {"changelog", "marketplace"}
COMMUNITY_SOURCES = {"skill_list", "hn"}
_RANK = {name: i for i, name in enumerate(SECTIONS)}  # 작을수록 신뢰도가 높다


def _section_of(item: dict, decision: dict) -> str:
    if item["source"] == "skill_list":
        return "skills"
    section = decision.get("section") or "discussion"
    if section == "skills" and (item.get("signals") or {}).get("stars") is None:
        # 원본 저장소를 확인할 수 없는 HN 스킬 소개글은 신뢰 정보를 만들 수 없다.
        return "discussion"
    return section


def _cycle_nodes(edges: dict) -> set:
    """한 항목이 병합 지시 하나만 갖는 그래프에서 순환에 속한 항목들."""
    on_cycle: set = set()
    done: set = set()
    for start in sorted(edges):
        path, index = [], {}
        node = start
        while node in edges and node not in done and node not in index:
            index[node] = len(path)
            path.append(node)
            node = edges[node]
        if node in index:
            on_cycle.update(path[index[node]:])
        done.update(path)
    return on_cycle


def _sort_key(section: str, item: dict):
    s = item.get("signals") or {}
    if section == "official":
        if item["source"] == "marketplace":
            return (0, s.get("name") or "", 0.0, 0, item["item_id"])
        # 최신 릴리스가 먼저고, 같은 릴리스 안에서는 변경 기록에 적힌 순서다.
        published = common.parse_iso(item.get("published_at"))
        newest_first = -published.timestamp() if published else 0.0
        return (1, "", newest_first, s.get("index") or 0, item["item_id"])
    if section == "skills":
        return (-(s.get("stars") or 0), item["item_id"])
    return (-(s.get("points") or 0), item["item_id"])


def run(items_doc: dict, judged_doc: dict) -> tuple[dict, dict]:
    items = {it["item_id"]: it for it in (items_doc.get("items") or [])}
    counts = {k: 0 for k in ("items", "accepted", "rejected", "already_published",
                             "missing", "unknown_refs", "invalid_merges", "overflow")}
    counts["items"] = len(items)

    decisions: dict = {}
    for dec in judged_doc.get("decisions") or []:
        if dec["item_id"] not in items:
            counts["unknown_refs"] += 1
        elif items[dec["item_id"]]["source"] in COMMUNITY_SOURCES:
            decisions[dec["item_id"]] = dec

    # 1~5. 실을 항목과 각자의 섹션
    section_of: dict = {}
    for item_id in sorted(items):
        item = items[item_id]
        if item["source"] in OFFICIAL_SOURCES:
            section_of[item_id] = "official"
            continue
        dec = decisions.get(item_id)
        if dec is None:
            counts["missing"] += 1
        elif dec["decision"] == "reject":
            counts["rejected"] += 1
        elif dec["decision"] == "already_published":
            counts["already_published"] += 1
        else:
            section_of[item_id] = _section_of(item, dec)
    counts["accepted"] = len(section_of)

    # 6. 병합. 대상이 실리지 않거나 자기 자신이거나 순환이면 그 지시를 버린다.
    edges: dict = {}
    for item_id in sorted(section_of):
        target = (decisions.get(item_id) or {}).get("merge_into")
        if target is None:
            continue
        if target == item_id or target not in section_of:
            counts["invalid_merges"] += 1
        else:
            edges[item_id] = target
    for node in _cycle_nodes(edges):
        del edges[node]
        counts["invalid_merges"] += 1

    def root_of(node: str) -> str:
        while node in edges:
            node = edges[node]
        return node

    groups: dict = {}
    for item_id in section_of:
        groups.setdefault(root_of(item_id), []).append(item_id)

    rep_of: dict = {}
    entries: dict = {}
    for root, members in groups.items():
        best = min(_RANK[section_of[m]] for m in members)
        top = sorted(m for m in members if _RANK[section_of[m]] == best)
        rep = root if root in top else top[0]
        for m in members:
            rep_of[m] = rep
        entries[rep] = {"item_id": rep, "merged": sorted(m for m in members if m != rep), "warned_by": []}

    # 7. 경고는 경고 대상이 속한 그룹의 대표에 붙인다.
    for item_id in sorted(section_of):
        if section_of[item_id] != "discussion":
            continue
        for target in (decisions.get(item_id) or {}).get("warns_about") or []:
            rep = rep_of.get(target)
            if rep is None or rep == rep_of[item_id]:
                continue
            if item_id not in entries[rep]["warned_by"]:
                entries[rep]["warned_by"].append(item_id)
    for entry in entries.values():
        entry["warned_by"].sort()

    # 8~9. 섹션별 정렬과 상한
    sections: dict = {name: [] for name in SECTIONS}
    for rep, entry in entries.items():
        sections[section_of[rep]].append(entry)
    for name in SECTIONS:
        ordered = sorted(sections[name], key=lambda e: _sort_key(name, items[e["item_id"]]))
        counts["overflow"] += max(0, len(ordered) - SECTION_CAP)
        sections[name] = ordered[:SECTION_CAP]

    return {"generated_at": items_doc.get("generated_at") or "", "sections": sections}, counts


def main() -> int:
    parser = argparse.ArgumentParser(description="판정을 해석해 섹션별로 정리한다")
    parser.add_argument("--work", default="work", help="작업 디렉터리")
    args = parser.parse_args()

    items_doc = common.read_json(os.path.join(args.work, "items.json"), {"items": []})
    judged_doc = common.read_json(os.path.join(args.work, "judged.json"), {"decisions": []})
    arranged, counts = run(items_doc, judged_doc)
    common.write_json(os.path.join(args.work, "arranged.json"), arranged)
    common.record_section(args.work, "judge", counts)

    print(f"항목 {counts['items']}건 → 실음 후보 {counts['accepted']}건 "
          f"(거절 {counts['rejected']}, 이미 실음 {counts['already_published']}, 판정 없음 {counts['missing']})")
    print(f"  없는 ID 판정 {counts['unknown_refs']}건, 버린 병합 {counts['invalid_merges']}건, "
          f"상한 초과 {counts['overflow']}건")
    for name in SECTIONS:
        print(f"  {name:10s} {[e['item_id'] for e in arranged['sections'][name]]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""파이프라인의 여러 단계가 함께 쓰는 최소한의 도구.

Python 3 표준 라이브러리만 쓴다(D3). 러너에 python3가 기본 설치돼 있으므로
수집·순위 계산·발행 경로에는 의존성 설치 단계가 아예 없고, 이 경로의 실행
실패 원인에서 패키지 저장소 장애와 버전 충돌이 빠진다.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

BOT_UA = "reddit-claude-brief/1.0 (+https://github.com/Junroot/reddit-claude)"


# ── 시각 ────────────────────────────────────────────────────────────────────

KST = timezone(timedelta(hours=9))


def now() -> datetime:
    return datetime.now(timezone.utc)


def kst_today(now_dt: datetime) -> date:
    """seen.json의 날짜는 독자가 사는 KST 기준이다."""
    return now_dt.astimezone(KST).date()


def to_iso(dt: datetime) -> str:
    """UTC ISO8601 문자열로 바꾼다. 파일에 남는 시각 표기는 전부 이 형식이다."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text: str | None) -> datetime | None:
    """ISO8601 문자열을 UTC datetime으로 바꾼다. 해석할 수 없으면 None.

    게시 시각은 제3자가 준 값이라 형식이 어긋날 수 있다. 예외를 던져 수집
    전체를 세우는 대신 None을 돌려주고, 부르는 쪽이 그 항목을 어떻게 다룰지
    정하게 한다.
    """
    if not text:
        return None
    text = text.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hours_since(dt: datetime, reference: datetime) -> float:
    return (reference - dt).total_seconds() / 3600.0


# 모든 소스가 같은 시간 창을 쓴다. HN 점수와 저장소 스타는 며칠에 걸쳐 쌓이므로
# 하루치에 높은 기준을 걸면 이틀째에 기준을 넘는 항목을 영영 놓친다.
WINDOW_HOURS = 72


def window_start(now_dt: datetime) -> datetime:
    return now_dt - timedelta(hours=WINDOW_HOURS)


# ── HTTP ────────────────────────────────────────────────────────────────────

def http_get(url: str, headers: dict | None = None, timeout: int = 30) -> bytes:
    """GET 한 번. 200이 아니면 예외를 던진다. 재시도하지 않는다.

    실패는 부르는 쪽이 소스나 요청 단위로 기록하고, 다음 날 실행이 다시 받는다.
    시간 창이 72시간이라 하루 실패로 항목을 잃지 않는다.
    """
    req = urllib.request.Request(url, headers=headers or {"User-Agent": BOT_UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_get_json(url: str, headers: dict | None = None, timeout: int = 30):
    return json.loads(http_get(url, headers, timeout).decode("utf-8", "replace"))


# ── GitHub ──────────────────────────────────────────────────────────────────

_GITHUB_REPO = re.compile(r"^https?://(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+)", re.I)


def parse_github_repo(url: str) -> str | None:
    """GitHub URL에서 `owner/repo`(소문자)를 꺼낸다. GitHub이 아니면 None."""
    m = _GITHUB_REPO.match((url or "").strip())
    if not m:
        return None
    owner, repo = m.group(1), m.group(2)
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not repo:
        return None
    return f"{owner}/{repo}".lower()


_GITHUB_PATH = re.compile(r"^https?://(?:www\.)?github\.com/[^/\s]+/[^/\s#?]+(/[^#?\s]*)?", re.I)


def github_target(url: str) -> tuple[str | None, str | None]:
    """GitHub URL이 가리키는 (저장소, 대상 키). 스킬·플러그인을 가리키지 않으면 (None, None).

    저장소 루트면 대상은 저장소다. `tree/<ref>/<경로>`나 `blob/<ref>/<경로>`면 저장소 안의
    그 경로가 대상이다(파일이면 그 디렉터리). 한 저장소에 스킬이 여럿 든 모노레포에서
    형제 스킬이 서로를 가리지 않게 하고, 마켓플레이스 git-subdir의 `<repo>/<path>` 키와
    맞추기 위해서다. 이슈·PR·릴리스·커밋 같은 페이지는 저장소 전체를 대상으로 보지 않는다.
    """
    repo = parse_github_repo(url)
    m = _GITHUB_PATH.match((url or "").strip())
    if repo is None or m is None:
        return None, None
    rest = (m.group(1) or "").strip("/")
    if not rest:
        return repo, repo
    parts = rest.split("/")
    if parts[0] not in ("tree", "blob"):
        return None, None
    path = "/".join(parts[2:])
    if parts[0] == "blob" and "/" in path:
        path = path.rsplit("/", 1)[0]
    elif parts[0] == "blob":
        path = ""
    return repo, (f"{repo}/{path}".lower() if path else repo)


def github_api(path: str, accept: str = "application/vnd.github+json") -> bytes:
    headers = {"User-Agent": BOT_UA, "Accept": accept}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return http_get(f"https://api.github.com/{path}", headers)


def github_api_json(path: str):
    return json.loads(github_api(path).decode("utf-8", "replace"))


def github_raw(repo: str, ref: str, path: str) -> bytes:
    return http_get(f"https://raw.githubusercontent.com/{repo}/{ref}/{path}")


def github_readme(repo: str) -> str:
    return github_api(f"repos/{repo}/readme", "application/vnd.github.raw").decode("utf-8", "replace")


def github_stars(repo: str) -> int | None:
    """저장소 스타 수. 조회가 실패하면 None을 돌려주고 이유를 찍는다.

    한 저장소의 403·404가 소스 전체를 실패로 만들지 않게 여기서 삼킨다.
    """
    try:
        data = github_api_json(f"repos/{repo}")
    except Exception as exc:
        print(f"[github] {repo} 스타 조회 실패: {type(exc).__name__}: {exc}")
        return None
    value = data.get("stargazers_count") if isinstance(data, dict) else None
    return value if isinstance(value, int) else None


def github_base_commit(repo: str, path: str, now_dt: datetime) -> str | None:
    """시간 창이 시작할 때 `path`를 마지막으로 바꾼 커밋. 없으면 None.

    그 커밋의 파일과 지금 파일을 비교하면 창 안의 신규 등재를 상태 없이 알 수 있다.
    """
    query = urllib.parse.urlencode({"path": path, "until": to_iso(window_start(now_dt)), "per_page": 1})
    commits = github_api_json(f"repos/{repo}/commits?{query}")
    if isinstance(commits, list) and commits and isinstance(commits[0], dict):
        return commits[0].get("sha")
    return None


# ── 파일 ────────────────────────────────────────────────────────────────────

def read_json(path: str, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


# ── status.json ─────────────────────────────────────────────────────────────
#
# 실행 기록의 단일 출처다(D13). 발행 여부 판정과 페이지의 수집 상태 배너,
# Discord 알림 문구가 모두 이 한 파일을 읽으므로 서로 어긋날 수 없다.
# 소스 칸은 소스 단위로 센다. 남은 두 소스는 실행당 요청이 각 1회뿐이라 한 소스
# 안에서 일부 요청만 실패하는 상황이 존재하지 않고, 요청 건수를 세어 두면 없는
# 다중 요청 경로가 있는 것처럼 읽힌다. 요청 단위 기록은 실제로 여러 요청을
# 보내는 `enrich` 절에만 남는다.

STATUS_NAME = "status.json"


# 소스 키와 화면 이름. 배너와 알림이 이 순서로 순회한다.
SOURCE_LABELS = (
    ("changelog", "변경 기록"),
    ("marketplace", "공식 마켓플레이스"),
    ("skill_list", "커뮤니티 스킬 목록"),
    ("hn", "Hacker News"),
)


def blank_status(generated_at: str) -> dict:
    return {
        "generated_at": generated_at,
        # `collected`는 그 소스의 수집이 끝까지 성공했는가다. "성공했으나 0건"과
        # "실패해서 0건"이 갈라지는 자리이므로 항목 수와 따로 둔다.
        # `filtered`는 수집은 성공했지만 스크립트 통과 조건에 걸려 버린 항목 수,
        # `already_seen`은 이전 브리프에 이미 실려 뺀 항목 수다. `items`는 둘을 뺀 뒤의 수다.
        "sources": {
            key: {"collected": False, "items": 0, "filtered": 0, "already_seen": 0}
            for key, _ in SOURCE_LABELS
        },
        "enrich": {"requested": 0, "ok": 0, "failed": 0},
        # LLM 1차 판정을 스크립트가 해석한 결과. `items`는 판정에 넘긴 항목 수다.
        "judge": {
            "items": 0,
            "accepted": 0,
            "rejected": 0,
            "already_published": 0,
            "missing": 0,
            "unknown_refs": 0,
            "invalid_merges": 0,
            "overflow": 0,
        },
        "publish": {
            "refs": 0,
            "unresolved_refs": 0,
            "raw_links": 0,
            "unsafe_links": 0,
            "filtered_tags": 0,
            "filtered_attrs": 0,
            "missing_summaries": 0,
        },
    }


def status_path(work: str) -> str:
    return os.path.join(work, STATUS_NAME)


def _normalize(got: dict, defaults: dict) -> dict:
    """읽어 온 기록을 기본 스키마에 맞춘다. 없는 칸은 채우고 남는 칸은 버린다."""
    out = {}
    for key, default in defaults.items():
        value = got.get(key)
        if isinstance(default, dict):
            out[key] = _normalize(value if isinstance(value, dict) else {}, default)
        else:
            out[key] = default if value is None else value
    return out


def load_status(work: str) -> dict:
    """status.json을 읽는다. 없으면 빈 기록을 만든다.

    뒤 단계가 앞 단계의 기록 위에 자기 몫을 얹는 구조라, 없을 때 예외를 던지는
    대신 빈 기록으로 시작해 그 단계만이라도 관측 가능하게 둔다.

    읽어 온 기록은 언제나 현재 스키마로 정규화한다. 빠진 칸을 채우기만 하고
    남는 칸을 통과시키면, 재실행이 이전 실행의 status.json을 이어받는 경로에서
    지금은 수집하지 않는 소스의 항목 수가 살아남아 발행 여부 판정을 잘못
    통과시킨다(D4). 같은 문제가 소스 칸 **안의 필드**에서도 나므로 정리는
    필드 수준까지 내려간다 — 그래야 blank_status가 스키마의 단일 출처라는
    성질이 끝까지 성립한다(D6).
    """
    data = read_json(status_path(work))
    if not isinstance(data, dict):
        return blank_status(to_iso(now()))
    base = blank_status(data.get("generated_at") or to_iso(now()))
    return _normalize(data, base)


def save_status(work: str, status: dict) -> None:
    write_json(status_path(work), status)


def record_section(work: str, section: str, values: dict) -> dict:
    """status.json의 한 절을 갱신해 저장하고, 갱신된 전체를 돌려준다."""
    status = load_status(work)
    status.setdefault(section, {}).update(values)
    save_status(work, status)
    return status


# ── 발행 여부 ───────────────────────────────────────────────────────────────

def any_source_succeeded(status: dict) -> bool:
    """수집이 끝까지 성공한 소스가 하나라도 있는가.

    발행을 거르는 쪽이 더 위험하다. 고정 주소 한 페이지를 덮어쓰는 구조라
    발행하지 않으면 어제 페이지가 그 자리에 남고 독자는 그것을 오늘 브리프로
    읽는다. 통과 항목이 0건인 날도 "오늘은 통과한 항목이 없다" 페이지를 발행한다.
    모든 소스가 실패한 날에만 발행하지 않는다.
    """
    return any(
        bool((s or {}).get("collected"))
        for s in (status.get("sources") or {}).values()
    )

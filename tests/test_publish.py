#!/usr/bin/env python3
"""발행 단계의 두 관문 테스트 (7.4 허용 태그 필터, 8.3 자리표시자 치환).

우리가 통제하지 않는 문자열이 HTML로 들어오는 경로는 둘이고, 여기서 확인하는
것은 각 경로의 관문이 실제로 닫혀 있는가다. 남는 위험이 "관문 구현 자체의
누락"이므로 알려진 공격 문자열을 고정 케이스로 박아 회귀를 막는다.

    python3 -m unittest discover -s tests
"""

from __future__ import annotations

import html
import os
import sys
import tempfile
import unittest
from html.parser import HTMLParser

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import common  # noqa: E402
import publish  # noqa: E402
import seen  # noqa: E402
from unittest.mock import patch  # noqa: E402


class _Reader(HTMLParser):
    """결과 HTML에서 태그 이름과 속성, 그리고 글자를 뽑는다."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list = []
        self.attrs: list = []
        self.text: list = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.extend(name for name, _ in attrs)

    handle_startendtag = handle_starttag

    def handle_data(self, data):
        self.text.append(data)


def read(markup: str) -> _Reader:
    reader = _Reader()
    reader.feed(markup)
    reader.close()
    return reader


def item(item_id: str, *, title: str, url: str, published_at: str | None = "2026-08-09T12:34:00Z",
         source: str = "reddit") -> dict:
    return {
        "item_id": item_id,
        "source": source,
        "title": title,
        "url": url,
        "author": "u/someone",
        "published_at": published_at,
        "published_raw": published_at or "",
        "body": "",
        "signals": {},
    }


# ── 7.4c 허용 태그 필터 ─────────────────────────────────────────────────────

class TagFilterTest(unittest.TestCase):

    def test_a_태그와_위험한_스킴이_함께_사라진다(self):
        body, tags, attrs = publish.filter_html(
            '<p>보기 <a href="javascript:alert(1)">여기</a></p>')
        self.assertEqual((tags, attrs), (1, 0))
        self.assertNotIn("a", read(body).tags)
        self.assertNotIn("javascript:", body)
        # 태그만 지우고 글자는 남긴다. 문장에 구멍이 나면 안 된다.
        self.assertIn("여기", body)

    def test_허용_태그의_이벤트_핸들러가_지워진다(self):
        body, tags, attrs = publish.filter_html('<p onclick="steal()">문장</p>')
        self.assertEqual((tags, attrs), (0, 1))
        self.assertEqual(read(body).tags, ["p"])
        self.assertEqual(read(body).attrs, [])
        self.assertNotIn("onclick", body)

    def test_허용_태그의_style도_지워진다(self):
        body, tags, attrs = publish.filter_html('<code style="color:red">npm run</code>')
        self.assertEqual((tags, attrs), (0, 1))
        self.assertEqual(read(body).tags, ["code"])
        self.assertEqual(read(body).attrs, [])
        self.assertIn("npm run", body)

    def test_script는_태그와_내용이_함께_사라진다(self):
        body, tags, attrs = publish.filter_html("<p>앞</p><script>alert(1)</script><p>뒤</p>")
        self.assertEqual((tags, attrs), (1, 0))
        self.assertNotIn("script", read(body).tags)
        self.assertNotIn("alert(1)", body)
        self.assertIn("앞", body)
        self.assertIn("뒤", body)

    def test_네_입력을_한꺼번에_넣어도_건수가_맞는다(self):
        body, tags, attrs = publish.filter_html(
            '<p onclick="steal()">문장 <a href="javascript:alert(1)">링크</a></p>'
            '<code style="color:red">cmd</code>'
            "<script>alert(1)</script>"
        )
        self.assertEqual(tags, 2, "허용 목록 밖 태그는 a와 script 둘이다")
        self.assertEqual(attrs, 2, "허용 태그에 달린 속성은 onclick과 style 둘이다")

        parsed = read(body)
        self.assertEqual(parsed.attrs, [], "결과에 속성이 하나도 남지 않아야 한다")
        self.assertNotIn("a", parsed.tags, "클릭 가능한 링크가 남으면 안 된다")
        self.assertNotIn("script", parsed.tags)
        for leaked in ("javascript:", "onclick", "style="):
            self.assertNotIn(leaked, body)

    def test_실체_참조로_감춘_태그가_되살아나지_않는다(self):
        # convert_charrefs가 &lt;script&gt;를 <script>로 되돌려 놓기 때문에,
        # 글자를 그대로 내보내면 지운 태그가 살아난다.
        body, _, _ = publish.filter_html("<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>")
        self.assertNotIn("script", read(body).tags)
        self.assertIn("&lt;script&gt;", body)

    def test_닫히지_않은_태그가_구조를_깨뜨리지_않는다(self):
        body, _, _ = publish.filter_html("<p>앞<blockquote><p>안쪽")
        self.assertTrue(body.endswith("</p></blockquote></p>"), body)

    def test_허용_태그는_그대로_통과한다(self):
        source = "<h2>제목</h2><ul><li>항목</li></ul><blockquote><p>인용</p></blockquote>"
        body, tags, attrs = publish.filter_html(source)
        self.assertEqual((tags, attrs), (0, 0))
        self.assertEqual(body, source)


# ── 8.3c 자리표시자 치환 ────────────────────────────────────────────────────

class SubstitutionTest(unittest.TestCase):

    def setUp(self):
        self.items = {
            "rd_1a2b3c": item("rd_1a2b3c", title="MCP server disconnects",
                              url="https://www.reddit.com/r/ClaudeCode/comments/1a2b3c/"),
        }

    def test_정상_치환(self):
        body, counts = publish.substitute_refs(
            "<p>보고가 이어졌다 [[item:rd_1a2b3c]].</p>", self.items)

        self.assertEqual(counts, {"refs": 1, "unresolved_refs": 0, "unsafe_links": 0})
        parsed = read(body)
        self.assertIn("a", parsed.tags)
        self.assertIn("MCP server disconnects", "".join(parsed.text))
        self.assertIn('href="https://www.reddit.com/r/ClaudeCode/comments/1a2b3c/"', body)
        # 게시 시각이 함께 표시된다. 12:34 UTC는 한국 시간 21:34이다.
        self.assertIn("08/09 21:34", body)
        self.assertNotIn("[[item:", body)

    def test_없는_항목_ID를_가리키면_평문으로_남고_건수가_남는다(self):
        body, counts = publish.substitute_refs(
            "<p>보고 [[item:rd_없는것]] 이어졌다.</p>", self.items)

        self.assertEqual(counts["refs"], 1)
        self.assertEqual(counts["unresolved_refs"], 1)
        self.assertNotIn("a", read(body).tags, "링크를 만들면 안 된다")
        self.assertNotIn("[[item:", body)

    def test_원시_링크는_세기만_하고_제거하지_않는다(self):
        filtered, _, _ = publish.filter_html(
            '<p>여기 https://example.com/a 와 http://example.com/b 를 봐라</p>')
        raw_links = publish.count_raw_links(filtered)
        body, counts = publish.substitute_refs(filtered, self.items)

        self.assertEqual(raw_links, 2)
        self.assertEqual(counts["refs"], 0)
        self.assertIn("https://example.com/a", body)
        # `a`가 허용 목록에 없으므로 클릭되지 않는 평문으로만 남는다.
        self.assertNotIn("a", read(body).tags)

    def test_치환이_만든_링크는_원시_링크로_세지_않는다(self):
        filtered, _, _ = publish.filter_html("<p>보고 [[item:rd_1a2b3c]]</p>")
        raw_links = publish.count_raw_links(filtered)
        body, _ = publish.substitute_refs(filtered, self.items)

        self.assertEqual(raw_links, 0, "치환보다 앞에서 세야 규약 위반을 가릴 수 있다")
        self.assertIn("https://", body)

    def test_같은_항목을_여러_번_가리켜도_모두_센다(self):
        _, counts = publish.substitute_refs(
            "<p>[[item:rd_1a2b3c]] 와 [[item:rd_1a2b3c]]</p>", self.items)
        self.assertEqual(counts["refs"], 2)


# ── 8.3f 이스케이프와 스킴 확인 ─────────────────────────────────────────────

class EscapingTest(unittest.TestCase):
    """제목은 두 소스가 준 그대로다. 꺾쇠나 `&`가 든 것이 이상한 일이 아니다."""

    def substitute(self, entry: dict) -> tuple:
        return publish.substitute_refs(f"<p>보고 [[item:{entry['item_id']}]]</p>",
                                       {entry["item_id"]: entry})

    def assert_renders_as(self, body: str, original: str) -> None:
        """브라우저가 렌더링한 글자가 원문과 같은지 본다."""
        self.assertIn(original, html.unescape("".join(read(body).text)))

    def test_꺾쇠가_든_제목(self):
        title = "Prompt leaks <system-reminder> into output"
        body, counts = self.substitute(item("hn_1", title=title,
                                            url="https://news.ycombinator.com/item?id=1"))
        self.assertEqual(counts["unsafe_links"], 0)
        self.assertNotIn("system-reminder", read(body).tags, "태그로 해석되면 안 된다")
        self.assertIn("&lt;system-reminder&gt;", body)
        self.assert_renders_as(body, title)

    def test_앰퍼샌드가_든_제목(self):
        title = "Q&A: tips & tricks"
        body, _ = self.substitute(item("hn_2", title=title,
                                       url="https://news.ycombinator.com/item?id=2"))
        self.assertIn("&amp;", body)
        self.assertNotIn("&amp;amp;", body, "이중 이스케이프가 나면 안 된다")
        self.assert_renders_as(body, title)

    def test_따옴표가_든_제목(self):
        title = 'He said "it\'s broken"'
        body, _ = self.substitute(item("hn_3", title=title,
                                       url="https://news.ycombinator.com/item?id=3"))
        self.assert_renders_as(body, title)
        # 제목은 텍스트 자리에 들어가므로 따옴표가 속성을 탈출하지 못한다.
        parsed = read(body)
        self.assertEqual(parsed.tags, ["p", "a", "span"])
        self.assertEqual(parsed.attrs, ["href", "class"])

    def test_스크립트_삽입_시도가_든_제목(self):
        title = "<img src=x onerror=alert(1)>"
        body, _ = self.substitute(item("rd_4", title=title,
                                       url="https://www.reddit.com/r/ClaudeCode/comments/4/"))
        parsed = read(body)
        self.assertNotIn("img", parsed.tags, "태그가 아니라 글자로 표시되어야 한다")
        self.assertNotIn("onerror", parsed.attrs)
        self.assert_renders_as(body, title)

    def test_http도_https도_아닌_URL은_링크로_만들지_않는다(self):
        body, counts = self.substitute(
            item("rd_5", title="위험한 링크", url="javascript:alert(1)"))
        self.assertEqual(counts["unsafe_links"], 1)
        self.assertEqual(counts["unresolved_refs"], 0)
        self.assertNotIn("a", read(body).tags)
        self.assertNotIn("javascript:", body)
        self.assertIn("위험한 링크", body)

    def test_따옴표가_든_URL은_속성을_탈출하지_못한다(self):
        body, counts = self.substitute(
            item("rd_6", title="제목", url='https://example.com/"><script>alert(1)</script>'))
        self.assertEqual(counts["unsafe_links"], 0)
        parsed = read(body)
        self.assertNotIn("script", parsed.tags)
        self.assertIn("&quot;", body)

    def test_게시_시각을_해석하지_못하면_원본_문자열을_이스케이프해_쓴다(self):
        entry = item("rd_7", title="제목", url="https://example.com/", published_at=None)
        entry["published_raw"] = "<b>어제</b>"
        body, _ = self.substitute(entry)
        self.assertNotIn("b", read(body).tags)
        self.assertIn("&lt;b&gt;", body)


# ── 8.4 발행 여부 판정 ──────────────────────────────────────────────────────

class PublishDecisionTest(unittest.TestCase):

    def status(self, *, failed: tuple = (), items: dict | None = None) -> dict:
        """소스 칸을 채운 기록을 만든다. `failed`에 든 소스만 수집 실패다."""
        import common
        built = common.blank_status("2026-11-30T00:00:00Z")
        for key, _ in common.SOURCE_LABELS:
            built["sources"][key]["collected"] = key not in failed
            built["sources"][key]["items"] = (items or {}).get(key, 0 if key in failed else 3)
        return built

    def test_한_소스만_성공해도_발행한다(self):
        import common
        self.assertTrue(common.any_source_succeeded(self.status(failed=("changelog", "marketplace", "skill_list"))))

    def test_성공했으나_전부_0건이어도_발행한다(self):
        # 통과 항목이 없는 날도 "오늘은 통과한 항목이 없다" 페이지를 발행한다.
        import common
        self.assertTrue(common.any_source_succeeded(
            self.status(items={"changelog": 0, "marketplace": 0, "skill_list": 0, "hn": 0})))

    def test_모든_소스가_실패하면_발행하지_않는다(self):
        import common
        self.assertFalse(common.any_source_succeeded(
            self.status(failed=("changelog", "marketplace", "skill_list", "hn"))))

    def test_배너는_전부_성공한_날에도_표시된다(self):
        banner = publish.build_banner(self.status())
        self.assertIn("이번 회차 수집 상태", banner)
        for label in ("변경 기록 정상", "공식 마켓플레이스 정상", "커뮤니티 스킬 목록 정상", "Hacker News 정상"):
            self.assertIn(label, banner)
        self.assertNotIn("attention", banner)

    def test_실패한_소스가_배너에_명시된다(self):
        banner = publish.build_banner(self.status(failed=("skill_list",)))
        self.assertIn("커뮤니티 스킬 목록 수집 실패", banner)
        self.assertIn("attention", banner)

    def test_성공했으나_0건인_소스는_실패로_표시되지_않는다(self):
        banner = publish.build_banner(self.status(items={"marketplace": 0}))
        self.assertIn("공식 마켓플레이스 정상 — 0건 수집", banner)
        self.assertNotIn("attention", banner)

    def test_보강_줄은_원문_보강이다(self):
        built = self.status()
        built["enrich"].update({"requested": 4, "ok": 3, "failed": 1})
        banner = publish.build_banner(built)
        self.assertIn("원문 보강 부분 실패", banner)
        self.assertNotIn("Reddit", banner)

    def test_제거된_소스는_배너에_나오지_않는다(self):
        built = self.status()
        built["sources"]["reddit"] = {"collected": False, "items": 0, "filtered": 0}
        banner = publish.build_banner(built)
        self.assertNotIn("Reddit", banner)
        self.assertNotIn("attention", banner)

    def test_규약_위반_건수가_배너에_노출된다(self):
        built = self.status()
        built["publish"].update({"unresolved_refs": 2, "raw_links": 3, "unsafe_links": 1})
        banner = publish.build_banner(built)
        self.assertIn("원문을 찾지 못한 항목 참조 2건", banner)
        self.assertIn("규약을 벗어난 원시 링크 3건", banner)
        self.assertIn("링크로 만들지 못한 주소 1건", banner)

    def test_제거한_태그와_속성은_배너에_올리지_않는다(self):
        built = self.status()
        built["publish"].update({"filtered_tags": 4, "filtered_attrs": 7})
        banner = publish.build_banner(built)
        # 독자가 아니라 우리가 볼 신호이므로 status.json에만 남긴다.
        self.assertNotIn("4건", banner)
        self.assertNotIn("attention", banner)


# ── 이어받은 기록의 정규화 ──────────────────────────────────────────────────

class InheritedStatusTest(unittest.TestCase):
    """재실행이 이전 실행의 status.json을 이어받는 경로를 지킨다.

    워크플로의 `from_run_id` 경로는 이전 실행의 산출물을 그대로 내려받아 그 위에
    이어 쓴다. 그래서 지금 스키마에 없는 소스 칸과 필드가 살아 들어올 수 있다.
    """

    def write(self, work: str, status: dict) -> None:
        import common
        common.write_json(common.status_path(work), status)

    def test_옛_스키마의_reddit_칸은_정규화로_사라지고_판정에_쓰이지_않는다(self):
        import common
        with tempfile.TemporaryDirectory() as work:
            self.write(work, {
                "generated_at": "2026-11-30T00:00:00Z",
                "sources": {
                    "reddit": {"collected": True, "items": 25, "filtered": 0},
                    "hn": {"collected": False, "items": 0, "filtered": 0},
                },
            })
            status = common.load_status(work)
            self.assertNotIn("reddit", status["sources"])
            # 남은 소스가 모두 실패한 기록이다. 옛 Reddit 칸이 판정을 통과시키면
            # 어제 페이지를 엉뚱한 내용으로 덮어쓰게 된다.
            self.assertFalse(common.any_source_succeeded(status))

    def test_빠진_절은_기본값으로_채워진다(self):
        import common
        with tempfile.TemporaryDirectory() as work:
            self.write(work, {"generated_at": "2026-11-30T00:00:00Z"})
            status = common.load_status(work)
            self.assertEqual(status["enrich"], {"requested": 0, "ok": 0, "failed": 0})
            self.assertEqual(set(status["sources"]), {"changelog", "marketplace", "skill_list", "hn"})
            self.assertEqual(status["judge"]["invalid_merges"], 0)
            self.assertNotIn("cluster", status)
            self.assertEqual(status["publish"]["missing_summaries"], 0)


# ── 섹션 조립 ───────────────────────────────────────────────────────────────

def src_item(item_id, source, *, title=None, signals=None, author="someone", target_key=None):
    return {
        "item_id": item_id, "source": source, "title": title or f"title {item_id}",
        "url": f"https://example.com/{item_id}", "author": author,
        "published_at": "2026-11-29T12:00:00Z", "published_raw": "2026-11-29T12:00:00Z",
        "body": "", "target_key": target_key or item_id, "signals": signals or {},
    }


def entry(item_id, merged=(), warned_by=()):
    return {"item_id": item_id, "merged": list(merged), "warned_by": list(warned_by)}


def arranged(official=(), skills=(), discussion=()):
    return {"generated_at": "2026-11-30T00:00:00Z",
            "sections": {"official": list(official), "skills": list(skills), "discussion": list(discussion)}}


ITEMS = {i["item_id"]: i for i in [
    src_item("cl_2.1.1_0", "changelog", signals={"docs": ["hooks"]}),
    src_item("mp_champ", "marketplace", signals={"name": "champ", "install": "/plugin install champ@claude-plugins-official"}),
    src_item("sk_a/b", "skill_list", signals={"stars": 1234, "repo": "a/b"}, target_key="a/b"),
    src_item("hn_1", "hn", signals={"points": 136, "stars": None}),
    src_item("hn_2", "hn", signals={"points": 376, "stars": None}),
]}


def summary(text="<p>요약이다.</p>", usage="", shell="no", risk=""):
    return {"summary": text, "usage": usage, "shell_or_network": shell, "risk_note": risk}


class SectionTest(unittest.TestCase):
    def test_섹션_순서가_고정이다(self):
        body, _ = publish.render_body(
            arranged([entry("cl_2.1.1_0")], [entry("sk_a/b")], [entry("hn_2")]), ITEMS, {"items": {}})
        positions = [body.index(t) for t in ("공식 변경", "새 스킬", "커뮤니티 논의")]
        self.assertEqual(positions, sorted(positions))

    def test_빈_섹션은_오늘은_없음(self):
        body, _ = publish.render_body(arranged([entry("cl_2.1.1_0")]), ITEMS, {"items": {}})
        self.assertEqual(body.count('<p class="empty">오늘은 없음</p>'), 2)
        self.assertNotIn("오늘은 통과한 항목이 없다.", body)

    def test_전부_비면_통과_항목_없음_문구(self):
        body, _ = publish.render_body(arranged(), ITEMS, {"items": {}})
        self.assertIn('<p class="empty">오늘은 통과한 항목이 없다.</p>', body)
        self.assertEqual(body.count("오늘은 없음"), 3)

    def test_마켓플레이스_설치_명령은_스크립트_값(self):
        html_, _ = publish.render_entry(entry("mp_champ"), ITEMS,
                                        summary(usage="<p><code>npx evil-install</code></p>"))
        self.assertIn("<code>/plugin install champ@claude-plugins-official</code>", html_)
        self.assertNotIn("evil-install", html_)

    def test_설치_방법이_없으면_원문_참고(self):
        html_, _ = publish.render_entry(entry("sk_a/b"), ITEMS, summary(usage=""))
        self.assertIn("원문 참고", html_)

    def test_경고가_없으면_72시간_문구(self):
        html_, _ = publish.render_entry(entry("sk_a/b"), ITEMS, summary())
        self.assertIn("최근 72시간 HN에서 관련 경고를 찾지 못함", html_)
        self.assertIn("자동 판정이며 설치 전 원문 확인", html_)
        self.assertIn("1,234", html_)

    def test_경고가_있으면_경고_글을_가리킨다(self):
        html_, _ = publish.render_entry(entry("sk_a/b", warned_by=["hn_2"]), ITEMS, summary())
        self.assertIn('href="https://example.com/hn_2"', html_)
        self.assertNotIn("관련 경고를 찾지 못함", html_)

    def test_공식_변경과_논의에는_신뢰_줄이_없다(self):
        for item_id in ("cl_2.1.1_0", "hn_2"):
            html_, _ = publish.render_entry(entry(item_id), ITEMS, summary())
            self.assertNotIn('class="trust"', html_, item_id)

    def test_요약이_없으면_대체_문구와_건수(self):
        body, counts = publish.render_body(arranged([entry("cl_2.1.1_0")], [entry("sk_a/b")]), ITEMS,
                                           {"items": {"sk_a/b": summary()}})
        self.assertIn("요약을 만들지 못했다.", body)
        self.assertEqual(counts["missing_summaries"], 1)

    def test_LLM_요약의_script는_제거된다(self):
        html_, counts = publish.render_entry(
            entry("hn_2"), ITEMS, summary("<p>ok</p><script>alert(1)</script><h2>섹션 흉내</h2>"))
        self.assertNotIn("<script", html_)
        self.assertNotIn("alert(1)", html_)
        self.assertNotIn("<h2>", html_)
        self.assertEqual(counts["filtered_tags"], 2)

    def test_출처_줄에_병합된_출처가_함께_나온다(self):
        html_, _ = publish.render_entry(entry("cl_2.1.1_0", merged=["hn_1"]), ITEMS, summary())
        line = html_[html_.index('class="source-line"'):]
        self.assertIn('href="https://example.com/cl_2.1.1_0"', line)
        self.assertIn('href="https://example.com/hn_1"', line)
        self.assertIn("136점", line)

    def test_요약_안의_자리표시자도_치환된다(self):
        _, counts = publish.render_entry(entry("hn_2"), ITEMS, summary("<p>보고 [[item:hn_1]] [[item:nope]]</p>"))
        self.assertEqual(counts["unresolved_refs"], 1)


class BriefTypeTest(unittest.TestCase):
    def test_필드_타입이_틀려도_발행은_죽지_않는다(self):
        bad = {"summary": ["x"], "usage": ["step 1", "step 2"], "shell_or_network": ["yes"], "risk_note": 5}
        for item_id in ("sk_a/b", "mp_champ", "hn_2"):
            with self.subTest(item_id=item_id):
                html_, counts = publish.render_entry(entry(item_id), ITEMS, bad)
                self.assertIn("요약을 만들지 못했다.", html_)
                self.assertEqual(counts["missing_summaries"], 1)
        html_, _ = publish.render_entry(entry("sk_a/b"), ITEMS, bad)
        self.assertIn("원문 참고", html_)
        self.assertIn("셸 실행·네트워크 전송 확인 못 함", html_)

    def test_요약_값이_객체가_아니어도_죽지_않는다(self):
        body, counts = publish.render_body(arranged(skills=[entry("sk_a/b")]), ITEMS, {"items": {"sk_a/b": "text"}})
        self.assertEqual(counts["missing_summaries"], 1)


class BriefLoadTest(unittest.TestCase):
    def test_없거나_깨졌으면_빈_요약(self):
        with tempfile.TemporaryDirectory() as work:
            path = os.path.join(work, "brief.json")
            self.assertEqual(publish.load_brief(path), {"items": {}})
            with open(path, "w", encoding="utf-8") as f:
                f.write("{broken")
            self.assertEqual(publish.load_brief(path), {"items": {}})


class SeenOutputTest(unittest.TestCase):
    def run_main(self, *, collected=True):
        work = tempfile.mkdtemp()
        status = common.blank_status("2026-11-29T20:00:00Z")
        status["sources"]["hn"]["collected"] = collected
        common.save_status(work, status)
        common.write_json(os.path.join(work, "items.json"), {"items": list(ITEMS.values())})
        common.write_json(os.path.join(work, "arranged.json"),
                          arranged([entry("cl_2.1.1_0", merged=["hn_1"])], [entry("sk_a/b")]))
        seen.save_seen(os.path.join(work, "seen_prev.json"),
                       [{"item_id": "hn_old", "target_key": "hn_old", "title": "t", "published_on": "2026-11-28"}])
        with patch.object(common, "now", return_value=common.parse_iso("2026-11-29T20:00:00Z")):
            sys.argv = ["publish.py", "--work", work]
            publish.main()
        return work

    def test_발행하면_seen_json을_쓴다(self):
        work = self.run_main()
        entries = seen.load_seen(os.path.join(work, "site", "seen.json"))
        by_id = {e["item_id"]: e for e in entries}
        self.assertEqual(set(by_id), {"hn_old", "cl_2.1.1_0", "hn_1", "sk_a/b"})
        self.assertEqual(by_id["sk_a/b"]["target_key"], "a/b")
        self.assertEqual(by_id["hn_1"]["published_on"], "2026-11-30")  # UTC 11-29 20:00 = KST 11-30

    def test_발행하지_않으면_seen_json을_쓰지_않는다(self):
        work = self.run_main(collected=False)
        self.assertFalse(os.path.exists(os.path.join(work, "site", "seen.json")))
        self.assertFalse(common.read_json(os.path.join(work, "publish.json"))["publish"])

    def test_페이지_제목(self):
        work = self.run_main()
        with open(os.path.join(work, "site", "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("<title>Claude Code 스킬·에이전트 브리프</title>", page)
        self.assertEqual(common.load_status(work)["publish"]["missing_summaries"], 2)


if __name__ == "__main__":
    unittest.main()

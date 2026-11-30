#!/usr/bin/env python3
"""소스 모듈 네 개의 수집 규칙 테스트. 네트워크는 쓰지 않는다."""

from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import common  # noqa: E402
import json  # noqa: E402
import urllib.parse  # noqa: E402
import urllib.error  # noqa: E402
from sources import changelog, hn, marketplace, skill_list  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 11, 30, 0, 0, tzinfo=UTC)

CHANGELOG = """# Changelog

## 2.1.332

- Added skills from MCP servers (beta). They show as `server:skill` in the `/` menu
- Added a `PreSkillShellCommand` hook event that can refuse a skill's inline shell commands
- Fixed a skill failing to load when its name had a dot
- Fixed `opus` failing on Google Cloud's Agent Platform behind a gateway

## 2.1.331

- Improved `/agents` list to show each subagent's model
- Changed the status line refresh interval
"""


def release(version, published_at):
    return {
        "tag_name": f"v{version}",
        "published_at": published_at,
        "html_url": f"https://github.com/anthropics/claude-code/releases/tag/v{version}",
        "draft": False,
    }


def new_entry():
    return {"collected": False, "items": 0, "filtered": 0, "already_seen": 0}


class ChangelogTest(unittest.TestCase):
    def _collect(self, releases):
        out, entry = [], new_entry()
        with patch.object(common, "http_get", return_value=CHANGELOG.encode()), \
                patch.object(common, "github_api_json", return_value=releases):
            changelog.collect(entry, NOW, out)
        return out, entry

    def test_절별로_항목을_나눈다(self):
        parsed = changelog.parse_changelog(CHANGELOG)
        self.assertEqual(len(parsed["2.1.332"]), 4)
        self.assertEqual(len(parsed["2.1.331"]), 2)
        self.assertTrue(parsed["2.1.332"][0].startswith("Added skills"))

    def test_Fixed는_통과하지_않는다(self):
        self.assertEqual(changelog.matched_keywords("Fixed a skill failing to load when its name had a dot"), [])

    def test_Agent_Platform은_주제로_걸리지_않는다(self):
        self.assertEqual(changelog.matched_keywords("Changed routing on Google Cloud's Agent Platform"), [])

    def test_훅과_스킬이_함께_걸린다(self):
        line = changelog.parse_changelog(CHANGELOG)["2.1.332"][1]
        keywords = changelog.matched_keywords(line)
        self.assertEqual(keywords, ["hook", "skill"])
        self.assertEqual(changelog.doc_pages(keywords), ["skills", "hooks"])

    def test_서브에이전트_키워드는_sub_agents_문서(self):
        keywords = changelog.matched_keywords("Improved `/agents` list to show each subagent's model")
        self.assertEqual(changelog.doc_pages(keywords), ["sub-agents"])

    def test_창_밖_릴리스는_제외(self):
        start = datetime(2026, 11, 27, tzinfo=UTC)
        got = changelog.releases_in_window(
            [release("2.1.330", "2026-11-25T10:00:00Z"), release("2.1.331", "2026-11-28T10:00:00Z")], start
        )
        self.assertEqual([r["version"] for r in got], ["2.1.331"])

    def test_절이_없는_릴리스는_건너뛴다(self):
        out, entry = self._collect([release("2.1.333", "2026-11-29T10:00:00Z")])
        self.assertEqual(out, [])
        self.assertEqual(entry["filtered"], 0)

    def test_항목_형식(self):
        out, entry = self._collect([
            release("2.1.332", "2026-11-29T10:00:00Z"),
            release("2.1.331", "2026-11-28T10:00:00Z"),
        ])
        first = out[0]
        self.assertEqual(first["item_id"], "cl_2.1.332_0")
        self.assertEqual(first["source"], "changelog")
        self.assertEqual(first["url"], "https://github.com/anthropics/claude-code/releases/tag/v2.1.332")
        self.assertEqual(first["signals"]["docs"], ["skills"])
        self.assertEqual(first["target_key"], first["item_id"])
        self.assertEqual(first["published_at"], "2026-11-29T10:00:00Z")
        self.assertEqual([i["item_id"] for i in out], ["cl_2.1.332_0", "cl_2.1.332_1", "cl_2.1.331_0"])
        self.assertEqual(entry["filtered"], 3)


def manifest(*plugins, renames=None):
    doc = {"name": "claude-plugins-official", "plugins": list(plugins)}
    if renames is not None:
        doc["renames"] = renames
    return doc


def plugin(name, source=None, **extra):
    return dict({"name": name, "description": f"{name} desc", "category": "development",
                 "source": source or f"./plugins/{name}"}, **extra)


class MarketplaceTest(unittest.TestCase):
    def test_새_이름만_신규다(self):
        got = marketplace.new_plugins(manifest(plugin("a"), plugin("b")),
                                      manifest(plugin("c"), plugin("a"), plugin("b")))
        self.assertEqual([p["name"] for p in got], ["c"])

    def test_이름_변경은_신규가_아니다(self):
        got = marketplace.new_plugins(
            manifest(plugin("sap-fiori-mcp-server")),
            manifest(plugin("sap-ux-fiori-tools"), renames={"sap-fiori-mcp-server": "sap-ux-fiori-tools"}),
        )
        self.assertEqual(got, [])

    def test_세_가지_source_형식의_README_주소(self):
        raw = "https://raw.githubusercontent.com"
        cases = [
            (plugin("champion-kit"),
             f"{raw}/anthropics/claude-plugins-official/main/plugins/champion-kit/README.md"),
            (plugin("x", {"source": "url", "url": "https://github.com/Foo/Bar.git", "sha": "abc123"}),
             f"{raw}/foo/bar/abc123/README.md"),
            (plugin("y", {"source": "url", "url": "https://github.com/Foo/Bar"}),
             f"{raw}/foo/bar/HEAD/README.md"),
            (plugin("sap-ux-fiori-tools", {"source": "git-subdir", "url": "https://github.com/SAP/open-ux-tools.git",
                                           "path": "plugins-coding-agents/fiori", "sha": "08af9c2"}),
             f"{raw}/sap/open-ux-tools/08af9c2/plugins-coding-agents/fiori/README.md"),
        ]
        for p, expected in cases:
            with self.subTest(name=p["name"]):
                self.assertEqual(marketplace.readme_url(p), expected)
        self.assertIsNone(marketplace.readme_url(plugin("z", {"source": "command", "command": "npx z"})))

    def test_대상_키(self):
        self.assertEqual(marketplace.target_key_of(plugin("Local")), "mp:local")
        self.assertEqual(marketplace.target_key_of(
            plugin("x", {"source": "url", "url": "https://github.com/Foo/Bar.git"})), "foo/bar")
        self.assertEqual(marketplace.target_key_of(
            plugin("s", {"source": "git-subdir", "url": "https://github.com/SAP/open-ux-tools.git",
                         "path": "Plugins/Fiori"})), "sap/open-ux-tools/plugins/fiori")

    def _collect(self, commits, old, new):
        out, entry = [], new_entry()

        def raw(repo, ref, path):
            return json.dumps(new if ref == "main" else old).encode()

        with patch.object(common, "github_api_json", return_value=commits) as api, \
                patch.object(common, "github_raw", side_effect=raw):
            marketplace.collect(entry, NOW, out)
        return out, entry, api

    def test_설치_명령은_스크립트가_만든다(self):
        out, _, api = self._collect([{"sha": "base1"}], manifest(plugin("a")), manifest(plugin("a"), plugin("c")))
        self.assertEqual([i["item_id"] for i in out], ["mp_c"])
        self.assertEqual(out[0]["signals"]["install"], "/plugin install c@claude-plugins-official")
        self.assertIsNone(out[0]["published_at"])
        self.assertEqual(out[0]["published_raw"], "72시간 이내 등재")
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(api.call_args[0][0]).query)
        self.assertEqual(query["until"], ["2026-11-27T00:00:00Z"])
        self.assertEqual(query["path"], [".claude-plugin/marketplace.json"])

    def test_기준_커밋이_없으면_신규_0건(self):
        out, _, _ = self._collect([], manifest(), manifest(plugin("a")))
        self.assertEqual(out, [])


OLD_README = """# Awesome Agent Skills

- **[old/one](https://github.com/old/one)** - Existing skill
"""

NEW_README = OLD_README + """- **[Foo/bar-skill](https://github.com/Foo/Bar/tree/main/skills/bar)** - Review pull requests
- **[low/stars](https://github.com/low/stars)** - Few stars
- **[web/only](https://officialskills.sh/web/only)** - Not on GitHub
- [broken/line](https://github.com/broken/line) - wrong format
"""


class SkillListTest(unittest.TestCase):
    def _collect(self, stars_by_repo):
        out, entry = [], new_entry()

        def api(path):
            if path.startswith(f"repos/{skill_list.REPO}/commits"):
                return [{"sha": "base1"}]
            repo = path[len("repos/"):]
            value = stars_by_repo[repo]
            if isinstance(value, Exception):
                raise value
            return {"stargazers_count": value}

        def raw(repo, ref, path):
            return (NEW_README if ref == "main" else OLD_README).encode()

        with patch.object(common, "github_api_json", side_effect=api), \
                patch.object(common, "github_raw", side_effect=raw):
            skill_list.collect(entry, NOW, out)
        return out, entry

    def test_항목_줄을_읽는다(self):
        readme = ("- **[a/b](https://github.com/a/b)** - one\n"
                  "- [c/d](https://github.com/c/d) - two\n"
                  "- **[e/f](https://github.com/e/f)** - three\n")
        self.assertEqual(skill_list.parse_entries(readme), {
            "a/b": ("https://github.com/a/b", "one"),
            "e/f": ("https://github.com/e/f", "three"),
        })

    def test_같은_키는_처음_것을_쓴다(self):
        readme = "- **[a/b](https://github.com/a/b)** - one\n- **[a/b](https://github.com/x/y)** - two\n"
        self.assertEqual(skill_list.parse_entries(readme)["a/b"], ("https://github.com/a/b", "one"))

    def test_신규_키는_이름순(self):
        self.assertEqual(skill_list.new_keys({"a": 1}, {"c": 1, "a": 1, "b": 1}), ["b", "c"])

    def test_스타_미달은_제외(self):
        out, entry = self._collect({"foo/bar": 100, "low/stars": 99})
        self.assertEqual([i["item_id"] for i in out], ["sk_Foo/bar-skill"])
        self.assertEqual(entry["filtered"], 2)  # 스타 미달 1, GitHub 아님 1

    def test_GitHub이_아닌_URL은_제외(self):
        out, _ = self._collect({"foo/bar": 500, "low/stars": 500})
        self.assertNotIn("sk_web/only", [i["item_id"] for i in out])

    def test_스타_조회_한_건이_실패해도_소스는_성공(self):
        err = urllib.error.HTTPError("https://api.github.com/repos/low/stars", 403, "rate", {}, None)
        out, entry = self._collect({"foo/bar": 300, "low/stars": err})
        self.assertEqual([i["item_id"] for i in out], ["sk_Foo/bar-skill"])
        self.assertEqual(entry["filtered"], 2)

    def test_항목_형식(self):
        out, _ = self._collect({"foo/bar": 1234, "low/stars": 1})
        item = out[0]
        self.assertEqual(item["source"], "skill_list")
        self.assertEqual(item["target_key"], "foo/bar/skills/bar")
        self.assertEqual(item["signals"]["stars"], 1234)
        self.assertEqual(item["signals"]["repo"], "foo/bar")
        self.assertEqual(item["signals"]["skill_url"], "https://github.com/Foo/Bar/tree/main/skills/bar")
        self.assertEqual(item["published_raw"], "72시간 이내 등재")
        self.assertIsNone(item["published_at"])
        self.assertEqual(item["body"], "Review pull requests")


def hit(object_id, url="", points=30, title="t"):
    return {"objectID": str(object_id), "title": title, "url": url, "author": "u", "points": points,
            "num_comments": 4, "created_at": "2026-11-29T01:00:00.000Z", "story_text": None}


class MonorepoSiblingTest(unittest.TestCase):
    def test_같은_저장소의_다른_스킬은_대상_키가_다르다(self):
        a = skill_list.target_of("https://github.com/hyper-elements/hyper-elements/tree/main/skills/email-testing")
        b = skill_list.target_of("https://github.com/hyper-elements/hyper-elements")
        self.assertNotEqual(a, b)

    def test_마켓플레이스_git_subdir와_스킬_목록_tree가_같은_키(self):
        mp_key = marketplace.target_key_of(plugin("s", {"source": "git-subdir", "url": "https://github.com/SAP/open-ux-tools.git",
                                                        "path": "plugins-coding-agents/fiori"}))
        sk_key = skill_list.target_of("https://github.com/SAP/open-ux-tools/tree/main/plugins-coding-agents/fiori")
        self.assertEqual(mp_key, sk_key)


class HackerNewsTest(unittest.TestCase):
    def test_검색_URL에_점수_하한이_있다(self):
        parts = urllib.parse.urlsplit(hn.search_url("skills", 1764000000))
        query = urllib.parse.parse_qs(parts.query)
        self.assertEqual(parts.path, "/api/v1/search")
        self.assertEqual(query["numericFilters"], ["created_at_i>=1764000000,points>=20"])
        self.assertEqual(query["tags"], ["story"])
        self.assertEqual(query["query"], ["skills"])

    def test_검색어_간_중복을_뺀다(self):
        got = hn.merge_hits([[hit(1), hit(2)], [hit(2), hit(3)]])
        self.assertEqual([h["objectID"] for h in got], ["1", "2", "3"])

    def test_저장소를_가리키면_대상_키가_저장소(self):
        self.assertEqual(hn.to_item(hit(5, "https://github.com/Foo/Bar"), 10)["target_key"], "foo/bar")
        plain = hn.to_item(hit(6, "https://example.com/post"), None)
        self.assertEqual(plain["target_key"], "hn_6")
        self.assertIsNone(plain["signals"]["repo"])

    def test_이슈_스레드를_가리키면_저장소로_묶지_않는다(self):
        item = hn.to_item(hit(9, "https://github.com/anthropics/claude-code/issues/107757"), None)
        self.assertEqual(item["target_key"], "hn_9")
        self.assertIsNone(item["signals"]["repo"])

    def test_항목_URL은_HN_스레드(self):
        item = hn.to_item(hit(7, "https://example.com"), None)
        self.assertEqual(item["url"], "https://news.ycombinator.com/item?id=7")
        self.assertEqual(item["signals"]["story_url"], "https://example.com")
        self.assertEqual(item["published_at"], "2026-11-29T01:00:00Z")

    def test_스타_조회가_실패하면_None(self):
        out, entry = [], new_entry()
        with patch.object(common, "http_get_json", return_value={"hits": [hit(8, "https://github.com/a/b")]}) as get, \
                patch.object(common, "github_api_json", side_effect=OSError("boom")):
            hn.collect(entry, NOW, out)
        self.assertEqual(get.call_count, len(hn.QUERIES))
        self.assertEqual(len(out), 1)
        self.assertIsNone(out[0]["signals"]["stars"])
        self.assertEqual(out[0]["signals"]["repo"], "a/b")

    def test_검색_한_번이라도_실패하면_소스_실패(self):
        with patch.object(common, "http_get_json", side_effect=[{"hits": []}, OSError("down")]):
            with self.assertRaises(OSError):
                hn.collect(new_entry(), NOW, [])


if __name__ == "__main__":
    unittest.main()

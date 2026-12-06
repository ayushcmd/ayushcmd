#!/usr/bin/env python3
"""
Unit and integration tests for profile README scripts:
- Contribution scraper parsing and error handling
- Streak calculation (current streak with today handling, longest streak)
- Monthly aggregations and average calculations
- SVG XML validity for all generated SVGs
- Workflow YAML validity
"""
import os
import sys
import unittest
from datetime import date
import xml.etree.ElementTree as ET
import yaml

# Add scripts directory to path
HERE = os.path.dirname(__file__)
SCRIPTS_DIR = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS_DIR)

from fetch_contributions import compute_current_streak, compute_longest_streak, build_data
from render_heatmap_svg import render as render_heatmap
from make_info_card import render_info_card
import make_loc_stats
import make_star_stats


class TestContributionCalculations(unittest.TestCase):
    def test_streaks_with_today_active(self):
        days = [
            {"date": "2026-10-01", "count": 1},
            {"date": "2026-10-02", "count": 2},
            {"date": "2026-10-03", "count": 0},
            {"date": "2026-10-04", "count": 3},
            {"date": "2026-10-05", "count": 4},  # today
        ]
        cur_len, start, end = compute_current_streak(days)
        self.assertEqual(cur_len, 2)
        self.assertEqual(start, "2026-10-04")
        self.assertEqual(end, "2026-10-05")

    def test_streaks_with_today_inactive_but_yesterday_active(self):
        days = [
            {"date": "2026-10-01", "count": 1},
            {"date": "2026-10-02", "count": 2},
            {"date": "2026-10-03", "count": 3},  # yesterday
            {"date": "2026-10-04", "count": 0},  # today in progress
        ]
        cur_len, start, end = compute_current_streak(days)
        self.assertEqual(cur_len, 3)
        self.assertEqual(start, "2026-10-01")
        self.assertEqual(end, "2026-10-03")

    def test_streaks_with_broken_streak(self):
        days = [
            {"date": "2026-10-01", "count": 5},
            {"date": "2026-10-02", "count": 0},
            {"date": "2026-10-03", "count": 0},
        ]
        cur_len, start, end = compute_current_streak(days)
        self.assertEqual(cur_len, 0)
        self.assertIsNone(start)
        self.assertIsNone(end)

    def test_longest_streak(self):
        days = [
            {"date": "2026-10-01", "count": 2},
            {"date": "2026-10-02", "count": 1},
            {"date": "2026-10-03", "count": 3},
            {"date": "2026-10-04", "count": 0},
            {"date": "2026-10-05", "count": 1},
        ]
        long_len, start, end = compute_longest_streak(days)
        self.assertEqual(long_len, 3)
        self.assertEqual(start, "2026-10-01")
        self.assertEqual(end, "2026-10-03")

    def test_build_data_zero_division(self):
        days = [
            {"date": "2026-10-01", "count": 0},
            {"date": "2026-10-02", "count": 0},
        ]
        data = build_data(days, username="testuser")
        self.assertEqual(data["total_contributions"], 0)
        self.assertEqual(data["active_days"], 0)
        self.assertEqual(data["avg_per_active_day"], 0.0)

    def test_build_data_with_account_stats(self):
        days = [{"date": "2026-10-01", "count": 1}]
        stats = {
            "public_repos": 22,
            "total_stars": 58,
            "total_prs": 6,
            "merged_prs": 6,
            "commits_365d": 280,
            "code_reviews": 0,
            "total_issues": 30,
        }
        data = build_data(days, username="ayushcmd", account_stats=stats)
        self.assertEqual(data["github_stats"]["public_repos"], 22)
        self.assertEqual(data["github_stats"]["total_prs"], 6)
        self.assertEqual(data["github_stats"]["merged_prs"], 6)
        self.assertEqual(data["github_stats"]["commits_365d"], 280)
        self.assertEqual(data["github_stats"]["code_reviews"], 0)


class TestSVGValidity(unittest.TestCase):
    def test_generated_svgs_are_valid_xml(self):
        assets = [
            os.path.join(HERE, "..", "assets", "contrib-heatmap.svg"),
            os.path.join(HERE, "..", "assets", "ayush-ascii.svg"),
            os.path.join(HERE, "..", "assets", "info-card.svg"),
            os.path.join(HERE, "..", "assets", "codebase-analytics.svg"),
            os.path.join(HERE, "..", "assets", "star-stats.svg"),
            os.path.join(HERE, "..", "assets", "star-stats-portfoliostore99.svg"),
            os.path.join(HERE, "..", "assets", "star-stats-readmify.svg"),
            os.path.join(HERE, "..", "assets", "star-stats-automate-workflow.svg"),
        ]
        for path in assets:
            if os.path.exists(path):
                try:
                    tree = ET.parse(path)
                    root = tree.getroot()
                    self.assertTrue(root.tag.endswith("svg"), f"Root tag of {path} is not svg")
                except ET.ParseError as err:
                    self.fail(f"XML parse error in {path}: {err}")


def _sample_records():
    months = make_loc_stats.month_keys(date(2026, 11, 5))
    def record(name, private, live, authored):
        return {
            "name": name,
            "private": private,
            "live_lines": live,
            "live_by_language": {"Python": live // 2, "TypeScript": live - live // 2},
            "authored": {
                "total": authored,
                "last_30_days": authored // 10,
                "by_month": {months[-1]: authored // 10},
                "by_language": {},
            },
        }
    return [
        record("public-small", False, 1000, 2000),
        record("secret-big", True, 9000, 12000),
        record("public-big", False, 5000, 6000),
    ]


class TestCodebaseAnalytics(unittest.TestCase):
    def test_classification_excludes_vendor_lock_and_minified(self):
        self.assertEqual(make_loc_stats.classify("src/app.py"), "Python")
        self.assertEqual(make_loc_stats.classify("Dockerfile"), "Dockerfile")
        self.assertIsNone(make_loc_stats.classify("node_modules/lib/index.js"))
        self.assertIsNone(make_loc_stats.classify("package-lock.json"))
        self.assertIsNone(make_loc_stats.classify("static/app.min.js"))
        self.assertIsNone(make_loc_stats.classify("README.md"))

    def test_numstat_rename_paths(self):
        norm = make_loc_stats.normalize_numstat_path
        self.assertEqual(norm("src/{old => new}/file.py"), "src/new/file.py")
        self.assertEqual(norm("old.py => new.py"), "new.py")
        self.assertEqual(norm("plain.py"), "plain.py")

    def test_parse_numstat_filters_and_buckets(self):
        log = "\n".join([
            "@@2026-11-01T10:00:00+05:30",
            "10\t2\tapp.py",
            "500\t0\tpackage-lock.json",
            "-\t-\timage.png",
            "99999\t0\tgenerated.js",
            "7\t0\tnotebook.ipynb",
            "",
            "@@2026-09-01T10:00:00+05:30",
            "4\t1\tmain.ts",
        ])
        stats = make_loc_stats.parse_numstat(log, since="2026-10-06")
        self.assertEqual(stats["total"], 14)
        self.assertEqual(stats["last_30_days"], 10)
        self.assertEqual(stats["by_month"], {"2026-11": 10, "2026-09": 4})
        self.assertEqual(stats["by_language"], {"Python": 10, "TypeScript": 4})

    def test_count_live_skips_excluded_and_counts_notebook_code_cells(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text("x = 1\n\ny = 2\n")
            (root / "node_modules").mkdir()
            (root / "node_modules" / "dep.js").write_text("a\n" * 50)
            (root / "yarn.lock").write_text("x\n" * 50)
            (root / "nb.ipynb").write_text(json.dumps({"cells": [
                {"cell_type": "code", "source": ["a = 1\n", "\n", "b = 2\n"]},
                {"cell_type": "markdown", "source": ["# title"]},
            ]}))
            counts = make_loc_stats.count_live(root)
        self.assertEqual(counts, {"Python": 3, "Jupyter Notebook": 2})

    def test_authored_stats_uses_real_git_history(self):
        import shutil
        import subprocess
        import tempfile
        from pathlib import Path
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            def git(*args):
                subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            git("config", "user.name", "Ayush Raj")
            git("config", "user.email", "me@example.com")
            (repo / "mine.py").write_text("a = 1\n" * 5)
            git("add", "-A")
            git("commit", "-qm", "mine")
            (repo / "theirs.py").write_text("b = 1\n" * 40)
            git("add", "-A")
            git("-c", "user.name=Someone Else", "-c", "user.email=else@example.com",
                "commit", "-qm", "theirs")
            stats = make_loc_stats.authored_stats(repo, ["Ayush Raj"])
        self.assertEqual(stats["total"], 5)

    def test_report_masks_private_names_and_ranks_by_live_lines(self):
        report = make_loc_stats.build_report(
            _sample_records(), today=date(2026, 11, 5), show_private_names=False
        )
        names = [repo["name"] for repo in report["top_repositories"]]
        self.assertEqual(names, ["private-project-1", "public-big", "public-small"])
        self.assertNotIn("secret-big", str(report))
        self.assertEqual(report["totals"]["authored_lines"], 20000)
        self.assertEqual(report["totals"]["live_lines"], 15000)
        self.assertEqual(report["totals"]["private"], 1)
        self.assertEqual(len(report["monthly_authored"]), 12)
        self.assertEqual(report["monthly_authored"][-1]["month"], "2026-11")

    def test_report_shows_private_names_when_enabled(self):
        report = make_loc_stats.build_report(
            _sample_records(), today=date(2026, 11, 5), show_private_names=True
        )
        self.assertEqual(report["top_repositories"][0]["name"], "secret-big")
        self.assertTrue(report["top_repositories"][0]["private"])
        svg = make_loc_stats.render_svg(report)
        ET.fromstring(svg)
        self.assertIn("secret-big", svg)
        self.assertIn("Private repository", svg)
        self.assertNotIn("private-project-1", svg)

    def test_rendered_svg_is_valid_and_leaks_no_private_name(self):
        report = make_loc_stats.build_report(
            _sample_records(), today=date(2026, 11, 5), show_private_names=False
        )
        for svg in (make_loc_stats.render_svg(report), make_loc_stats.render_placeholder()):
            root = ET.fromstring(svg)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertNotIn("secret-big", svg)


def _raw_repos():
    return [
        {"name": "zeta", "stargazers_count": 3, "fork": False, "private": False},
        {"name": "Alpha", "stargazers_count": 3, "fork": False, "private": False},
        {"name": "big", "stargazers_count": 40, "fork": False, "private": False},
        {"name": "empty", "stargazers_count": 0, "fork": False, "private": False},
        {"name": "forked", "stargazers_count": 2, "fork": True, "private": False},
        {"name": "secret", "stargazers_count": 99, "fork": False, "private": True},
        {"name": "skipme", "stargazers_count": 7, "fork": False, "private": False},
    ]


class TestStarStats(unittest.TestCase):
    def test_parse_repos_filters_and_ranks(self):
        repos = make_star_stats.parse_repos(_raw_repos(), include_forks=True, excluded={"skipme"})
        self.assertEqual(
            [repo["name"] for repo in repos],
            ["big", "Alpha", "zeta", "forked", "empty"],
        )
        self.assertNotIn("secret", str(repos))

    def test_parse_repos_can_hide_forks(self):
        repos = make_star_stats.parse_repos(_raw_repos(), include_forks=False)
        self.assertNotIn("forked", [repo["name"] for repo in repos])

    def test_report_totals_and_first_snapshot(self):
        repos = make_star_stats.parse_repos(_raw_repos(), include_forks=True, excluded={"skipme"})
        report = make_star_stats.build_report(repos, previous={}, today="2026-11-11")
        self.assertEqual(report["totals"]["stars"], 48)
        self.assertEqual(report["totals"]["repositories"], 5)
        self.assertEqual(report["totals"]["starred_repositories"], 4)
        self.assertEqual(report["top_repository"], {"name": "big", "stars": 40})
        self.assertIsNone(report["change"]["stars"])
        self.assertEqual(report["history"], [{"date": "2026-11-11", "stars": 48}])

    def test_change_is_measured_against_previous_day_and_rerun_is_stable(self):
        repos = [{"name": "big", "stars": 50}]
        previous = {"history": [
            {"date": "2026-11-09", "stars": 40},
            {"date": "2026-11-10", "stars": 47},
            {"date": "2026-11-11", "stars": 49},
        ]}
        report = make_star_stats.build_report(repos, previous=previous, today="2026-11-11")
        self.assertEqual(report["change"], {"since": "2026-11-10", "stars": 3})
        self.assertEqual(
            [entry["date"] for entry in report["history"]],
            ["2026-11-09", "2026-11-10", "2026-11-11"],
        )
        self.assertEqual(report["history"][-1]["stars"], 50)

    def test_history_is_capped(self):
        previous = {"history": [
            {"date": f"2026-09-{day:02d}", "stars": day} for day in range(1, 31)
        ] + [{"date": f"2026-10-{day:02d}", "stars": day} for day in range(1, 11)]}
        report = make_star_stats.build_report(
            [{"name": "a", "stars": 1}], previous=previous, today="2026-11-11"
        )
        self.assertEqual(len(report["history"]), make_star_stats.HISTORY_DAYS)
        self.assertEqual(report["history"][-1]["date"], "2026-11-11")

    def test_negative_change_is_reported(self):
        previous = {"history": [{"date": "2026-11-10", "stars": 10}]}
        report = make_star_stats.build_report(
            [{"name": "a", "stars": 8}], previous=previous, today="2026-11-11"
        )
        self.assertEqual(report["change"]["stars"], -2)
        self.assertEqual(make_star_stats.change_tile(report["change"])[0], "-2")

    def test_rendered_svg_is_valid_and_lists_every_repository(self):
        repos = [{"name": f"repo-{index:02d}", "stars": 30 - index} for index in range(31)]
        repos.append({"name": "x" * 40, "stars": 0})
        report = make_star_stats.build_report(repos, previous={}, today="2026-11-11")
        svg = make_star_stats.render_svg(report)
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertEqual(root.attrib["height"], str(make_star_stats.card_height(32)))
        for index in range(31):
            self.assertIn(f"repo-{index:02d}", svg)
        self.assertNotIn("x" * 40, svg)
        self.assertIn("updated 2026-11-11", svg)

    def test_placeholder_svg_is_valid(self):
        root = ET.fromstring(make_star_stats.render_placeholder())
        self.assertTrue(root.tag.endswith("svg"))

    def test_fetch_repos_paginates(self):
        pages = {
            1: [{"name": f"r{i}"} for i in range(100)],
            2: [{"name": "last"}],
        }
        calls = []

        def fake_fetch(url):
            page = int(url.rsplit("page=", 1)[1])
            calls.append(page)
            return pages.get(page, [])

        original = make_star_stats.fetch_json
        make_star_stats.fetch_json = fake_fetch
        try:
            repos = make_star_stats.fetch_repos()
        finally:
            make_star_stats.fetch_json = original
        self.assertEqual(len(repos), 101)
        self.assertEqual(calls, [1, 2])


class TestStarStatsOrganizations(unittest.TestCase):
    def test_profiles_cover_personal_account_and_two_organizations(self):
        profiles = make_star_stats.all_profiles()
        self.assertEqual(
            [(profile["owner"], profile["theme"]) for profile in profiles],
            [
                (make_star_stats.USERNAME, "gold"),
                ("PortfolioStore99", "orange"),
                ("Readmify", "sky"),
            ],
        )
        self.assertEqual(len({profile["slug"] for profile in profiles}), 3)

    def test_each_card_uses_its_own_theme_colour(self):
        report = make_star_stats.build_report(
            [{"name": "tool", "stars": 5}], previous={}, today="2026-11-11", owner="X"
        )
        svgs = {}
        for profile in make_star_stats.all_profiles():
            svg = make_star_stats.render_svg(report, profile)
            ET.fromstring(svg)
            self.assertIn(make_star_stats.THEMES[profile["theme"]]["accent"], svg)
            self.assertIn(profile["title"], svg)
            svgs[profile["owner"]] = svg
        gold = make_star_stats.THEMES["gold"]["accent"]
        for owner in ("PortfolioStore99", "Readmify"):
            self.assertNotIn(gold, svgs[owner])

    def test_placeholders_are_valid_for_every_profile(self):
        for profile in make_star_stats.all_profiles():
            root = ET.fromstring(make_star_stats.render_placeholder(profile))
            self.assertTrue(root.tag.endswith("svg"))

    def test_empty_organization_still_renders(self):
        report = make_star_stats.build_report([], previous={}, today="2026-11-11", owner="Readmify")
        profile = make_star_stats.organization_profile("Readmify", "sky")
        root = ET.fromstring(make_star_stats.render_svg(report, profile))
        self.assertTrue(root.tag.endswith("svg"))

    def test_one_failing_account_does_not_block_the_others(self):
        import contextlib
        import io
        import tempfile
        import urllib.error
        from pathlib import Path

        def fake_fetch(owner=None):
            if owner == "Readmify":
                raise urllib.error.URLError("unreachable")
            return [{"name": f"{owner}-repo", "stargazers_count": 2, "fork": False, "private": False}]

        original_fetch = make_star_stats.fetch_repos
        original_root = make_star_stats.ROOT
        with tempfile.TemporaryDirectory() as tmp:
            make_star_stats.fetch_repos = fake_fetch
            make_star_stats.ROOT = Path(tmp)
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as raised:
                        make_star_stats.main()
            finally:
                make_star_stats.fetch_repos = original_fetch
                make_star_stats.ROOT = original_root
            written = sorted(path.name for path in (Path(tmp) / "assets").glob("*.svg"))
        self.assertEqual(raised.exception.code, 1)
        self.assertEqual(
            written,
            ["star-stats-details.svg", "star-stats-portfoliostore99.svg", "star-stats.svg", "stars-overview.svg"],
        )


class TestWorkflowYAML(unittest.TestCase):
    def test_workflow_yaml_syntax(self):
        wf_path = os.path.join(HERE, "..", ".github", "workflows", "update-profile-art.yml")
        self.assertTrue(os.path.exists(wf_path))
        with open(wf_path, "r", encoding="utf-8") as f:
            content = yaml.safe_load(f)
        self.assertIn("name", content)
        self.assertIn("jobs", content)
        steps = content["jobs"]["refresh-profile-art"]["steps"]
        self.assertIn("python scripts/make_star_stats.py", [step.get("run", "").strip() for step in steps])
        self.assertIn("schedule", content.get("on", content.get(True, {})))


class TestCompactDashboard(unittest.TestCase):
    def test_overview_totals_rankings_zero_and_missing(self):
        reports = {}
        for profile in make_star_stats.all_profiles():
            repos = [{"name": "small", "stars": 2}, {"name": "large", "stars": 8}] if profile["owner"] == make_star_stats.USERNAME else []
            reports[profile["owner"]] = make_star_stats.build_report(repos, previous={}, today="2026-11-11", owner=profile["owner"])
        self.assertEqual(make_star_stats.overview_totals(reports), {"personal": 10, "organizations": 0, "tracked": 2})
        svg = make_star_stats.render_overview(reports)
        ET.fromstring(svg)
        self.assertLess(svg.index("large"), svg.index("small"))
        self.assertIn("No starred repositories yet", svg)
        for owner in reports:
            if owner != make_star_stats.USERNAME:
                self.assertIn(owner, svg)
        del reports["Readmify"]
        self.assertIsNone(make_star_stats.overview_totals(reports)["organizations"])
        self.assertIn("Data unavailable", make_star_stats.render_overview(reports))

    def test_assets_exist_and_compact_dimensions(self):
        from pathlib import Path
        import re
        root = Path(HERE).parent
        readme = (root / "README.md").read_text(encoding="utf-8")
        for asset in re.findall(r'src="\./([^" ]+)"', readme):
            self.assertTrue((root / asset).is_file(), asset)
            ET.parse(root / asset)
        for name, height in [("contrib-heatmap", 245), ("info-card", 323), ("ayush-ascii", 300), ("codebase-overview", 156), ("stars-overview", 330)]:
            svg = ET.parse(root / "assets" / (name + ".svg")).getroot()
            self.assertLessEqual(float(svg.attrib["viewBox"].split()[3]), height)
        depth = 0
        for tag in re.findall(r'</?details>', readme):
            depth += -1 if tag.startswith('</') else 1
            self.assertGreaterEqual(depth, 0)
        self.assertEqual(depth, 0)
        self.assertLess(readme.index("I'm **Ayush Raj**"), readme.index('<details>'))
        self.assertEqual(readme.count('<summary><b>'), 3)
        headings = re.findall(r'^### `ayushcmd@github ~ \$ (.*?)`', readme, re.M)
        self.assertEqual(headings, ['whoami', 'cat about-me.md', 'ls featured-projects/', './analytics --overview', './stars --all', './support.sh'])

    def test_missing_account_metrics_are_not_zero(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'info.svg'
            render_info_card({}, output)
            svg = output.read_text(encoding='utf-8')
        ET.fromstring(svg)
        self.assertEqual(svg.count('>N/A</text>'), 6)
        self.assertNotIn('STREAK', svg)
        self.assertIn('PRs reviewed', svg)

    def test_overview_preserves_private_masking(self):
        report = make_loc_stats.build_report(_sample_records(), show_private_names=False)
        svg = make_loc_stats.render_overview(report)
        ET.fromstring(svg)
        self.assertNotIn('secret-big', svg)
        self.assertIn('20,000', svg)
        self.assertIn('15,000', svg)

    def test_language_shares_and_full_year_calendar(self):
        import make_languages_donut
        from datetime import timedelta
        totals = {"Python": 750, "TypeScript": 250}
        rows = make_languages_donut.group_languages(totals)
        self.assertAlmostEqual(sum(row[1] for row in rows), 100)
        self.assertEqual(rows[0][1], 75)
        root = ET.fromstring(make_languages_donut.build_svg(totals, 2))
        self.assertEqual(root.attrib['height'], '290')
        days = [{"date": (date(2025, 11, 12) + timedelta(days=i)).isoformat(), "count": i % 5} for i in range(365)]
        svg = render_heatmap(build_data(days, username='test'))
        root = ET.fromstring(svg)
        cells = [r for r in root.iter('{http://www.w3.org/2000/svg}rect') if 'cell' in r.attrib.get('class', '')]
        self.assertEqual(len(cells), 365)

    def test_workflow_branch_and_new_outputs(self):
        from pathlib import Path
        workflow = yaml.safe_load((Path(HERE).parent / '.github/workflows/update-profile-art.yml').read_text())
        triggers = workflow.get('on', workflow.get(True))
        self.assertEqual(triggers['push']['branches'], ['main'])
        self.assertIn('workflow_dispatch', triggers)
        steps = workflow['jobs']['refresh-profile-art']['steps']
        pattern = steps[-1]['with']['file_pattern']
        self.assertEqual(triggers['schedule'], [{'cron': '30 0,2,4,5,7,9,11,13,15,16,18 * * *'}])
        # Every generated README panel must be published by the refresh commit.
        import fnmatch
        import re
        readme = (Path(HERE).parent / 'README.md').read_text(encoding='utf-8')
        for asset in re.findall(r'src="\./(assets/[^" ]+\.svg)"', readme):
            if asset == 'assets/ayush-ascii.svg':
                continue  # Static portrait, not a daily data output.
            self.assertTrue(any(fnmatch.fnmatchcase(asset, glob) for glob in pattern.split()), asset)
        self.assertIn('assets/star-stats*.svg', pattern)
        self.assertIn('assets/codebase-analytics.svg', pattern)
        self.assertNotIn('assets/**', triggers['push']['paths'])


class TestWhoamiRefinement(unittest.TestCase):
    def test_accepted_answers_query_and_failures(self):
        from unittest.mock import patch, Mock
        from fetch_contributions import fetch_accepted_answers
        response = Mock()
        with patch('fetch_contributions.requests.post', return_value=response) as post:
            response.json.return_value = {'data': {'user': {'repositoryDiscussionComments': {'totalCount': 7}}}}
            self.assertEqual(fetch_accepted_answers('test', 'token'), 7)
            self.assertIn('onlyAnswers: true', post.call_args.kwargs['json']['query'])
            self.assertNotIn('nodes', post.call_args.kwargs['json']['query'])
            response.json.return_value['data']['user']['repositoryDiscussionComments']['totalCount'] = 0
            self.assertEqual(fetch_accepted_answers('test', 'token'), 0)
            response.json.return_value = {'errors': [{'message': 'denied'}]}
            self.assertIsNone(fetch_accepted_answers('test', 'token'))
            self.assertEqual(fetch_accepted_answers('test', 'token', previous=5), 5)
            post.reset_mock()
            self.assertIsNone(fetch_accepted_answers('test', None))
            post.assert_not_called()

    def test_months_cards_and_preserved_readme(self):
        from pathlib import Path
        import json, re, subprocess, html
        from make_info_card import recent_months, METRICS
        root = Path(HERE).parent
        data = json.loads((root / 'data/contributions.json').read_text())
        months = recent_months(data)
        self.assertEqual(len(months), 12)
        self.assertEqual(months[-1]['key'], data['range']['end'][:7])
        self.assertEqual(months[-1]['total'], data['monthly'][-1]['total'])
        self.assertIsNone(recent_months({'range': {'end':'2026-01-01'}})[-1]['total'])
        svg = ET.parse(root / 'assets/info-card.svg').getroot()
        groups = list(svg.iter('{http://www.w3.org/2000/svg}g'))
        self.assertEqual(sum(g.get('class') == 'month' for g in groups), 12)
        self.assertEqual(sum(g.get('class') == 'metric' for g in groups), 6)
        self.assertEqual([m[1] for m in METRICS], ['commits_365d','public_repos','code_reviews','total_prs','total_issues','accepted_discussion_answers'])
        readme = (root / 'README.md').read_text(encoding='utf-8')
        self.assertNotIn('contrib-heatmap', readme)
        self.assertTrue(readme.startswith('### `ayushcmd@github ~ $ whoami`'))
        badges = re.findall(r'alt="([^"]+)"', readme[readme.index('<p>'):readme.index('</p>')])
        self.assertEqual([html.unescape(b) for b in badges], ['Python','JavaScript','React','FastAPI','AWS','Docker','C++','MongoDB','Git & GitHub','PyTorch'])
        self.assertIn('<table><tr>', readme)
        self.assertIn('assets/ayush-ascii.svg', readme)


class TestRefreshReliability(unittest.TestCase):
    CALENDAR_HTML = (
        '<table><tr>'
        '<td class="ContributionCalendar-day" data-date="2026-11-02" aria-label="3 contributions"></td>'
        '<td class="ContributionCalendar-day" data-date="2026-11-01" aria-label="No contributions"></td>'
        '</tr></table>'
    )

    def load_workflow(self):
        from pathlib import Path
        path = Path(HERE).parent / '.github/workflows/update-profile-art.yml'
        return yaml.safe_load(path.read_text())

    def test_schedule_matches_requested_ist_times(self):
        workflow = self.load_workflow()
        triggers = workflow.get('on', workflow.get(True))
        minute, hours = triggers['schedule'][0]['cron'].split()[:2]
        ist = sorted(
            ((int(hour) * 60 + int(minute) + 330) % 1440) for hour in hours.split(',')
        )
        expected = [h * 60 for h in (0, 6, 8, 10, 11, 13, 15, 17, 19, 21, 22)]
        self.assertEqual(ist, expected)

    def test_workflow_is_hardened(self):
        workflow = self.load_workflow()
        job = workflow['jobs']['refresh-profile-art']
        self.assertEqual(workflow['concurrency']['group'], 'refresh-profile-art')
        self.assertFalse(workflow['concurrency']['cancel-in-progress'])
        self.assertLessEqual(job['timeout-minutes'], 60)
        self.assertEqual(job['env']['TZ'], 'Asia/Kolkata')
        uses = [step['uses'] for step in job['steps'] if 'uses' in step]
        self.assertIn('actions/checkout@v6', uses)
        self.assertIn('actions/setup-python@v6', uses)

    def test_parse_days_reads_counts_and_rejects_empty_markup(self):
        from fetch_contributions import parse_days
        self.assertEqual(
            parse_days(self.CALENDAR_HTML, 'tester'),
            [{'date': '2026-11-01', 'count': 0}, {'date': '2026-11-02', 'count': 3}],
        )
        with self.assertRaises(ValueError):
            parse_days('<html></html>', 'tester')

    def test_fetch_days_retries_then_succeeds(self):
        import requests
        from unittest.mock import patch, Mock
        from fetch_contributions import fetch_days
        good = Mock(text=self.CALENDAR_HTML)
        good.raise_for_status.return_value = None
        responses = [requests.ConnectionError('boom'), good]
        with patch('fetch_contributions.requests.get', side_effect=responses) as get, \
                patch('fetch_contributions.time.sleep') as sleep:
            days = fetch_days('tester', retry_delays=(5, 15))
        self.assertEqual(len(days), 2)
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(5)

    def test_fetch_days_raises_after_all_attempts_fail(self):
        import requests
        from unittest.mock import patch
        from fetch_contributions import fetch_days
        with patch('fetch_contributions.requests.get', side_effect=requests.Timeout('slow')) as get, \
                patch('fetch_contributions.time.sleep'):
            with self.assertRaises(requests.Timeout):
                fetch_days('tester', retry_delays=(1, 2))
        self.assertEqual(get.call_count, 3)

    def test_unchanged_data_does_not_rewrite_contributions_file(self):
        import json
        import tempfile
        from unittest.mock import patch
        import fetch_contributions
        days = [{'date': '2026-11-01', 'count': 2}]
        stats = {'public_repos': 1}
        first = build_data(days, 'tester', stats)
        first['generated_at'] = '2026-11-01T00:00:00Z'
        with tempfile.TemporaryDirectory() as folder:
            target = os.path.join(folder, 'contributions.json')
            with open(target, 'w', encoding='utf-8') as handle:
                json.dump(first, handle)
            with patch.object(fetch_contributions, 'OUT_PATH', target), \
                    patch.object(fetch_contributions, 'USERNAME', 'tester'), \
                    patch.object(fetch_contributions, 'fetch_days', return_value=days), \
                    patch.object(fetch_contributions, 'fetch_account_stats', return_value=stats):
                fetch_contributions.main()
                with open(target, encoding='utf-8') as handle:
                    self.assertEqual(json.load(handle)['generated_at'], '2026-11-01T00:00:00Z')
                changed = [{'date': '2026-11-01', 'count': 5}]
                with patch.object(fetch_contributions, 'fetch_days', return_value=changed):
                    fetch_contributions.main()
                with open(target, encoding='utf-8') as handle:
                    saved = json.load(handle)
        self.assertEqual(saved['total_contributions'], 5)
        self.assertNotEqual(saved['generated_at'], '2026-11-01T00:00:00Z')

    def test_incomplete_runs_keep_previous_codebase_stats(self):
        previous = {'totals': {'private': 4}}
        self.assertIsNone(make_loc_stats.incomplete_reason(previous, 0, False))
        self.assertIn('1 repository', make_loc_stats.incomplete_reason(previous, 1, False))
        self.assertIn('2 repositories', make_loc_stats.incomplete_reason(None, 2, False))
        self.assertIn('private repository listing', make_loc_stats.incomplete_reason(previous, 0, True))
        self.assertIsNone(make_loc_stats.incomplete_reason({'totals': {'private': 0}}, 0, True))
        self.assertIsNone(make_loc_stats.incomplete_reason(None, 0, True))

    def test_clone_retries_quick_failures_but_not_timeouts(self):
        import subprocess
        from unittest.mock import patch
        failure = subprocess.CalledProcessError(128, 'git')
        with patch.object(make_loc_stats, 'clone_repo', side_effect=[failure, None]) as clone, \
                patch.object(make_loc_stats.time, 'sleep'):
            make_loc_stats.clone_with_retry({'id': 1}, 'unused')
        self.assertEqual(clone.call_count, 2)
        with patch.object(make_loc_stats, 'clone_repo', side_effect=failure) as clone, \
                patch.object(make_loc_stats.time, 'sleep'):
            with self.assertRaises(subprocess.CalledProcessError):
                make_loc_stats.clone_with_retry({'id': 1}, 'unused')
        self.assertEqual(clone.call_count, make_loc_stats.CLONE_ATTEMPTS)
        timeout = subprocess.TimeoutExpired('git', 600)
        with patch.object(make_loc_stats, 'clone_repo', side_effect=timeout) as clone:
            with self.assertRaises(subprocess.TimeoutExpired):
                make_loc_stats.clone_with_retry({'id': 1}, 'unused')
        self.assertEqual(clone.call_count, 1)

    def test_private_listing_failure_is_reported(self):
        import io
        import urllib.error
        from unittest.mock import patch
        denied = urllib.error.HTTPError('https://api.github.com/user/repos', 403, 'denied', {}, io.BytesIO())
        public = [{'name': 'pub', 'private': False, 'fork': False, 'owner': {'login': 'tester'}}]

        def fake_paged(url):
            if '/user/repos' in url:
                raise denied
            return public

        with patch.object(make_loc_stats, 'TOKEN', 'token'), \
                patch.object(make_loc_stats, 'INCLUDE_PRIVATE', True), \
                patch.object(make_loc_stats, 'paged', side_effect=fake_paged):
            repos, failed = make_loc_stats.list_repos()
        self.assertTrue(failed)
        self.assertEqual([r['name'] for r in repos], ['pub'])


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""新车定期更新器契约测试（离线 fixture，不依赖外网）。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from scoring.updater import car_updater as u  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "updater"


class DiscoveryTest(unittest.TestCase):
    def test_parse_rss_titles_and_links(self):
        items = u.parse_rss_items((FIX / "rss.xml").read_text(encoding="utf-8"))
        self.assertEqual(len(items), 2)
        self.assertIn("星际X", items[0]["title"])
        self.assertTrue(items[0]["link"].startswith("https://"))

    def test_parse_brand_and_series_directory(self):
        brands = u.parse_brand_directory((FIX / "brands.js").read_text(encoding="utf-8"))
        self.assertIn("999", brands)
        series = u.parse_series_list((FIX / "brand_999.js").read_text(encoding="utf-8"), brand="星际汽车")
        ids = {s["series_id"] for s in series}
        self.assertIn("99901", ids)
        self.assertTrue(all(s["name"] for s in series))

    def test_parse_next_data_series(self):
        html = '<html><script id="__NEXT_DATA__" type="application/json">' + json.dumps({
            "props": {"pageProps": {"list": [{"seriesid": 99901, "seriesname": "星际X"}, {"id": 123}]}}
        }) + "</script></html>"
        found = u.parse_newcar_next_data(html)
        self.assertEqual(found, [{"series_id": "99901", "name": "星际X"}])

    def test_match_candidates_dedups_existing_and_registry(self):
        directory = [
            {"series_id": "6962", "name": "小米SU7", "brand": "小米"},
            {"series_id": "99901", "name": "星际X", "brand": "星际汽车"},
        ]
        items = u.parse_rss_items((FIX / "rss.xml").read_text(encoding="utf-8"))
        matched = u.match_series_from_items(items, directory, existing_series_ids={"6962"}, registry={"imported_series_ids": []})
        ids = [m["series_id"] for m in matched]
        self.assertIn("99901", ids)
        self.assertNotIn("6962", ids)


class TransformAndRunTest(unittest.TestCase):
    def test_build_series_addition_produces_scored_trims_with_unique_ids_and_slugs(self):
        raw = json.loads((FIX / "99901.json").read_text(encoding="utf-8"))
        existing = [{"id": "c500", "trim_slug": "existing-trim", "series_slug": "existing-series", "series_key": "existing"}]
        used_keys = {"existing"}
        used_semantic = {"pro-99901", "2027-pro-1"}
        info, cars, specs, params = u.transform_series(
            series_id="99901",
            raw=raw,
            brand="星际汽车",
            existing_cars_sample=existing,
            next_numeric_id=501,
            used_keys=used_keys,
            used_semantic=used_semantic,
            date="2027-01-01",
        )
        self.assertRegex(info["slug"], r"^[a-z0-9][a-z0-9-]*$")
        self.assertIn(info["key"], used_keys)
        self.assertNotIn("existing", {info["key"]})
        self.assertNotIn(info["slug"], {"existing-series"})
        self.assertTrue(all(c.get("detail_path") for c in cars))
        self.assertTrue(info["english"].isascii())
        self.assertTrue(cars)
        for c in cars:
            self.assertEqual(c["id"][0], "c")
            self.assertEqual(len(c["items"]), 30)
            self.assertTrue(c["trim_slug"].startswith("ah-"))
            self.assertNotIn(c["trim_slug"], used_semantic)
            self.assertEqual(c["k"], 1.0)
        self.assertEqual(len(specs), len(cars))
        self.assertEqual(len(params), len(cars))

    def test_dry_run_fixture_is_idempotent_and_does_not_write_release(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            (work / "state").mkdir(parents=True)
            (work / "state/series-directory.json").write_text(json.dumps([
                {"series_id": "99901", "name": "星际X", "brand": "星际汽车"}
            ]), encoding="utf-8")
            # copy fixture source files into expected fixture layout
            fdir = work / "fixtures"
            fdir.mkdir()
            import shutil
            shutil.copy(FIX / "rss.xml", fdir / "bing.xml")
            shutil.copy(FIX / "99901.json", fdir / "series_99901.json")

            args = dict(
                repo=REPO,
                fixtures_dir=fdir,
                state_dir=work / "state",
                date="2027-01-01",
                limit=1,
                dry_run=True,
                discover_only=False,
            )
            r1 = u.run_updater(**args)
            self.assertGreaterEqual(len(r1["matched_new_series"]), 1)
            self.assertTrue(r1["added_trims"] > 0)
            self.assertEqual(r1["dry_run"], True)
            self.assertFalse((work / "state/registry.json").exists(), "dry-run 不应写 registry")
            # discover-only 不写参数接口也不生成快照
            r2 = u.run_updater(**{**args, "discover_only": True, "dry_run": False})
            self.assertTrue(r2["discover_only"])
            self.assertEqual(r2["added_trims"], 0)



class PublishPipelineE2ETest(unittest.TestCase):
    def test_offline_fixture_publishes_new_release_and_reconciles(self):
        import shutil
        import yaml
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            # Build a mini repo that points REPO-aware scripts to copied scoring and release
            for sub in ("scoring/engine", "scoring/baseline", "scoring/generator", "scoring/config", "scoring/release", "scoring/facts"):
                shutil.copytree(REPO / sub, repo / sub, ignore=shutil.ignore_patterns("__pycache__"))
            (repo / "scoring/inputs").mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / "scoring/inputs/production-353.yaml", repo / "scoring/inputs/production-353.yaml")
            (repo / "scoring/tests/fixtures").mkdir(parents=True)
            shutil.copy(REPO / "scoring/tests/fixtures/online-production-353.json", repo / "scoring/tests/fixtures/online-production-353.json")
            (repo / "web/src/data").mkdir(parents=True)
            (repo / "web/scripts/seeds").mkdir(parents=True)
            cur_rid = json.loads((REPO / "web/release-lock.json").read_text())["release_id"]
            shutil.copy(REPO / "web/release-lock.json", repo / "web/release-lock.json")
            shutil.copytree(REPO / "releases" / cur_rid, repo / "releases" / cur_rid)
            # readable copied release dir
            for p in (repo / "releases" / cur_rid).rglob("*"):
                p.chmod(0o755 if p.is_dir() else 0o644)
            (repo / "releases" / cur_rid).chmod(0o755)
            shutil.copy(REPO / "web/src/data/specs-autohome.json", repo / "web/src/data/specs-autohome.json")
            shutil.copy(REPO / "web/src/data/vehicle-params.json", repo / "web/src/data/vehicle-params.json")
            shutil.copy(REPO / "web/scripts/seeds/catalog-meta.json", repo / "web/scripts/seeds/catalog-meta.json")
            shutil.copy(REPO / "web/scripts/seeds/cars-meta.json", repo / "web/scripts/seeds/cars-meta.json")
            # snapshot input
            snap_cur = yaml.safe_load((repo / "releases" / cur_rid / "snapshot.yaml").read_text())
            (repo / "scoring/inputs").mkdir(exist_ok=True)

            state = repo / "state"
            state.mkdir()
            (state / "series-directory.json").write_text(json.dumps([
                {"series_id": "99901", "name": "星际X", "brand": "星际汽车"}
            ]), encoding="utf-8")
            fx = repo / "fixtures"
            fx.mkdir()
            shutil.copy(FIX / "rss.xml", fx / "bing.xml")
            shutil.copy(FIX / "99901.json", fx / "series_99901.json")

            import subprocess as _sp
            for cmd in (["git", "init", "-q"], ["git", "config", "user.email", "test@example.com"],
                        ["git", "config", "user.name", "Test"], ["git", "add", "scoring"], ["git", "commit", "-qm", "baseline"]):
                _sp.run(cmd, cwd=str(repo), check=True)

            # Run a publish-only check without touching full frontend scripts (pass skip_frontend_build=True)
            report = u.run_updater(
                repo=repo, fixtures_dir=fx, state_dir=state, date="2027-01-01",
                limit=1, dry_run=False, discover_only=False, skip_frontend_build=True,
            )
            self.assertEqual(len(report["imported"]), 1)
            new_rid = report["release_id"]
            new_lock = json.loads((repo / "web/release-lock.json").read_text(encoding="utf-8"))
            self.assertEqual(new_lock["release_id"], new_rid)
            new_snap = yaml.safe_load((repo / "releases" / new_rid / "snapshot.yaml").read_text())
            self.assertEqual(len(new_snap["cars"]), len(snap_cur["cars"]) + report["added_trims"])
            # existing cars untouched by id
            old_by_id = {c["id"]: c for c in snap_cur["cars"]}
            for c in new_snap["cars"]:
                if c["id"] in old_by_id:
                    self.assertEqual(c.get("items"), old_by_id[c["id"]].get("items"))
                    self.assertEqual(c["p0"], old_by_id[c["id"]]["p0"])
            # reconcile passes for non-golden release
            proc = __import__("subprocess").run(
                [sys.executable, str(repo / "scoring/release/reconcile.py"), "--release", str(repo / "releases" / new_rid)],
                capture_output=True, text=True, timeout=120, cwd=str(REPO),
            )
            self.assertEqual(proc.returncode, 0, proc.stdout[-1000:] + proc.stderr[-1000:])
            # idempotency: run again with same fixtures -> registry has series id so 0 new imports
            r2 = u.run_updater(repo=repo, fixtures_dir=fx, state_dir=state, date="2027-01-01", limit=1, dry_run=False, skip_frontend_build=True)
            self.assertEqual(r2["added_trims"], 0)
            self.assertEqual(json.loads((repo / "web/release-lock.json").read_text())["release_id"], new_rid)


if __name__ == "__main__":
    unittest.main()

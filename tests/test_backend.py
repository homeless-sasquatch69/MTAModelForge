"""Headless unit tests for qt_backend output, settings and report text."""
import json
import os
import sys
import tempfile
import unittest
import urllib.parse
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import qt_backend as qb
import qt_shared as qs


class VersionTest(unittest.TestCase):
    def test_app_version(self):
        self.assertEqual(qb.APP_VERSION, "2.0.0")
        self.assertEqual(qb.DEFAULT_REPO, "homeless-sasquatch69/MTAModelForge")

    def test_parse_version(self):
        self.assertGreater(qb.parse_version("v2.1.0"), qb.parse_version("2.0.0"))
        self.assertEqual(qb.parse_version("v2.0.0-test2"), (2, 0, 0))
        self.assertEqual(qb.parse_version("2.1"), (2, 1, 0))


class ReportTextTest(unittest.TestCase):
    def test_edition_and_custom_repo(self):
        url, body, truncated = qb.build_github_issue_url(
            "Preview bug", "No textures", "Tester", [],
            edition="Lite", repo="example/Fork")
        self.assertFalse(truncated)
        self.assertIn("- Edition: Lite", body)
        self.assertIn("- App version: %s" % qb.APP_VERSION, body)
        self.assertTrue(url.startswith("https://github.com/example/Fork/issues/new?"))
        self.assertIn("title=Preview%20bug", url)

    def test_full_edition_and_default_repo(self):
        url, body, _ = qb.build_github_issue_url("t", "d", "", [], edition="Full")
        self.assertIn("- Edition: Full", body)
        self.assertTrue(url.startswith(qb.issues_url() + "?"))

    def test_old_repo_name_migrates_to_default(self):
        self.assertEqual(qb.issues_url("homeless-sasquatch69/VehicleModBuilder"),
                         qb.issues_url())

    def test_long_description_truncates_url_not_full_body(self):
        long_text = "line of report text\n" * 600
        url, body, truncated = qb.build_github_issue_url("t", long_text, "", [])
        self.assertTrue(truncated)
        self.assertIn(long_text.strip(), body)
        decoded = urllib.parse.unquote(url)
        self.assertIn("Report text truncated to fit the browser URL", decoded)
        self.assertLess(len(decoded), len(long_text))

    def test_attached_files_listed(self):
        _url, body, _ = qb.build_github_issue_url(
            "t", "d", "", [os.path.join("C:/tmp", "latest.log")])
        self.assertIn("## Attached files", body)
        self.assertIn("- latest.log", body)


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mtf_test_")
        self.path = os.path.join(self.tmp, "settings.json")

    def test_defaults_include_report_repo(self):
        s = qb.Settings(self.path)
        self.assertEqual(s.get("report_repo"), qb.DEFAULT_REPO)
        self.assertEqual(s.get("update_repo"), qb.DEFAULT_REPO)

    def test_roundtrip_report_and_update_repo(self):
        s = qb.Settings(self.path)
        s.set("author", "Tester")
        s.set("output_dir", self.tmp)
        s.set("report_repo", "me/test-repo")
        s.set("update_repo", "me/test-repo")
        s.save()
        s2 = qb.Settings(self.path)
        self.assertEqual(s2.get("author"), "Tester")
        self.assertEqual(s2.get("report_repo"), "me/test-repo")
        self.assertEqual(s2.get("update_repo"), "me/test-repo")

    def test_old_update_repo_migrates(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"update_repo": "homeless-sasquatch69/VehicleModBuilder"}, f)
        s = qb.Settings(self.path)
        self.assertEqual(s.get("update_repo"), qb.DEFAULT_REPO)

    def test_missing_report_repo_falls_back(self):
        s = qb.Settings(self.path)
        s.set("report_repo", "")
        self.assertEqual(qs.default_repo(s, "report_repo"), qb.DEFAULT_REPO)


class OutputTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mtf_out_")
        self.txd = os.path.join(self.tmp, "infernus.txd")
        self.dff = os.path.join(self.tmp, "infernus.dff")
        with open(self.txd, "wb") as f:
            f.write(b"TXD" * 4)
        with open(self.dff, "wb") as f:
            f.write(b"DFF" * 8)

    def test_create_resource_standard(self):
        out = os.path.join(self.tmp, "out")
        folder = qb.create_resource(out, "my_mod", self.txd, self.dff,
                                    411, "Tester", "Infernus", cache=False)
        names = sorted(os.listdir(folder))
        self.assertEqual(names, ["client.lua", "infernus.dff", "infernus.txd", "meta.xml"])
        with open(os.path.join(folder, "meta.xml"), encoding="utf-8") as f:
            meta = f.read()
        with open(os.path.join(folder, "client.lua"), encoding="utf-8") as f:
            lua = f.read()
        self.assertIn('cache="false"', meta)
        self.assertIn('name="Infernus"', meta)
        self.assertIn("local modelID = 411", lua)
        self.assertIn("engineLoadTXD('infernus.txd')", lua)
        self.assertIn("engineReplaceModel(dff, modelID)", lua)

    def test_create_resource_newmodels(self):
        out = os.path.join(self.tmp, "out")
        folder = qb.create_resource(out, "new_mod", self.txd, self.dff,
                                    611, "Tester", "Custom", newmodels=True)
        with open(os.path.join(folder, "client.lua"), encoding="utf-8") as f:
            lua = f.read()
        self.assertIn("engineRequestModel('vehicle')", lua)

    def test_zip_resource(self):
        folder = os.path.join(self.tmp, "zmod")
        os.makedirs(folder)
        with open(os.path.join(folder, "meta.xml"), "w", encoding="utf-8") as f:
            f.write("<meta/>")
        zpath = qb.zip_resource(folder)
        self.assertTrue(os.path.isfile(zpath))
        with zipfile.ZipFile(zpath) as zf:
            self.assertIn("zmod/meta.xml", zf.namelist())

    def test_pack_save_and_parse_roundtrip(self):
        folder = os.path.join(self.tmp, "pack")
        entries = [{
            "id": 411, "txd": "infernus.txd", "dff": "infernus.dff", "col": "",
            "txd_path": self.txd, "dff_path": self.dff, "col_path": "",
        }]
        qb.save_pack(folder, "Tester", "My Pack", entries, cache=False)
        parsed = qb.parse_resource(folder)
        self.assertEqual(parsed["author"], "Tester")
        self.assertEqual(parsed["name"], "My Pack")
        self.assertFalse(parsed["cache"])
        self.assertEqual(len(parsed["entries"]), 1)
        self.assertEqual(parsed["entries"][0]["id"], "411")
        self.assertEqual(parsed["entries"][0]["txd"], "infernus.txd")
        with open(os.path.join(folder, "meta.xml"), encoding="utf-8") as f:
            self.assertIn('cache="false"', f.read())

    def test_handling_sample_and_bad_line(self):
        data = qb.parse_handling_line(qb.HANDLING_SAMPLE)
        self.assertEqual(data["name"], "INFERNUS")
        lua = qb.render_handling_lua(data, 411)
        self.assertIn("local modelID = 411", lua)
        self.assertIn('["mass"] = 1400', lua)
        with self.assertRaises(ValueError):
            qb.parse_handling_line("bad line")
        with self.assertRaises(ValueError):
            qb.parse_handling_line("")


class SharedReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mtf_rep_")
        self.log = os.path.join(self.tmp, "latest.log")
        with open(self.log, "w", encoding="utf-8") as f:
            f.write("test log\n")

    def test_default_repo_helper(self):
        s = qb.Settings(os.path.join(self.tmp, "s.json"))
        self.assertEqual(qs.default_repo(s, "report_repo"), qb.DEFAULT_REPO)
        s.set("report_repo", "team/fork")
        self.assertEqual(qs.default_repo(s, "report_repo"), "team/fork")

    def test_save_report_zip(self):
        path = os.path.join(self.tmp, "report.zip")
        qs.save_report_zip(path, "Subject", "Description", "Tester", [self.log],
                           repo="team/fork", edition="Lite")
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            report = zf.read("report.txt").decode("utf-8")
        self.assertIn("files/latest.log", names)
        self.assertIn("report.txt", names)
        self.assertIn("- Edition: Lite", report)
        self.assertIn("Description", report)


if __name__ == "__main__":
    unittest.main()

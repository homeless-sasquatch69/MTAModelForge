"""Headless smoke tests for the full app and the Lite app."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton

import app_qt
import app_qt_lite as lite
import qt_backend as qb
import qt_shared as qs

APP = QApplication.instance() or QApplication([])


def pump():
    for _ in range(6):
        APP.processEvents()


def find_button(parent, text):
    for b in parent.findChildren(QPushButton):
        if b.text().strip() == text:
            return b
    return None


class BaseSmoke(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mtf_smoke_")
        self.txd = os.path.join(self.tmp, "infernus.txd")
        self.dff = os.path.join(self.tmp, "infernus.dff")
        self.log = os.path.join(self.tmp, "latest.log")
        with open(self.txd, "wb") as f:
            f.write(b"TXD" * 4)
        with open(self.dff, "wb") as f:
            f.write(b"DFF" * 8)
        with open(self.log, "w", encoding="utf-8") as f:
            f.write("log line\n")
        self.settings = qb.Settings(os.path.join(self.tmp, "settings.json"))
        self.settings.set("author", "Tester")
        self.settings.set("output_dir", self.tmp)
        self.settings.set("report_repo", "acme/test-issues")
        self.real_open = qs.webbrowser.open
        self.opened = []

        def fake_open(url):
            self.opened.append(url)
            return True

        qs.webbrowser.open = fake_open

    def tearDown(self):
        qs.webbrowser.open = self.real_open


class FullAppSmoke(BaseSmoke):
    def test_full_app_flow(self):
        win = app_qt.MainWindow(self.settings)
        win.show()
        pump()
        # report page: edition, repo, clipboard, status
        win.show_page("report")
        pump()
        rp = win._ensure_page("report")
        rp.subject_edit.setText("Preview bug")
        rp.desc_edit.setPlainText("Textures are missing in the preview.")
        rp.contact_edit.setText("TestUser")
        rp._add_paths([self.log])
        url, body, _trunc = rp._build_report()
        self.assertIn("https://github.com/acme/test-issues/issues/new?", url)
        self.assertIn("- Edition: Full", body)
        self.assertIn("- App version: %s" % qb.APP_VERSION, body)
        rp._open_issue()
        self.assertTrue(self.opened)
        self.assertIn("copied to clipboard", rp.status_label.text())
        self.assertEqual(APP.clipboard().text(), body)

        # settings: report repo field, save, report button
        win.show_page("settings")
        pump()
        sp = win._ensure_page("settings")
        self.assertEqual(sp.report_repo_edit.text(), "acme/test-issues")
        sp.author_edit.setText("Tester2")
        sp.report_repo_edit.setText("other/repo")
        sp._save()
        pump()
        saved = qb.Settings(self.settings.path)
        self.assertEqual(saved.get("author"), "Tester2")
        self.assertEqual(saved.get("report_repo"), "other/repo")
        btn = find_button(sp, "Report a Problem")
        self.assertIsNotNone(btn)
        btn.click()
        pump()
        self.assertEqual(win._current_key, "report")
        win.close()

    def test_full_builder_auto_match(self):
        win = app_qt.MainWindow(self.settings)
        pump()
        b = win._ensure_page("builder")
        b._handle_file_paths([self.txd, self.dff])
        pump()
        self.assertEqual(b.selected_target, (411, "Infernus"))
        win.close()


class LiteAppSmoke(BaseSmoke):
    def test_lite_app_flow(self):
        win = lite.LiteWindow(self.settings)
        win.show()
        pump()
        for key in win._order:
            win.show_tab(key)
            pump()

        # builder TXD summary + auto-match + clear
        b = win._tabs["builder"]
        b._handle_paths([self.txd, self.dff])
        pump()
        self.assertEqual(b.selected_target, (411, "Infernus"))
        self.assertTrue(b.txd_label.text().startswith("TXD:"))
        b._clear_builder()
        pump()
        self.assertEqual(b.txd_label.text(), "TXD: no file chosen")

        # report: Lite edition, custom repo, clipboard, status
        win.show_tab("report")
        pump()
        rp = win._tabs["report"]
        rp.subject_edit.setText("Lite bug")
        rp.desc_edit.setPlainText("Something broke.")
        rp.contact_edit.setText("TestUser")
        rp._add_paths([self.log])
        url, body, _trunc = rp._build_report()
        self.assertIn("https://github.com/acme/test-issues/issues/new?", url)
        self.assertIn("- Edition: Lite", body)
        rp._open_issue()
        self.assertTrue(self.opened)
        self.assertIn("copied to clipboard", rp.status_label.text())
        self.assertEqual(APP.clipboard().text(), body)

        # settings: report repo + report button
        win.show_tab("settings")
        pump()
        st = win._tabs["settings"]
        self.assertEqual(st.report_repo_edit.text(), "acme/test-issues")
        st.report_repo_edit.setText("other/repo")
        st._save()
        pump()
        saved = qb.Settings(self.settings.path)
        self.assertEqual(saved.get("report_repo"), "other/repo")
        btn = find_button(st, "Report a Problem")
        self.assertIsNotNone(btn)
        btn.click()
        pump()
        self.assertEqual(win._tab_widget.currentIndex(), win._order.index("report"))
        win.close()


if __name__ == "__main__":
    unittest.main()

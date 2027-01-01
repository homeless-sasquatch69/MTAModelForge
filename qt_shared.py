"""Shared PySide6 helpers used by the full app and the Lite app.

Keeping these pieces in one file means a fix (report text, Edition line,
clipboard copy, ZIP save, update check) lands in both builds at once.
Only QtCore, QtGui and QtWidgets are used.
"""
from __future__ import annotations

import json
import os
import platform
import sys
import threading
import urllib.request
import webbrowser
import zipfile

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QMessageBox

import qt_backend as qb
from qt_backend import parse_version


def default_repo(settings, key="update_repo"):
    """Return a settings repo value, with the built-in default as fallback."""
    value = str(settings.get(key) or "").strip().strip("/")
    if not value:
        return qb.DEFAULT_REPO
    if value.lower() == "homeless-sasquatch69/vehiclemodbuilder":
        return qb.DEFAULT_REPO
    return value


class ReleaseChecker(QObject):
    """Reads the latest GitHub Release in a background thread."""

    finished = Signal(bool, str, str, str)  # ok, tag, url, error

    def __init__(self, parent=None, user_agent="MTAModelForge"):
        super().__init__(parent)
        self._user_agent = user_agent

    def check(self, repo: str) -> None:
        def run() -> None:
            ok = False
            tag = ""
            url = ""
            err = ""
            try:
                req = urllib.request.Request(
                    "https://api.github.com/repos/%s/releases/latest" % repo,
                    headers={"User-Agent": self._user_agent,
                             "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                tag = str(data.get("tag_name") or "")
                url = str(data.get("html_url") or "")
                ok = True
            except Exception as exc:
                err = str(exc)
            self.finished.emit(ok, tag, url, err)
        threading.Thread(target=run, daemon=True).start()


def handle_release_result(parent, title: str, silent: bool, ok: bool,
                          tag: str, url: str, err: str) -> None:
    """Show the same update result dialogs in both apps."""
    if not ok:
        if not silent:
            QMessageBox.warning(parent, title, "Could not check for updates:\n%s" % err)
        return
    if parse_version(tag) > parse_version(qb.APP_VERSION):
        answer = QMessageBox.question(
            parent, title,
            "A new version is available: %s\n\nOpen the release page?" % tag,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes and url:
            webbrowser.open(url)
    elif not silent:
        QMessageBox.information(
            parent, title, "You have the latest version (v%s)." % qb.APP_VERSION)


def prepare_report(subject, description, contact, files, repo=None, edition="Full"):
    build_mode = "exe" if getattr(sys, "frozen", False) else "source"
    return qb.build_github_issue_url(
        subject, description, contact, files,
        app_version=qb.APP_VERSION,
        build_mode=build_mode,
        os_version=platform.platform(),
        edition=edition,
        repo=repo,
    )


def open_github_issue(subject, description, contact, files, repo=None, edition="Full"):
    """Copy the full report text, then open the pre-filled GitHub issue page."""
    url, full_body, truncated = prepare_report(
        subject, description, contact, files, repo=repo, edition=edition)
    clipboard = QGuiApplication.clipboard()
    if clipboard is not None:
        clipboard.setText(full_body)
    webbrowser.open(url)
    return url, full_body, truncated


def save_report_zip(path, subject, description, contact, files, repo=None,
                    edition="Full"):
    """Write report.txt (with the Edition line) and the attached files to a ZIP."""
    _url, full_body, _trunc = prepare_report(
        subject, description, contact, files, repo=repo, edition=edition)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("report.txt", full_body)
        for p in files or ():
            try:
                zf.write(p, os.path.join("files", os.path.basename(p)))
            except OSError:
                pass
    return path

# Changelog

All notable changes to MTA Model Forge are listed here. The same history is shown inside the
full app (Settings -> Update Patches).

## 2.0.0 (current release)

- **Sidebar studio:** wide left sidebar with app logo, section labels and icon + text items for
  Builder, Pack Builder, Resources, TXD Viewer and Handling, plus Report a Problem and Settings at
  the bottom.
- **Full PySide6 app + Lite app:** the main UI is rebuilt on PySide6 (Qt) with three window themes
  (Midnight, Slate, Obsidian), 10 accent colors, smooth motion, a custom title bar and MTA Wiki
  model thumbnails. A separate **Lite** app (`MTAModelForgeLite.exe`) ships the same model tools in
  a plain black window with tabs loaded only when opened; it uses less memory (about 15-20 MB less
  in tests).
- **Builder:** two columns with drop zone, removable file chips, searchable model picker,
  auto-match from the file name, warnings and inline 3D preview with a Textures tab. Options:
  Export as `.zip`, `cache="false"` (anti-rip), optional `.col` collision and Newmodels output.
  Native Windows drag and drop works without extra packages. The Lite Builder also shows a TXD
  texture count and size summary.
- **Pack Builder, Resources, TXD Viewer, Handling:** batch TXD / DFF pairs into one resource with
  one Lua table loop; open, edit, swap files and re-save an existing resource folder; texture list
  with thumbnails, format, size and large-texture warnings; `handling.cfg` line to stats and
  `handling.lua`. Generated `client.lua` checks load results and logs failures to debugscript.
  Post-save toast bar with Open Folder and copy buttons for the server start lines.
- **Report a Problem:** button in Settings opens the report page. Reports fill a public GitHub
  issue or save a ZIP with attached files, and every report has an `Edition: Full` or
  `Edition: Lite` line in `App Info`. The report repo can be changed in Settings. The full report
  text is copied to the clipboard when the issue opens.
- **Update check in both builds:** shared release checker in `qt_shared.py`; the Settings page in
  both apps reads GitHub Releases for the configured repo.
- **File names:** full exe is `MTAModelForge.exe`; Lite exe is `MTAModelForgeLite.exe`; specs are
  `MTAModelForge.spec` and `MTAModelForgeLite.spec`.
- **Shared UI helpers, tests and CI:** report open/ZIP, clipboard copy, update dialogs and repo
  defaults live in `qt_shared.py` and are used by both apps. Headless unit and smoke tests are in
  `tests/` and `.github/workflows/tests.yml` runs them on Windows.
- **Release package:** v2.0.0 release notes with SHA256 checksums and an unsigned-exe/SmartScreen
  note; both one-file exes attached to the GitHub Release.

## 1.0.3

- Renamed the app to MTA Model Forge.
- New dark custom title bar, smoother Settings pop-up with blurred backdrop, scroll and close
  fixes.
- Rewritten README for search, for other developers and for AI assistants.

## 1.0.2

- Added MTA-style vehicle color support to the 3D preview, color panel and palette.
- Icons across the UI; update check and credits moved into Settings.
- Update patches viewer.

## 1.0.1

- Refreshed UI: cards, buttons and layout.
- Improved model list selection and preview spacing.

## 1.0.0

- First release of Model Mod Builder: TXD + DFF to a ready MTA:SA resource with a 3D preview of
  the DFF on demand and settings for author name and output folder.

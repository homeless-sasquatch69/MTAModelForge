# MTA Model Forge v2.0.0 — Release Notes

This is the first public v2 release and the final feature release of MTA Model Forge. Future
releases are small bug-fix patches.

## What's new

- **Sidebar studio:** wide left sidebar with Builder, Pack Builder, Resources, TXD Viewer and
  Handling, plus Report a Problem and Settings at the bottom.
- **Full PySide6 app + Lite app:** the main UI is rebuilt on PySide6 (Qt) with three window themes
  (Midnight, Slate, Obsidian), 10 accent colors, smooth motion, a custom title bar and MTA Wiki
  thumbnails. A separate **Lite** app ships the same model tools in a plain black window (normal
  title bar, no themes, no animations, no icons, no thumbnails, tabs built only when opened) and
  uses less memory.
- **Builder:** two columns with drop zone, removable file chips, searchable model picker,
  auto-match from the file name, warnings and inline 3D preview with a Textures tab. Options:
  Export as `.zip`, `cache="false"` (anti-rip), optional `.col` collision and Newmodels output.
  The Lite Builder also shows a TXD texture count and size summary.
- **Pack Builder, Resources, TXD Viewer, Handling:** batch TXD / DFF pairs into one resource with
  one Lua table loop; open, edit, swap files and re-save an existing resource folder; texture list
  with thumbnails, format, size and large-texture warnings; `handling.cfg` line to stats and
  `handling.lua`. DFF auto-repair only patches the copied output file, never the source.
- **Report a Problem from inside the app:** a new **Report a Problem** button in Settings (both
  builds) opens the report page. Fill a subject, description, optional name/contact and attach
  files, then click **Open GitHub Issue** to open a pre-filled public issue in your browser, or
  **Save ZIP**. The full report text is copied to the clipboard. Every report includes an
  `Edition: Full` or `Edition: Lite` line, so both builds report to the same repository and are
  easy to tell apart. The report repo can be changed in Settings.
- **Update check in both builds:** Settings -> Update check works in the full and Lite apps and
  reads GitHub Releases for the configured repo.
- **Shared helpers, tests and CI:** report and update-check UI code lives in `qt_shared.py`.
  Headless tests are in `tests/` and `.github/workflows/tests.yml` runs them on Windows.
- **Smaller Qt dependency:** `requirements-qt.txt` uses PySide6-Essentials only.

## Downloads

| File | Build | Size |
|---|---|---|
| `MTAModelForge.exe` | Full app | about 27.9 MB |
| `MTAModelForgeLite.exe` | Lite app | about 26.2 MB |

Both are one-file Windows programs. There is no installer and no extra DLL folder. Move the exe
anywhere and run it. Settings are stored in `%APPDATA%\MTAModelForge\settings.json`; old
`settings.json` values are kept.

## Windows warning and SHA256 checksums

The exes are unsigned PyInstaller builds, so Windows SmartScreen may show **"Windows protected
your PC"**. Click **More info** -> **Run anyway**, or build the exe yourself from source. Check the
download hash in PowerShell with:

```powershell
Get-FileHash .\MTAModelForge.exe -Algorithm SHA256
Get-FileHash .\MTAModelForgeLite.exe -Algorithm SHA256
```

SHA256 checksums for v2.0.0:

```text
4f068a1dec52c55ac411040a7a5dd6a1bea289d37bced2046c6c1d6f674cddfe  MTAModelForge.exe
7bac257f234e699e369a6966c1954b31bb40f9e2d16980a7c240354d8fb4247e  MTAModelForgeLite.exe
```

## How to report a problem

1. Open **Settings** -> **Report a Problem** (full app: bottom of the sidebar or the Settings card;
   Lite app: Settings tab).
2. Write what happened and attach files if needed.
3. Click **Open GitHub Issue** and press **Submit new issue** in the browser (GitHub needs your
   own login), or click **Save ZIP**.

Reports from this build carry `- App version: 2.0.0` and `- Edition: Full` or `- Edition: Lite` in
the `App Info` block.

## Credits

- **Tabler Icons** — MIT License. Thanks to the Tabler project. https://tabler.io/icons
- **MTA Wiki thumbnails** — vehicle, weapon and skin images come from the Multi Theft Auto Wiki
  and its contributors: https://wiki.multitheftauto.com/
- **PySide6 / Qt for Python** — built with PySide6-Essentials (QtCore, QtGui, QtWidgets).
- **Freebuff AI** (real GitHub org: CodebuffAI) — collaborator.
- **AI-generated note** — This whole app was made by an AI (maintained as MTA Model Forge).

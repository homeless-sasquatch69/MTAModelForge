# MTA Model Forge

**Turn a TXD texture and a DFF model into a ready-to-run MTA:SA resource in a few clicks.**
MTA Model Forge (Multi Theft Auto Model Forge) is a free, open desktop app for Windows that builds
MTA:SA model replacement resources (vehicles, peds, weapons, custom model IDs) from GTA:San Andreas
`.txd` and `.dff` files. It also shows a fast 3D preview of the DFF before you save.

Keywords: MTA model builder, MTA:SA mod creator, TXD DFF to MTA resource, GTA San Andreas model
replacement tool, MTA vehicle mod maker, engineLoadTXD engineImportTXD engineLoadDFF
engineReplaceModel generator, DFF preview, TXD DFF resource generator, Model Mod Builder (old name).

| | |
|---|---|
| Platform | Windows 10 / 11 (Python 3.10+ and PySide6) |
| Version | 2.0.0 |
| License | See [LICENSE.txt](LICENSE.txt) |
| Repo | https://github.com/homeless-sasquatch69/MTAModelForge |

> **Note: this whole app was made by an AI.**

## New: report a problem to us, the developer

You can now report a bug or ask for a feature from inside the app.
Open **Settings** and click the new **Report a Problem** button (both builds).
It opens the Report a Problem page:

1. Write a subject and a description. Add your name or contact if you want a reply.
2. Attach files if they help (logs, screenshots, model files).
3. Click **Open GitHub Issue**. The app opens a pre-filled public GitHub issue in your browser;
   press **Submit new issue** there to send it to the developer. The app cannot post the issue
   for you because GitHub needs your own login. You can also **Save ZIP** and send the report
   file directly.

Every report has an **Edition** line in `App Info`: `- Edition: Full` from the full app and
`- Edition: Lite` from the Lite app. Both builds live in the same repository, and this line
shows which build sent the report.

![Report a Problem demo: open Settings, click Report a Problem, fill the form and click Open GitHub Issue](screenshots/report-demo.gif)

## Two builds from one code base

- **Full app** — `app_qt.py` (`MTAModelForgeQt.exe`). Frameless window, sidebar with icons, three
  themes, 10 accent colors, animated page changes and toggles, model thumbnails, settings pop-up
  look, toast bar and changelog. This is the main app.
- **Lite app** — `app_qt_lite.py` (`MTAModelForgeLite.exe`). Same model tools in a plain black
  window: normal title bar, one flat color, no themes, no animations, no icons and no model
  thumbnails. Tabs are built only when you open them, so it uses less memory (about 21 MB less).

Both apps share `qt_backend.py`, `dff_view.py`, `models_data.py`, `vehicles.py` and `peds_data.py`,
and they read the same `settings.json`. Output files (`meta.xml`, `client.lua`, `.txd`, `.dff`)
are the same.

## Tools (both builds)

- **Builder** — pick or drop TXD, DFF and optional COL files. Searchable model list (vehicles, peds,
  weapons, custom IDs), auto-match from the file name, file/mismatch warnings, inline 3D preview
  (drag to rotate, wheel to zoom; drag preview uses fewer triangles), mod name, options: export as
  `.zip`, `cache="false"`, `.col` collision, standard replace or Newmodels (`engineRequestModel`).
  Save writes `meta.xml`, `client.lua` and the model files.
- **Pack Builder** — many TXD / DFF pairs grouped by file name into one resource with one
  `client.lua` table loop. Rows have an enable box, model ID, name, warnings and Remove.
- **Resources** — open an existing resource folder, view its models, swap TXD / DFF / COL files,
  change model IDs, add or remove entries, save back to the folder.
- **TXD Viewer** — texture list with thumbnails, size, format (DXT1 / DXT3 / DXT5 or uncompressed)
  and a warning for textures over 1024 px.
- **Handling** — paste a `handling.cfg` line, read the stats, copy the generated `handling.lua`.
- **Report a Problem** — fills a GitHub issue in your browser (title and body), or saves the report
  as a ZIP. Files can be attached; drag them into the GitHub issue box. Reports include an
  `Edition: Full` or `Edition: Lite` line, so both builds can tell apart in the same repository.
- **Settings** — author name, output folder, open folder after save, update check from GitHub,
  and a Report a Problem button. The full app also has themes, accent colors, changelog.

## Run from source

```
pip install -r requirements-qt.txt
python app_qt.py        # full app
python app_qt_lite.py   # lite app
```

`requirements-qt.txt` uses PySide6-Essentials (QtCore, QtGui, QtWidgets) and PyInstaller. It does
not need the PySide6 Addons package.

## Build the one-file exes

```
python -m PyInstaller --clean --noconfirm ModelModForgeQt.spec
python -m PyInstaller --clean --noconfirm ModelModForgeQtLite.spec
```

The exes go to `dist/`. Both specs exclude unused Qt modules and binaries (WebEngine, QML, network,
PDF, software OpenGL, media codecs) and use UPX compression when UPX is on the PATH. Expected sizes:
about 28 MB (full) and 26 MB (lite).

## Screenshots

Full app:

![Full app Builder with model, 3D preview and stats](screenshots/screenshot-full-builder.png)

![Full app Settings with Update check and the new Report a Problem card](screenshots/screenshot-full-settings.png)

![Full app Report a Problem page with a filled test report and an attached log file](screenshots/screenshot-full-report.png)

Lite app (plain black build, less memory):

![Lite app tour: Builder, Pack Builder, Resources, TXD Viewer, Handling, Report a Problem and Settings](screenshots/lite-demo.gif)

![Lite app Builder with model and 3D preview](screenshots/screenshot-lite-builder.png)

![Lite app Report a Problem page with a filled test report](screenshots/screenshot-lite-report.png)

![Lite app Settings with Update check and the Report a Problem button](screenshots/screenshot-lite-settings.png)

## Files

| File | What it does |
|---|---|
| `app_qt.py` | Full PySide6 app |
| `app_qt_lite.py` | Lite PySide6 app |
| `qt_backend.py` | Shared logic: meta/lua output, resource save, pack/resource/TXD parsing, settings, report |
| `dff_view.py` | DFF reader, auto-repair and 3D preview renderer |
| `models_data.py`, `vehicles.py`, `peds_data.py` | Model lists (vehicles, peds, weapons) |
| `icons/`, `thumbs/` | Sidebar icons and model thumbnails (full app only) |
| `ModelModForgeQt.spec`, `ModelModForgeQtLite.spec` | PyInstaller specs |

## Credits

- Model thumbnails: MTA Wiki (wiki.multitheftauto.com). All credit goes to the MTA Wiki and its
  contributors.
- Icons: [Tabler Icons](https://tabler.io/icons) (MIT License).
- DFF auto-repair runs only on the copied output `.dff`, never on the source file.

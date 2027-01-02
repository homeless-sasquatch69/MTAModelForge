# MTA Model Forge

**Turn a TXD texture and a DFF model into a ready-to-run MTA:SA resource in a few clicks.**
MTA Model Forge (Multi Theft Auto Model Forge) is a free, open desktop app for Windows. It takes a
GTA:San Andreas texture file (`.txd`) and a model file (`.dff`) and writes an MTA:SA resource
folder that you can drop into a server. It works for vehicles, peds, weapons and custom model IDs.
It also shows a fast 3D preview of the `.dff`, lists the textures in a `.txd`, edits existing
resources, batches many models into one pack, converts `handling.cfg` lines and lets users report
bugs from inside the app.

**v2.0.0 release notes:** [RELEASE_NOTES_v2.0.0.md](RELEASE_NOTES_v2.0.0.md) — what changed, the two
downloads, the Windows SmartScreen note, SHA256 checksums, and how to report a problem.

Keywords: MTA model builder, MTA:SA mod creator, TXD DFF to MTA resource, GTA San Andreas model
replacement tool, MTA vehicle mod maker, engineLoadTXD engineImportTXD engineLoadDFF
engineReplaceModel generator, DFF preview, TXD viewer, handling.cfg converter, Pack Builder,
newmodels engineRequestModel, lightweight lite version, portable Windows app, PySide6, Qt,
Model Mod Builder (old name), Model Mod Builder, Multi Theft Auto model forge.

| | |
|---|---|
| Platform | Windows 10 / 11 (Python 3.10+ and PySide6) |
| Version | 2.0.0 |
| License | See [LICENSE.txt](LICENSE.txt) |
| Repo | https://github.com/homeless-sasquatch69/MTAModelForge |
| Download | [GitHub Releases](https://github.com/homeless-sasquatch69/MTAModelForge/releases/latest) |
| Release notes | [RELEASE_NOTES_v2.0.0.md](RELEASE_NOTES_v2.0.0.md) |
| Changelog | [CHANGELOG.md](CHANGELOG.md) |

> **Note: this whole app was made by an AI.** See [Credits](#credits). Do not upload cracked MTA
> servers, commercial animations or paid content to your release page unless you have the right to do
> so.

## What MTA Model Forge does, in plain words

You have a GTA texture file (`.txd`) and a GTA model file (`.dff`) and you want them to work in an
MTA:SA server as a replacement model, vehicle, ped or weapon. Writing the resource folder by hand
takes a lot of small steps: the right `meta.xml`, the right `client.lua`, with the model ID and the
right load order (`engineImportTXD` before `engineReplaceModel`). Then you test and repeat.

MTA Model Forge does those steps once, with a point-and-click interface:

- You open or drop the `.txd` and `.dff` (and an optional `.col` collision file).
- You pick or search the model ID from a list of vehicles, peds, weapons and custom IDs, or let the
  app match it from the file name.
- You choose options such as export as `.zip`, `cache="false"` (anti-rip), optional `.col` collision,
  standard replace or Newmodels (`engineRequestModel`).
- You save the resource folder, which contains `meta.xml`, `client.lua`, the `.txd`, the `.dff` and
  the `.col` if you added it.
- The 3D preview shows the `.dff` on demand, and the TXD Viewer lists the textures with sizes and
  format.

The **full app** adds a sidebar studio feel with themes, accent colors, animations, model
thumbnails and a Settings page that can check for updates and open a bug report.

The **Lite app** has the same model tools in a plain black window with less memory use. It has no
themes, no animations, no icons and no thumbnails; tabs load only when you open them.

**Why this exists:** every MTA model mod needs the same files, with the right model IDs and the
right load order. People wrote those files by hand again and again. MTA Model Forge does that job
once, with a GUI, a model list, a 3D preview and safety checks. The
[For AI assistants and developers](#for-ai-assistants-and-developers) section lists the entry points
if you want to reuse or fork it.

## Download and run (no install needed)

Each release has two separate one-file Windows programs. Pick the one that fits your PC:

| File | Build | Size | Memory while open | Best for |
|---|---|---|---|---|
| `MTAModelForge.exe` | Full app | about 28 MB | about 107 MB | Normal use: sidebar, themes, colors, animations, model thumbnails |
| `MTAModelForgeLite.exe` | Lite app | about 26 MB | about 86 MB | Low-memory PCs: plain black window, same model tools, tabs load only when opened |

Both downloads start on their own and neither needs the other. They use the same version tag and
come from the same source folder: `app_qt.py` for the full app and `app_qt_lite.py` for the Lite
app.

1. Download the exe you want from [Releases](https://github.com/homeless-sasquatch69/MTAModelForge/releases/latest).
2. Run it. There is no installer and no extra DLL folder.
3. **Windows SmartScreen may warn you** because the exe is not code-signed. Click **More info** →
   **Run anyway**, or build the exe yourself from source. Check the SHA256 hash in the release notes
   with `Get-FileHash .\\MTAModelForge.exe -Algorithm SHA256` in PowerShell.

Both builds read and write the same `settings.json` and produce the same resource files, so you can
switch between them at any time.

## How to pick a download

- **Normal use:** pick `MTAModelForge.exe`. It has the sidebar, themes, accent colors, animations,
  model thumbnails, the update check and the Report a Problem button.
- **Low-memory PCs or a plain window:** pick `MTAModelForgeLite.exe`. It uses the same model tools
  in a plain black window with no themes, animations, icons or thumbnails, and about 15-20 MB less
  memory in tests.

Both exes start on their own and neither needs the other. They share the same release tag and come
from the same source folder. The full README has screenshots and the full file list.

## What happened (the story so far)

- **1.0.x** — Started as **Model Mod Builder**, a small Tkinter tool: pick a TXD and a DFF, pick the
  model ID, save an MTA resource folder. Later updates added a dark title bar, themes, preview
  colors, an update check and the name **MTA Model Forge**.
- **2.0.0 (this release)** — First public v2 release (the v2 work was tested in a private testing
  repo first). It is a full sidebar studio: 2-column Builder with inline 3D preview, Pack Builder,
  Resources editor, TXD Viewer, Handling converter, searchable model list and bundled MTA Wiki
  thumbnails. The UI runs on **PySide6 (Qt)** for smoother drawing and lower memory use, and a
  second **Lite** app ships the same tools in a plain black window for people who want less system
  load.
  - **Report a Problem** is built in: a button in Settings opens a report page that fills a GitHub
    issue or saves a ZIP. Every report carries an `Edition: Full` or `Edition: Lite` line, so
    reports from both builds in this one repository are easy to tell apart. The report repo can be
    changed in Settings.
  - The **full exe is named** `MTAModelForge.exe`; the Lite exe is `MTAModelForgeLite.exe`.
  - The full and Lite apps share the report and update-check code in `qt_shared.py`.
  - Automated headless tests (`tests/`) and a Windows CI workflow were added.
  - The Lite Builder shows a TXD texture count and size summary.
  - This release is the last planned major release. Future work is small patch releases for bugs
    reported by users.

## One app, two downloads from the same code base

This repository has one application with two Windows one-file programs. Both are built from the same
source folder and give the same model tools.

- **Full app** — `app_qt.py` builds the main app (`MTAModelForge.exe`). It is a frameless window
  with a dark title bar, a sidebar with icons and text, three themes (`Midnight`, `Slate`, `Obsidian`),
  10 accent colors, animated page changes, model thumbnails, an update check and a Report a Problem
  button in Settings. This is the app most people use.
- **Lite app** — `app_qt_lite.py` builds the Lite app (`MTAModelForgeLite.exe`). It has the same
  model tools in a plain black window: a normal title bar, one flat color, no themes, no animations,
  no icons and no thumbnails. Tabs load only when you open them, so it uses less memory
  (about 15-20 MB less in tests).

Both apps share the same core code: `qt_backend.py` (the model and file logic), `qt_shared.py`
(report and update-check helpers), `dff_view.py` (DFF reading and 3D preview), and the model data
files `models_data.py`, `vehicles.py` and `peds_data.py`. The full app adds `icons/` and `thumbs/`
(sidebar icons and MTA Wiki thumbnails); the Lite build uses only `icon.ico`.

## What the two downloads are for

- Download **`MTAModelForge.exe`** if you want the full experience: sidebar, themes, accent colors,
  animations, model thumbnails and the Settings page with update check and Report a Problem.
- Download **`MTAModelForgeLite.exe`** if you want the same tools in a lighter window: plain black,
  no themes, no animations, no icons, no thumbnails, faster startup and lower memory.

Both exes are about the same size. The Lite app is not a separate application; it is the same
`MTA Model Forge` in a leaner window. You can switch between them at any time.

## Tools (both builds)

- **Builder** — pick or drop TXD, DFF and optional COL files. Searchable model list (vehicles, peds,
  weapons, custom IDs), auto-match from the file name, file/mismatch warnings (TXD/DFF names that do
  not match, TXD over 10 MB), inline 3D preview (drag to rotate, wheel to zoom; drag preview uses
  fewer triangles), mod name, options: export as `.zip`, `cache="false"`, `.col` collision, standard
  replace or Newmodels (`engineRequestModel`). **Save Resource** writes `meta.xml`, `client.lua` and
  the model files. The Lite Builder also shows a TXD texture count and size line.
- **Pack Builder** — many TXD / DFF pairs grouped by file name into one resource with one
  `client.lua` table loop. Rows have an enable box, model ID, name, warnings and Remove.
- **Resources** — open an existing resource folder, view its models, swap TXD / DFF / COL files,
  change model IDs, add or remove entries, save back to the folder.
- **TXD Viewer** — texture list with thumbnails, size, format (DXT1 / DXT3 / DXT5 or uncompressed)
  and a warning for textures over 1024 px.
- **Handling** — paste a `handling.cfg` line, read the stats, copy the generated `handling.lua`.
- **Report a Problem** — fills a public GitHub issue in your browser (title and body), or saves
  the report as a ZIP with attached files. See [Report a Problem](#report-a-problem).
- **Settings** — author name, output folder, open folder after save, update check from GitHub,
  report repo, and a Report a Problem button. The full app also has themes, accent colors and the
  changelog.

## Report a Problem

Found a bug or want to ask for a feature? Open **Settings** and click **Report a Problem** (both
builds). It opens the Report a Problem page:

1. Write a subject and a description. Add your name or contact if you want a reply.
2. Attach files if they help (logs, screenshots, model files; each file up to 25 MB).
3. Click **Open GitHub Issue**. The app copies the full report text to the clipboard and opens a
   pre-filled public GitHub issue in your browser. Press **Submit new issue** there to send it to
   the developer. The app cannot post the issue for you because GitHub needs your own login.
4. Or click **Save ZIP** to save `report.txt` and the files as a ZIP and send it another way.

Every report has an `Edition` line in `App Info`: `- Edition: Full` from the full app and
`- Edition: Lite` from the Lite app. Both builds live in the same repository and report to the same
issues page, so this line shows which build sent the report. The default report repo and update
repo are `homeless-sasquatch69/MTAModelForge`; you can change both in Settings if you use a fork.

![Report a Problem demo: open Settings, click Report a Problem, fill the form and click Open GitHub Issue](screenshots/report-demo.gif)

For the developer: users open a pre-filled issue on this repo. The issue body has the subject,
description, contact, app version, edition, build mode, OS and the list of attached file names. Ask
the user to drag the files into the issue box, or to attach the ZIP from **Save ZIP**. If the report
is too long for a browser URL, the app copies the full report text to the clipboard.

## What the app generates

For a saved resource named `my_car` you get:

```
my_car/
  meta.xml
  client.lua
  your.txd
  your.dff
```

With **Export as .zip** on, the app also writes `my_car.zip` next to the folder. With optional
`.col` collision on, the `.col` file is copied and loaded with `engineLoadCOL` / `engineReplaceCOL`.
With `cache="false"` on, the root tag becomes `<meta cache="false">`. With **Newmodels** mode, the
resource uses `engineRequestModel` to get a free model ID instead of replacing an existing model
(the target MTA server must have the `newmodels` resource running). Pack Builder writes the same
files for many models with one Lua table loop. DFF auto-repair only patches the copied output
`.dff`, never the user's source file.

`meta.xml` (example):

```xml
<meta>
    <info author="YourName" type="misc" name="My Car" version="1.0.0" />

    <script src="client.lua" type="client" />

    <file src="your.txd" />
    <file src="your.dff" />
</meta>
```

`client.lua` (example):

```lua
addEventHandler('onClientResourceStart', resourceRoot,
function()
    local modelID = 411

    local txd = engineLoadTXD('your.txd')
    if txd then
        engineImportTXD(txd, modelID)
    else
        outputDebugString('MTA Model Forge: failed to load TXD: your.txd', 1)
    end

    local dff = engineLoadDFF('your.dff', modelID)
    if dff then
        engineReplaceModel(dff, modelID)
    else
        outputDebugString('MTA Model Forge: failed to load DFF: your.dff', 1)
    end
end
)
```

If a file fails to load, the resource still starts and the message shows in MTA debugscript. The
app only uses standard MTA functions, so the output works on any MTA server that allows custom models
(check the server's `incompatibleResources` / anti-cheat settings if a mod is blocked). To use a
saved resource: copy its folder into your MTA server's `resources` folder, run
`start my_car` in the server console, and add `start my_car` to `mtaserver.conf` to start it on boot.

## Run from source

```
pip install -r requirements-qt.txt
python app_qt.py        # full app
python app_qt_lite.py   # lite app
```

`requirements-qt.txt` uses PySide6-Essentials (QtCore, QtGui, QtWidgets) and PyInstaller. It does
not need the PySide6 Addons package, so the first install is smaller.

## Build the one-file exes

```
python -m PyInstaller --clean --noconfirm MTAModelForge.spec
python -m PyInstaller --clean --noconfirm MTAModelForgeLite.spec
```

The exes go to `dist/MTAModelForge.exe` (full) and `dist/MTAModelForgeLite.exe` (lite). Both specs
exclude unused Qt modules and binaries (WebEngine, QML, network, PDF, software OpenGL, media
codecs) and use UPX compression when UPX is on the PATH. Expected sizes: about 28 MB (full) and
about 26 MB (lite).

## Run tests

```
pip install "PySide6-Essentials>=6.6"
python -m unittest discover -s tests -v
```

The tests are headless (Qt offscreen platform) and cover output files, report URL/body/edition,
settings, pack/resource parsing, handling, the shared report helpers, and smoke flows for both
apps. `.github/workflows/tests.yml` runs the compile check and these tests on Windows for every
push and pull request.

## Settings

Settings are stored in `settings.json`:

- Next to the source files when you run from source.
- In `%APPDATA%\MTAModelForge\settings.json` for the one-file exes (the old `settings.json` values
  are kept).

| Key | Default | Meaning |
|---|---|---|
| `author` | `""` | Author name written into `meta.xml` |
| `output_dir` | `""` | Folder where resource folders are saved |
| `open_after_save` | `true` | Open the output folder after saving |
| `update_repo` | `homeless-sasquatch69/MTAModelForge` | `owner/name` for the optional GitHub update check |
| `report_repo` | `homeless-sasquatch69/MTAModelForge` | `owner/name` where Report a Problem opens issues |
| `check_updates_on_start` | `false` | Check GitHub for a new release on start |
| `theme` | `Midnight` | Full app window theme (`Midnight`, `Slate` or `Obsidian`) |
| `accent` | `#3b82f6` | Full app accent color (one of the 10 presets) |

## Screenshots

Full app:

![Full app Builder with model, 3D preview and stats](screenshots/screenshot-full-builder.png)

![Full app Settings with Update check, report repo and the new Report a Problem card](screenshots/screenshot-full-settings.png)

![Full app Report a Problem page with a filled test report and an attached log file](screenshots/screenshot-full-report.png)

Lite app (plain black build, less memory):

![Lite app tour: Builder, Pack Builder, Resources, TXD Viewer, Handling, Report a Problem and Settings](screenshots/lite-demo.gif)

![Lite app Builder with model, 3D preview and TXD summary](screenshots/screenshot-lite-builder.png)

![Lite app Report a Problem page with a filled test report](screenshots/screenshot-lite-report.png)

![Lite app Settings with Update check, report repo and the Report a Problem button](screenshots/screenshot-lite-settings.png)

## Package files for v2.0.0

Each GitHub release ships three files:

| File | What it is |
|---|---|
| `MTAModelForge.exe` | Full app (sidebar, themes, animations, thumbnails, Settings, Report a Problem) |
| `MTAModelForgeLite.exe` | Lite app (same tools, plain black window, no themes/animations/icons/thumbnails) |
| `RELEASE_NOTES_v2.0.0.md` | Release notes: what changed, downloads, SmartScreen note, SHA256 checksums, report instructions |

Both exes are unsigned PyInstaller builds. Windows SmartScreen may show **"Windows protected your
PC"**. Click **More info** → **Run anyway**, or build the exe yourself from source. Check the hash
in PowerShell with:

```powershell
Get-FileHash .\MTAModelForge.exe -Algorithm SHA256
Get-FileHash .\MTAModelForgeLite.exe -Algorithm SHA256
```

SHA256 checksums for v2.0.0:

```text
4f068a1dec52c55ac411040a7a5dd6a1bea289d37bced2046c6c1d6f674cddfe  MTAModelForge.exe
7bac257f234e699e369a6966c1954b31bb40f9e2d16980a7c240354d8fb4247e  MTAModelForgeLite.exe
```

There is no installer and no extra DLL folder. Move the exe anywhere and run it. Settings are stored
in `%APPDATA%\MTAModelForge\settings.json`; the old `settings.json` values from ModelModBuilder are
kept.

## Files in this repository

| File | What it does |
|---|---|
| `app_qt.py` | Full PySide6 app |
| `app_qt_lite.py` | Lite PySide6 app |
| `qt_backend.py` | Pure logic: meta/lua output, resource save, pack/resource/TXD parsing, handling, settings, report URL/body |
| `qt_shared.py` | Qt helpers shared by both apps: release checker, update dialogs, report open/ZIP |
| `dff_view.py` | DFF reader, auto-repair and 3D preview renderer |
| `models_data.py`, `vehicles.py`, `peds_data.py` | Model lists (vehicles, peds, weapons) |
| `icons/`, `thumbs/` | Sidebar icons and model thumbnails (full app only) |
| `MTAModelForge.spec`, `MTAModelForgeLite.spec` | PyInstaller specs |
| `requirements-qt.txt` | Python packages needed to run and build |
| `tests/` | Headless unit and smoke tests |
| `.github/workflows/tests.yml` | Windows CI: compile check and tests |
| `CHANGELOG.md`, `RELEASE_NOTES_v2.0.0.md` | Version history and release notes with checksums |
| `screenshots/` | README GIFs and screenshots |
| `LICENSE.txt` | License for this project |

## For AI assistants and developers

This section gives the facts you need to change, reuse or fork the app without guessing.

- **Entry points:** `app_qt.py` (class `MainWindow`, `main()`), `app_qt_lite.py` (class
  `LiteWindow`, `main()`), backend `qt_backend.py`, shared Qt helpers `qt_shared.py`.
- **App name and version:** `APP_TITLE = "MTA Model Forge"` and `APP_VERSION = "2.0.0"` in
  `qt_backend.py`. The Lite window uses `APP_TITLE = "MTA Model Forge Lite"`.
- **Resource generation:** `create_resource()`, `render_meta_xml()`, `render_client_lua()`,
  `zip_resource()` in `qt_backend.py`; batch versions are `render_pack_meta()`, `render_pack_lua()`,
  `save_pack()`. Pack Builder and Builder call the same backend, so the Lite and full apps write
  identical output.
- **Existing resource reading:** `parse_resource(folder)` in `qt_backend.py` returns `author`,
  `name`, `cache`, `folder` and `entries` (`id`, `txd`, `dff`, `col` and `*_path` keys). It rejects
  Newmodels resources with a clear message.
- **TXD parsing and decoding:** `parse_txd(path)` returns texture dicts; `decode_texture_rgba(tex)`
  decodes DXT1/DXT3/DXT5 and uncompressed textures to RGBA bytes (pure Python, no Pillow).
- **3D renderer:** `dff_view.py` — `parse_dff(path)` returns a mesh dict (`size`, `tri_count`,
  `vert_count`, `geometry_count`, ...). The PySide6 preview (`PreviewWidget` in `app_qt.py`,
  `Preview` in `app_qt_lite.py`) renders the mesh with `QPainter`; `dff_view.repair_dff(path)` only
  fixes the copied output DFF.
- **Report flow:** `build_github_issue_url()` in `qt_backend.py` builds the title/body with the
  `- Edition: Full|Lite` line and `- App version:` line, and encodes the GitHub new-issue URL for
  the chosen repo (`repo` argument, default `homeless-sasquatch69/MTAModelForge`). `qt_shared.py`
  has `prepare_report()`, `open_github_issue()` (copies full body to the clipboard, opens browser),
  `save_report_zip()` and `default_repo()`. Both `ReportPage` (full) and `ReportTab` (Lite) use
  these helpers, so change report behavior in one place.
- **Update check:** `ReleaseChecker` and `handle_release_result()` live in `qt_shared.py`; both
  windows call `self._checker.check(qs.default_repo(self.settings, "update_repo"))`. The checker
  reads `GET /repos/<repo>/releases/latest` and compares the tag with `parse_version(APP_VERSION)`.
- **Settings:** class `Settings` in `qt_backend.py`; keys and defaults are in `Settings.DEFAULTS`.
  Source runs use `settings.json` next to the code; frozen builds use
  `%APPDATA%\MTAModelForge\settings.json`.
- **UI structure:** full app = `MainWindow` with a `TitleBar`, sidebar `_nav_buttons` and lazy
  `_pages` (`builder`, `pack`, `resources`, `txd`, `handling`, `report`, `settings`); Lite app =
  `LiteWindow` with a `QTabWidget` and lazy `_tabs` in `_order` order. Shared report/update code is
  in `qt_shared.py`; everything else in the UI files is presentation and per-build behavior.
- **Full app styling and motion:** `THEME_PRESETS`, `ACCENT_PRESETS` and `ThemeManager` in
  `qt_backend.py` / `app_qt.py`; QSS is built from palette keys (`BG`, `PANEL`, `ACCENT`, `TEXT`,
  ...). Lite uses the fixed `LITE_QSS` in `app_qt_lite.py` (no themes, no accent colors).
- **Changelog:** `CHANGELOG` list at the top of `qt_backend.py` (shown in full Settings → Update
  Patches). Put a new version entry first. Keep `CHANGELOG.md` in sync.
- **Icons and thumbnails:** `icons/*.png` (Tabler Icons, MIT) and `thumbs/s*.jpg` / `v*.png` from
  the MTA Wiki. The full spec bundles both folders; the Lite spec bundles only `icon.ico`.
- **Tests:** `python -m unittest discover -s tests -v` with `QT_QPA_PLATFORM=offscreen`; tests add
  the repo root to `sys.path` and pass a temporary `Settings(path)` so they never touch the real
  settings file.
- **Rebuild after edits:** `python -m PyInstaller --clean --noconfirm MTAModelForge.spec` and
  `python -m PyInstaller --clean --noconfirm MTAModelForgeLite.spec`. Quick syntax check:
  `python -m py_compile app_qt.py app_qt_lite.py qt_backend.py qt_shared.py dff_view.py`.

## How to tell the downloads apart

- The full exe is named `MTAModelForge.exe` and the Lite exe is `MTAModelForgeLite.exe`.
- The full app window has a dark custom title bar, a sidebar with icons and text, three themes, 10
  accent colors, animations and MTA Wiki thumbnails.
- The Lite app window is plain black, with a normal title bar, one flat color, no themes, no
  animations, no icons and no thumbnails.
- Both apps show `MTA Model Forge - v2.0.0` / `MTA Model Forge Lite - v2.0.0` on the title bar,
  and both write `Edition: Full` or `Edition: Lite` into any bug report.
- Both apps read and write the same `settings.json` and produce the same resource files.

## Updates and releases

The app checks GitHub Releases of `homeless-sasquatch69/MTAModelForge` when
`check_updates_on_start` is on, or when the user clicks **Check now** in Settings. To publish a
version: bump `APP_VERSION` in `qt_backend.py`, update `CHANGELOG` and `CHANGELOG.md`, run the
tests, rebuild both exes, compute SHA256 hashes, write `RELEASE_NOTES_vX.Y.Z.md` with the hashes
and the unsigned-exe warning, tag the commit (`vX.Y.Z`), push to `main`, and create a GitHub
Release with the tag, notes and both exes attached. v2.0.0 is the current release; future releases
are small bug-fix patches.

## A note from the developer

v2.0.0 is the last planned major release of MTA Model Forge. The app jumped from 1.3 to 2.0 with a
completely new GUI built from the ground up, so this version is enough for now. It will not get any
major updates from here on. Small patch updates will happen only if something needs to be fixed.

If you find a bug or have a new idea, you can report it in two ways:

- **In the app:** open **Settings** → **Report a Problem** (both builds). It opens a pre-filled
  GitHub issue in your browser, or saves a ZIP. Every report has an `Edition: Full` or `Edition: Lite`
  line so I can tell which build sent it.
- **On Discord:** contact me there if you want a faster or more casual message.

When a report comes in, I — the developer — will read it and type out the fix or the reply. If a
report is clear and there is a real bug to fix, a small patch release may follow.

Thank you for using MTA Model Forge.

## FAQ and troubleshooting

- **Windows says "Windows protected your PC" when I run the exe.** The exe is unsigned (PyInstaller
  build). Click **More info** → **Run anyway**, or build it yourself from source. Compare the SHA256
  hash with the release notes to check the download.
- **The 3D preview does not show a model.** Some DFF files use native or compressed formats that
  the renderer does not read. The app says so in the preview and you can still save the resource.
- **My resource does not load in MTA.** Copy the resource folder into the server's `resources`
  folder, run `start <resource>` in the server console, and check `meta.xml` file names. For
  Newmodels mode the server needs the `newmodels` resource running. Large TXDs (over 10 MB) can be
  slow or fail to load; the Builder warns about them.
- **The report did not send.** The app opens a pre-filled GitHub issue in your browser; press
  **Submit new issue** there (GitHub needs your login). If a browser is not open, the app copied the
  full report text to the clipboard. Attach files listed in the issue by dragging them into the
  issue box, or use **Save ZIP** instead.
- **Where are my settings?** `%APPDATA%\MTAModelForge\settings.json` for the exes, `settings.json`
  next to the code for source runs. The old `settings.json` values are copied once on first run.
- **Do the full and Lite apps share settings?** Yes: author, output folder, repos and update
  options are shared. Theme and accent keys are used only by the full app.
- **Can I use this for other games?** The output targets MTA:SA. The DFF renderer and TXD parser
  can be reused separately.
- **Can I get help?** Open **Report a Problem** in the app, or open an issue on GitHub.

## Contributing

Fork the repo, make your change, run the headless tests and the compile check, and open a pull
request with a short description and a screenshot for UI changes. Bug reports and ideas are welcome
in GitHub Issues (use Report a Problem inside the app for the fastest report).

## Credits

- Model thumbnails (vehicles, weapons and skins): [MTA Wiki](https://wiki.multitheftauto.com/).
  All credit goes to the MTA Wiki and its contributors.
- UI icons: [Tabler Icons](https://tabler.io/icons), MIT License. Thanks to the Tabler project.
- Built with Python and [PySide6](https://doc.qt.io/qtforpython-6/) (Qt for Python, LGPLv3).
- Freebuff AI (real GitHub org: [CodebuffAI](https://github.com/CodebuffAI)) — collaborator.
- This whole app was made by an AI (maintained as MTA Model Forge).

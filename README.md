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
| Platform | Windows 10 / 11 (Python 3.14 + tkinter) |
| Version | 2.0.0 |
| License | See [LICENSE.txt](LICENSE.txt) |
| Repo | https://github.com/homeless-sasquatch69/MTAModelForge |
| Old repo name | `VehicleModBuilder` (GitHub redirects the old links) |
| Download | Build the standalone `.exe` (see [Build](#build-from-source)) or run from source |

> **Note: this whole app was made by an AI.**

## Why this exists

Every MTA model mod needs the same files: `meta.xml`, `client.lua`, the `.txd` and the `.dff`,
with the right model ID and the right load order (`engineImportTXD` before `engineReplaceModel`).
People write those files by hand again and again, or write a new helper script for the same job.
MTA Model Forge does that job once, with a GUI, a model list (vehicles, peds, weapons, custom IDs),
a 3D preview, and a settings page. If you want to build a similar tool, reuse or fork this project
instead of starting from zero. The [For AI assistants and developers](#for-ai-assistants-and-developers)
section lists the entry points.

## Sidebar layout (v2.0.0)

The app has a slim left icon sidebar. Click an icon to switch the workspace. Each view is a
separate frame, so your window size never jumps between views.

| Icon | View | What it does |
|---|---|---|
| Clipboard | **Builder** | TXD + DFF to one MTA resource. Drop zone, file chips, model picker, inline 3D preview, Save Resource |
| Save | **Pack Builder** | Batch mode: many TXD / DFF pairs into one resource with one `meta.xml` and one Lua table loop |
| History | **Resources** | Open an existing resource folder, swap files, change model IDs, add or remove entries, save |
| Eye | **TXD Viewer** | Texture list with thumbnails, resolution, format (DXT1 / DXT3 / DXT5 or uncompressed) and size |
| Refresh | **Handling** | Paste a `handling.cfg` line, read the stats, copy the generated `handling.lua` |
| Gear (bottom) | **Settings** | Opens the blurred slide-over pop-up: author, output folder, update check, app color, changelog |

## Features

- **Sidebar views** — slim left rail with Builder, Pack Builder, Resources, TXD Viewer and Handling,
  plus Settings pinned at the bottom.
- **Pack Builder (batch)** — add many TXD / DFF pairs, they group by file name. The queue shows
  model ID, TXD / DFF status, warnings and Remove. Build Pack writes one resource with one
  `meta.xml` and one `client.lua` (Lua table loop).
- **Resources (edit existing)** — open an existing MTA resource folder, see its models, swap TXD /
  DFF / COL files, change model IDs, add or remove entries, and save back to the folder.
- **TXD Viewer** — lists every texture in a TXD with thumbnail, name, size, compression
  (DXT1 / DXT3 / DXT5 or uncompressed) and file size. Textures over 1024 px get a warning badge.
- **Handling converter** — paste a `handling.cfg` line to see readable stats (mass, drag, max
  speed, drive type, gears, and more) and a live `handling.lua` preview with a Copy button.
- **TXD + DFF to MTA resource** — writes `meta.xml`, `client.lua`, the `.txd` and the `.dff` into a
  ready resource folder.
- **2-column Builder** — left: drop zone, file chips, model picker, details and options. Right:
  inline 3D preview with a Textures tab, mesh stats, Save Resource and Open Resources Folder.
- **Drag and drop** — drop `.txd`, `.dff` and optional `.col` files on the drop zone. Needs the
  optional `tkinterdnd2` package; without it, the **Browse files** button still works.
- **Auto-match** — a file name like `buffalo.dff` pre-selects the matching model ID and fills in the
  model name. Mismatched TXD/DFF names and TXDs over 10 MB show a warning.
- **Options** — export as `.zip`, `cache="false"` in `meta.xml`, optional `.col` collision, and
  output mode: standard replace or Newmodels (`engineRequestModel`).
- **Post-save toast** — after saving, a bottom bar shows the resource name with Open Folder and
  copy buttons for `start <name>` and the `mtaserver.conf` line.
- **Model picker** — searchable lists of GTA:SA vehicles, peds and weapons, plus any custom model ID.
- **3D preview** — embedded in the Builder. Drag to rotate, wheel to zoom. Shows the shape and mesh
  info (triangles, vertices, parts, size).
- **Settings pop-up** — opens inside the app with a smooth slide animation; the main page stays
  visible and blurred behind it. Scroll with the mouse wheel. The "made by an AI" note sits at the
  bottom of the settings content.
- **App color presets** — 10 circular accent color swatches; the whole UI follows the choice.
- **Update patches viewer** — read the changelog inside Settings.
- **Custom title bar** — dark window bar with minimize, maximize and close buttons. Resize from any
  window edge, drag the bar to move, double-click it to maximize.
- **Real UI icons** — [Tabler Icons](https://tabler.io/icons) (MIT).
- **Remembers your setup** — author name, output folder and accent color are saved once.

## Screenshots

![MTA Model Forge v2.0.0 Builder with sidebar and inline 3D preview](screenshots/screenshot-1.png)

![Settings pop-up with blurred background and the visible Update check card](screenshots/screenshot-2.png)

![TXD Viewer with texture thumbnails](screenshots/screenshot-3.png)

![Handling converter with parsed stats and handling.lua preview](screenshots/screenshot-4.png)

## Run the app

1. Run `MTAModelForge.exe` (standalone) or `Run MTAModelForge.bat` (from source, needs Python 3).
2. In the Builder, drop `.txd`, `.dff` (and optional `.col`) files on the drop zone or click
   **Browse files**.
3. Pick the model to replace (or choose **Custom ID** and type an ID). A matching file name
   auto-selects the model. Type the real model name.
4. Open **Settings** (gear icon at the bottom of the sidebar) once: set your author name, output
   folder, update check and app color.
5. Pick options if you need them (`.zip`, `cache="false"`, `.col` collision, Newmodels).
6. Click **Save Resource**. Type a resource name (letters, numbers, `_`, `-`).
7. The resource folder is saved in your output folder. Use the toast bar to open the folder or copy
   the server start line. Copy the folder into your MTA server's `resources` folder and start it
   from the server console.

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
resource uses `engineRequestModel` to get a free model ID instead of replacing an existing model.
Pack Builder writes the same files for many models with one Lua table loop.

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

If a file fails to load, the resource still starts and the message shows in MTA debugscript.

The app only uses standard MTA functions, so the output works on any MTA server that allows custom
models (check the server's `incompatibleResources` / anti-cheat settings if a mod is blocked).

## Settings

Settings are stored in `settings.json`:

- Next to `app.py` when you run from source.
- In `%APPDATA%\MTAModelForge\settings.json` for the installed `.exe` (settings from the old
  `ModelModBuilder` folder are copied once on first run).

| Key | Default | Meaning |
|---|---|---|
| `author` | `""` | Author name written into `meta.xml` |
| `output_dir` | `""` | Folder where resource folders are saved |
| `open_after_save` | `true` | Open the output folder after saving |
| `update_repo` | `homeless-sasquatch69/MTAModelForge` | `owner/name` for the optional GitHub update check |
| `check_updates_on_start` | `false` | Check GitHub for a new release on start |
| `accent` | `#3b82f6` | App accent color (one of the 10 presets) |

## Build from source

Needs Python 3.14 and the packages in `requirements.txt`: `pillow`, `pyinstaller` (and Inno Setup 6 for the installer).
`requirements.txt` has `tkinterdnd2` commented out; install it (`pip install tkinterdnd2`) if you
want native drag and drop. Without it the **Browse files** buttons still work.

```
pip install -r requirements.txt
python make_icon.py
python -m PyInstaller --clean --noconfirm MTAModelForge.spec
```

The standalone app is `dist/MTAModelForge.exe`.

Build the installer (Inno Setup 6):

```
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
```

The installer is `dist/MTAModelForge-Setup-<version>.exe`.

## Project structure

| File | Purpose |
|---|---|
| `app.py` | Main app: sidebar, Builder, inline preview, custom title bar, settings pop-up, save logic, update check |
| `pack_builder.py` | Pack Builder view and pack `meta.xml` / `client.lua` generation |
| `resource_editor.py` | Resources view: read and save an existing resource folder |
| `txd_view.py` | TXD Viewer: TXD parser, DXT1/3/5 and 32-bit texture decode, thumbnails |
| `handling_conv.py` | Handling view: `handling.cfg` line parser and `handling.lua` builder |
| `dff_view.py` | DFF parser and software 3D renderer (`parse_dff`, `render_png`) using Pillow |
| `models_data.py` | Model categories and IDs |
| `vehicles.py`, `peds_data.py` | Vehicle, ped, weapon name lists |
| `icons/` | 18×18 white PNG icons from Tabler Icons (MIT) |
| `make_icon.py`, `icon.ico`, `icon.png` | App icon generator and files |
| `MTAModelForge.spec` | PyInstaller build file (bundles `icons/`, `thumbs/` and `icon.ico`) |
| `installer.iss` | Inno Setup installer script |
| `version_info.txt` | Windows `.exe` version info |
| `requirements.txt` | Python packages needed to run and build (`pillow`, `pyinstaller`; optional `tkinterdnd2`) |
| `Run MTAModelForge.bat` | Start from source with a console window |
| `MTA Model Forge.bat` | Start from source without a console window |
| `screenshots/` | README screenshots (PNG) |

## For AI assistants and developers

This section gives the facts you need to change the app without guessing.

- **Entry point:** `app.py`, class `BuilderApp(root, settings=None)`, function `main()`.
- **App name and version:** `APP_TITLE = "MTA Model Forge"`, `APP_VERSION = "2.0.0"` in `app.py`.
- **Resource generation:** `create_resource()`, `render_meta_xml()`, `render_client_lua()`, `zip_resource()`
  in `app.py`; pack versions in `pack_builder.py` (`render_pack_meta`, `render_pack_lua`, `save_pack`).
- **Views:** `BuilderApp._build_ui()` creates the sidebar and five views (`builder`, `pack`,
  `resources`, `txd`, `handling`). Builder code is in `app.py`; the other views are in
  `pack_builder.py`, `resource_editor.py`, `txd_view.py` and `handling_conv.py`. Each view gets the
  app object and its frame, and reads colors from `ui.theme`.
- **TXD parsing:** `txd_view.parse_txd(path)` returns texture dicts; `txd_view.decode_texture(tex)`
  decodes DXT1/DXT3/DXT5 and 32-bit textures to a Pillow image.
- **3D renderer:** `dff_view.parse_dff(path)` returns a mesh dict (`size`, `tri_count`, `vert_count`,
  `geometry_count`, ...). `dff_view.render_png(mesh, yaw, pitch, w, h, zoom, max_tris)` returns PNG
  bytes. `PreviewWindow` in `app.py` wraps it. Native/compressed DFF formats are not supported and
  show a clear message.
- **Settings:** class `Settings` in `app.py`; keys are listed in the table above.
- **Settings pop-up:** `_build_settings_view()`, `_open_settings()`, `_close_settings()`,
  `_animate_settings()`, `_prepare_backdrop()`, `_warm_settings_view()`, `_bind_wheel()`. The
  backdrop is a blurred screenshot of the window made with Pillow (`ImageGrab` + `GaussianBlur`). It
  is prepared in the background while the app is idle and the Settings view is drawn off-screen
  first, so the first open is instant. The slide animation is time-based and aims at 16 ms frames.
  The card is a `Frame` placed centered over the blurred backdrop. Header and footer are fixed; the body is a `Canvas` with a `Frame` window and
  mouse-wheel scrolling. Clicking the blurred area, pressing Esc, the back button, or Cancel closes it.
- **Custom title bar:** `_build_title_bar()`, `_build_resize_grips()`, `_toggle_maximize()`,
  `_minimize()`, `_apply_taskbar_style()` (Windows: `overrideredirect` window plus
  `WS_EX_APPWINDOW` so it stays in the taskbar).
- **Theme colors:** `BG`, `PANEL`, `FIELD`, `BORDER`, `ACCENT`, `TEXT`, `DIM`, ... at the top of
  `app.py`. `apply_accent()` sets the global accent from a preset in `ACCENT_PRESETS`. Changing the
  accent rebuilds the UI with `_rebuild_ui()`, which keeps the form state, window geometry and
  maximized state.
- **Changelog:** `CHANGELOG` list in `app.py` (shown in Settings → Update patches). A new version
  entry belongs at the top.
- **Icons:** `icons/*.png`, white on transparent, loaded with `load_icon(name, size=18)`.
- **Rebuild after edits:** `python -m PyInstaller --clean --noconfirm MTAModelForge.spec`.
- **Quick check:** `python -m py_compile *.py`.

## Updates

The app checks GitHub Releases of `homeless-sasquatch69/MTAModelForge` (`GET /repos/<repo>/releases/latest`) when
`check_updates_on_start` is on. Turn it on in **Settings → Update check** (the same card shows the
update repo field). To publish a version: bump
`APP_VERSION` in `app.py`, `version_info.txt` and `installer.iss`, rebuild the exe (and the installer
with Inno Setup 6, if you have it), then create a GitHub Release with a tag like `v1.0.3`, write the
notes, and attach the `.exe`. GitHub is optional; you can share the exe by hand. For v2.0.0 the
release tag example is `v2.0.0`.

## FAQ and troubleshooting

- **The 3D preview does not show a model.** Some DFF files use native or compressed formats that
  this renderer does not read. The app says so in the preview and you can still save the resource.
- **Antivirus warns about the exe.** The exe is unsigned (PyInstaller build). Build it yourself from
  source or check the release source code.
- **Settings do not open from the back arrow.** Use Esc, Cancel, or click outside the card. If the
  back arrow does nothing, you are on an old build; v1.0.3 fixes it.
- **Where are my settings after renaming from Model Mod Builder?** They are copied to
  `%APPDATA%\MTAModelForge\settings.json` on first run.
- **Can I use this for other games?** The output targets MTA:SA. The DFF renderer can be reused
  separately.

## Contributing

Fork the repo, make your change, run `python -m py_compile *.py`, and open a pull
request with a short description and a screenshot for UI changes. Bug reports and ideas are welcome
in GitHub Issues.

## Credits

- Model thumbnails (vehicles, weapons and skins): [MTA Wiki](https://wiki.multitheftauto.com/). All credit goes to the MTA Wiki and its contributors.
- UI icons: [Tabler Icons](https://tabler.io/icons), MIT License. Thanks to the Tabler project.
- Built with Python, tkinter and Pillow.
- Freebuff AI (real GitHub org: [CodebuffAI](https://github.com/CodebuffAI)) — collaborator.
- This whole app was made by an AI (Beam 1.0 + DeepSeek V4.1 Flash, maintained as MTA Model Forge).

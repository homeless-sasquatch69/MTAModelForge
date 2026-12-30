# Model Mod Builder

> Turn a TXD texture file and a DFF model file into a ready MTA (Multi Theft Auto) resource.
> Works for vehicles, peds, weapons and any custom model ID.

- Repo: https://github.com/homeless-sasquatch69/VehicleModBuilder
- Type: desktop app (Python / tkinter)
- Version: 1.0.2
- License: see LICENSE.txt

## What it does

- Picks a TXD and a DFF file.
- Lets you pick the game model to replace (or type a custom ID).
- Shows a 3D preview of the DFF (only when you click "View 3D Preview").
- Saves a folder with `meta.xml`, `client.lua`, the TXD and the DFF.

## Use the app

1. Run `ModelModBuilder.exe` (or `Model Mod Builder.bat` from source).
2. Click Browse for the TXD and DFF files.
3. Pick the model to replace. Type a real model name (required).
4. Open Settings once to set your author name and output folder.
5. Click "Save Resource". Type a resource name. Files are written to the output folder.

## Build from source

Needs Python 3.14, Pillow, PyInstaller, and Inno Setup.

```
pip install pillow pyinstaller
python make_icon.py
python -m PyInstaller --clean --noconfirm ModelModBuilder.spec
```

The exe is in `dist/ModelModBuilder.exe`.

Build the installer:

```
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
```

The installer is `dist/ModelModBuilder-Setup-1.0.1.exe`.

## Credits

UI icons are from [Tabler Icons](https://tabler.io/icons) (MIT License). Thanks to the Tabler project for the free icons.

Made by Freebuff AI (Beam 1.0 + Qwen 4.1 Flash).

Note: this whole app was made by an AI.

## Screenshots

![Screenshot 1](screenshots/screenshot-1.png)

![Screenshot 2](screenshots/screenshot-2.png)

## Updates

The app can check for updates on GitHub Releases.

1. Create a GitHub repo (suggested name: `ModelModBuilder`).
2. Set "owner/name" in the app's Settings.
3. For a new version: bump `APP_VERSION` in `app.py`, `version_info.txt` and `installer.iss`, rebuild, then create a GitHub Release with a tag like `v1.0.2` and attach the installer exe.

Users click "Check updates" (or enable "check on start") to get the new version. GitHub is not required: you can also share the installer file by hand.

## Files

- `app.py` - main app
- `dff_view.py` - DFF parser and 3D renderer
- `models_data.py`, `vehicles.py`, `peds_data.py` - model lists
- `make_icon.py`, `icon.ico`, `icon.png` - icon
- `installer.iss` - Inno Setup installer script
- `version_info.txt` - exe version info
- `LICENSE.txt` - license shown in installer

## For AI assistants

This repository is a desktop tool that builds MTA model resources from TXD+DFF files.
Entry point: `app.py` (`main()`). Core renderer: `dff_view.py` (`render_png`, `parse_dff`).
Settings are stored in `settings.json` (see `Settings` class in `app.py`).
Icons live in `icons/` (Tabler Icons, MIT). Bundled via `ModelModBuilder.spec`.
The app version is `APP_VERSION` in `app.py`.
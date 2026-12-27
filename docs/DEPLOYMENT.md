# Offline deployment

The package needs no installation. It holds everything Xtudio uses:

| Folder | Content |
| --- | --- |
| `Xtudio.exe` | Starts the application |
| `runtime/python` | CPython 3.13.14 x64 with the Visual C++ and MFC libraries |
| `dependencies` | The exact package versions in `requirements.txt`, with the Playwright driver |
| `runtime/tesseract` | Text reader for Turkish and English, used when Windows has no reader for the language |
| `runtime/chromium` | Browser used when neither Chrome nor Edge is installed |

1. Copy the whole folder, or extract the whole ZIP, to a Windows 10 (1809 or newer) or Windows 11 x64 computer.
2. Double-click `Xtudio.exe`. Windows may warn once about an unknown publisher because the program is not signed.
3. `scripts\doctor.bat --interactive` checks the runtime, a browser launch, text reading, screen capture, UI Automation and audio.

## Update an installed Xtudio

1. Extract the new ZIP into a new, empty folder. Do not extract it over the installed folder.
2. Close Xtudio and double-click `Kur.bat` in the extracted folder.
3. It finds the installed Xtudio, shows the versions and asks before starting. If it cannot find it, drag the installed folder onto the window.

What it does, in this order: backs up every known project, the settings and the saved passwords to `%LOCALAPPDATA%\Xtudio\yedek`; copies the new files next to the old ones and checks them; swaps them by renaming; starts the new version once to check it. If anything fails, or the computer switches off in the middle, the old version comes back. Projects, `projects`, `logs` and any file that does not belong to the program are never replaced.

- The previous version is kept in `onceki-surum`. Open `Kur.bat` in the installed folder to go back to it.
- Two ZIP files are built. The full package updates or installs anything. `... guncelleme.zip` (about 20 MB) only updates; it says so if the installed browser, text reader or libraries are too old for it.
- `Kur.bat` works for every version since the name Xtudio, including versions that had no updater. For a first installation it copies the program to `%LOCALAPPDATA%\Programs\Xtudio` and puts a shortcut on the desktop.
- What is stored where, and what never changes between versions, is written in `PROJE_YAPISI.md`.

If the folder is read-only, logs and the sample project are kept in `%LOCALAPPDATA%\Xtudio`. Projects are separate folders and are copied separately. Set `RPA_TESSERACT` to use another Tesseract executable.

## Rebuild

Run from the source directory using Windows x64 Python 3.13 after `scripts\setup_dev.bat`. The folder and the ZIP are written to `dist\Xtudio <version>`.

```bat
py -3.13 scripts\package_portable.py --zip
```

The parts are kept in `runtime\` and reused, so later builds need no connection. Missing parts are downloaded from python.org, the Playwright download server and the Tesseract language repository. The Tesseract program is copied from `C:\Program Files\Tesseract-OCR`.

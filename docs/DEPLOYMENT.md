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

If the folder is read-only, logs and the sample project are kept in `%LOCALAPPDATA%\Xtudio`. Projects are separate folders and are copied separately. Set `RPA_TESSERACT` to use another Tesseract executable.

## Rebuild

Run from the source directory using Windows x64 Python 3.13 after `scripts\setup_dev.bat`. The folder and the ZIP are written to `dist\Xtudio <version>`.

```bat
py -3.13 scripts\package_portable.py --zip
```

The parts are kept in `runtime\` and reused, so later builds need no connection. Missing parts are downloaded from python.org, the Playwright download server and the Tesseract language repository. The Tesseract program is copied from `C:\Program Files\Tesseract-OCR`.

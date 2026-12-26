# Offline deployment

The portable folder contains embedded CPython 3.13.14 x64 and the exact dependency versions in `requirements.txt`. The Playwright driver is included. The browser engine uses local Chrome or Edge. The `chromium` channel requires a separately provisioned Playwright Chromium.

1. Copy or extract the whole folder to a writable Windows x64 location.
2. Run `scripts\doctor.bat --interactive`. It checks the runtime, local browser launch, screen capture, UI Automation and audio endpoint.
3. Double-click `start.bat`. Use `scripts\start_debug.bat` for unbuffered console output. Startup failures are written to `logs/startup.log`.

Screen text is read with the OCR engine built into Windows, in the languages installed in Windows. Set `RPA_TESSERACT` to use a local Tesseract executable instead.

## Rebuild

Run from the source directory using Windows x64 Python 3.13. The folder and the ZIP are written to `dist\Xtudio <version>`; the version comes from `app/identity.py`.

```bat
py -3.13 scripts\package_portable.py --zip
```

For build-time offline use, supply `--embed python-3.13.14-embed-amd64.zip` and `--wheelhouse PATH` with the pinned Windows wheels. To populate the wheelhouse on a connected development machine, run `py -3.13 -m pip download --only-binary=:all: -r requirements.txt -d wheelhouse`.

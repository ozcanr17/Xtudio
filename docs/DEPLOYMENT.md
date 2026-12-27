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

## Release a new version

1. Change `VERSION` in `app/identity.py`. The window, the reports, the folder name and the updater all read it from there.
2. Write what changed at the top of `CHANGELOG.md`.
3. Run the tests, each file in its own process, and wait for the green check of **Actions** on GitHub: `Get-ChildItem tests -Filter test_*.py | ForEach-Object { py -3.13 -m unittest discover -s tests -p $_.Name }`
4. Build with the command below. Extract the ZIP into a folder with Turkish letters in its name, start `Xtudio.exe` and run one test.
5. Upload both ZIP files to a new release: `gh release create v<version> <full.zip> <update.zip> --title "Xtudio <version>" --notes-file notes.md`.
6. People update by extracting the new ZIP into an empty folder and opening `Kur.bat`. The application does not look for updates by itself and sends nothing anywhere.

## Code signing

The program is not signed, so Windows SmartScreen or the security software of a company may warn. Inside a company the shortest way is to ask the IT department to allow the folder or the SHA-256 value of the ZIP, which GitHub shows next to the file. To sign it:

1. Choose who signs. [Artifact Signing](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart) of Microsoft costs about 10 dollars a month. Individual developers must live in the United States or Canada; organizations are accepted from more countries. Everyone else buys an **OV code signing certificate** from a certificate authority, usually 300 to 500 dollars a year ([options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options)).
2. The key of a bought certificate is kept on a USB token or in a cloud key store. A certificate issued after 1 March 2026 is valid for [at most 460 days](https://www.digicert.com/blog/understanding-the-new-code-signing-certificate-validity-change).
3. Sign `Xtudio.exe` after building and before making the ZIP, with a timestamp so that the signature outlives the certificate: `signtool sign /fd SHA256 /tr <timestamp address of the authority> /td SHA256 /a "dist\Xtudio <version>\Xtudio.exe"`.
4. Check it: `signtool verify /pa /v "dist\Xtudio <version>\Xtudio.exe"`.

A signature does not remove the warning on the first day. SmartScreen trusts a signer as more people run its files. This section was not tried, because there is no certificate.

## Rebuild

Run from the source directory using Windows x64 Python 3.13 after `scripts\setup_dev.bat`. The folder and the ZIP are written to `dist\Xtudio <version>`.

```bat
py -3.13 scripts\package_portable.py --zip
```

The parts are kept in `runtime\` and reused, so later builds need no connection. Missing parts are downloaded from python.org, the Playwright download server and the Tesseract language repository. The Tesseract program is copied from `C:\Program Files\Tesseract-OCR`.

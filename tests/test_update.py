import contextlib
import io
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from app import update
from app.identity import LAUNCHER, PLACES, tell_place
from app.projects.project import Project, read_json, write_json, write_text
from app.update import FORMER, JOURNAL, MANIFEST, OLD, RESCUED, ROOT, STAGE

PROGRAM = {"main.py": "main", "Kur.bat": "kur", LAUNCHER: "exe", "app/a.py": "a", "automation/b.py": "b", "examples/site/index.html": "site", "docs/K.md": "docs"}
RUNTIME = {"runtime/python/python.exe": "python", "runtime/tesseract/t.exe": "tess", "runtime/chromium/c.exe": "chrome", "dependencies/q/q.py": "qt"}


def picture_of(root, skipped=()):
    return {relative: path.read_bytes() for path in root.rglob("*") if path.is_file()
            for relative in [path.relative_to(root).as_posix()] if relative.partition("/")[0] not in skipped}


class UpdateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.said, self.answers, self.values = io.StringIO(), [], {}
        for change in (patch.dict(os.environ, {"LOCALAPPDATA": str(self.folder / "yerel"), "APPDATA": str(self.folder / "gezgin"), update.VARIABLE: "tr"}),
                       patch.object(update, "SETTINGS", r"HKCU\Software\Xtudio Tests Yok"), patch.object(update, "recorded", lambda name: self.values.get(name, [])),
                       patch.object(update, "running", list), patch.object(update, "linked", list), patch.object(update, "executed", list),
                       patch.object(update, "works", lambda root: ""), patch.object(update, "TRIES", 2), patch.object(update, "MARGIN", 0),
                       patch("builtins.input", self.answer), contextlib.redirect_stdout(self.said)):
            change.__enter__()
            self.addCleanup(change.__exit__, None, None, None)

    def answer(self, text):
        self.said.write(text)
        if not self.answers:
            raise EOFError
        given = self.answers.pop(0)
        return given() if callable(given) else given

    def tree(self, name, version, manifest=True, **changed):
        root = self.folder / name
        for relative, text in {**PROGRAM, **RUNTIME, "app/identity.py": f'VERSION = "{version}"\n', **changed.get("files", {})}.items():
            if text is not None:
                write_text(root / relative, f"{text} {version}" if relative in PROGRAM else text)
        if manifest:
            with patch.object(update, "VERSION", version):
                write_json(root / MANIFEST, update.describe(root))
        return root

    def run_from(self, package, *arguments):
        with patch.object(update, "ROOT", package), patch.object(sys, "argv", ["update.py", *map(str, arguments)]), patch.object(sys.stdout, "reconfigure", create=True), \
                patch.object(sys.stderr, "reconfigure", create=True):
            return update.main()

    def small(self, version="0.6.0", **changed):
        package = self.tree("kucuk", version, **changed)
        manifest = read_json(package / MANIFEST)
        write_json(package / MANIFEST, {**manifest, "parts": ["runtime/python"]})
        for part in ("runtime/tesseract", "runtime/chromium", "dependencies"):
            update.erase(package / part)
        return package

    def current(self, root, version):
        self.assertEqual((root / "app/a.py").read_text(encoding="utf-8"), f"a {version}")
        self.assertEqual(update.version_of(root), version)
        self.assertFalse(any((root / name).exists() for name in (STAGE, OLD, JOURNAL)))

    def test_only_the_program_changes_and_everything_else_stays(self):
        root = self.tree("Türkçe (klasör) & 1", "0.5.0", manifest=False)
        project = Project.create(root / "projects/İşim", "İşim")
        write_text(project.path("test_cases/ek.txt"), "x")
        for relative in ("logs/errors.log", "benim notum.txt", "Projelerim/a.txt"):
            write_text(root / relative, relative)
        own = {name: data for name, data in picture_of(root).items() if name.startswith(("projects", "logs", "benim", "Projelerim"))}
        self.assertEqual(self.run_from(self.tree("paket", "0.6.0"), "--yes", root), 0, self.said.getvalue())
        self.current(root, "0.6.0")
        after = picture_of(root)
        self.assertEqual({name: after.get(name) for name in own}, own)
        self.assertEqual((root / FORMER / "app/a.py").read_text(encoding="utf-8"), "a 0.5.0")
        self.assertFalse((root / FORMER / "dependencies").exists())
        self.assertFalse((root / RESCUED).exists())

    def test_projects_settings_and_passwords_are_backed_up(self):
        root = self.tree("kurulu", "0.5.0", manifest=False)
        projects = [Project.create(self.folder / place, "Ad") for place in ("bir/Aynı", "iki/Aynı")]
        write_text(projects[0].path(".studio/draft.json"), "taslak")
        write_text(projects[0].path("reports/r.json"), "rapor")
        write_text(self.folder / "yerel/Xtudio/passwords.json", "parola")
        write_text(self.folder / "gezgin/Xtudio/Xtudio/draft.json", "projesiz")
        self.values["recent"] = [str(project.root) for project in projects] + [str(self.folder / "silinmis")]
        self.assertEqual(self.run_from(self.tree("paket", "0.6.0"), "--yes", root), 0)
        place, = (self.folder / "yerel/Xtudio/yedek").iterdir()
        self.assertTrue(place.name.endswith("-0.5.0"))
        self.assertEqual({path.name for path in place.iterdir()}, {"Aynı.zip", "Aynı-2.zip", "passwords.json", "draft.json"})
        with zipfile.ZipFile(place / "Aynı.zip") as packed:
            names = packed.namelist()
        self.assertIn(".studio/draft.json", names)
        self.assertIn("project.json", names)
        self.assertNotIn("reports/r.json", names)

    def test_a_project_kept_inside_the_program_folder_stays_there(self):
        root = self.tree("kurulu", "0.5.0")
        inside = [Project.create(root / place, "Ad") for place in ("examples/İşim", "app/Garip yer")]
        write_text(root / "app/a.py", "elle değişti")
        write_text(root / "app/eklenti.py", "eklenti")
        before = [picture_of(project.root) for project in inside]
        self.assertEqual(self.run_from(self.tree("paket", "0.6.0"), "--yes", root), 0)
        self.current(root, "0.6.0")
        self.assertEqual([picture_of(project.root) for project in inside], before)
        self.assertFalse((root / "app/eklenti.py").exists())
        saved, = (root / RESCUED).iterdir()
        self.assertEqual({name: data.decode() for name, data in picture_of(saved).items()}, {"app/a.py": "elle değişti", "app/eklenti.py": "eklenti"})
        write_text(inside[0].path("resources/yeni.txt"), "sonradan")
        self.answers = ["e"]
        self.assertEqual(self.run_from(root, "--back", root), 0, self.said.getvalue())
        self.assertEqual((update.version_of(root), (root / "app/a.py").read_text(encoding="utf-8")), ("0.5.0", "elle değişti"))
        self.assertEqual(inside[0].path("resources/yeni.txt").read_text(encoding="utf-8"), "sonradan")

    def test_big_parts_are_replaced_only_when_they_differ(self):
        root = self.tree("kurulu", "0.5.0", files={"runtime/tesseract/t.exe": "eski tesseract"})
        write_text(root / "dependencies/comtypes/gen/uretilen.py", "bu bilgisayarda uretildi")
        package = self.tree("paket", "0.6.0", files={"dependencies/comtypes/gen/uretilen.py": "pakette"})
        self.assertEqual(self.run_from(package, "--yes", root), 0)
        self.assertEqual((root / "runtime/tesseract/t.exe").read_text(encoding="utf-8"), "tess")
        self.assertEqual((root / "dependencies/comtypes/gen/uretilen.py").read_text(encoding="utf-8"), "bu bilgisayarda uretildi")
        self.assertEqual({path.name for path in (root / FORMER / "runtime").iterdir()}, {"tesseract"})

    def test_the_small_package_updates_only_what_it_can(self):
        root = self.tree("kurulu", "0.5.0", manifest=False)
        self.assertEqual(self.run_from(self.small(), "--yes", root), 0, self.said.getvalue())
        self.current(root, "0.6.0")
        other = self.tree("baska", "0.5.0", files={"dependencies/q/q.py": "daha eski qt"})
        before = picture_of(other)
        self.assertEqual(self.run_from(self.folder / "kucuk", "--yes", other), 1)
        self.assertIn("Tam paketi kullan", self.said.getvalue())
        self.assertEqual(picture_of(other), before)

    def test_an_error_at_any_point_leaves_the_old_version(self):
        package, moves = self.tree("paket", "0.6.0"), 0
        for stop in range(1, 40):
            root = self.tree(f"k{stop}", "0.5.0", files={"runtime/python/python.exe": "eski python"})
            write_text(root / "projects/p/a.txt", "a")
            before, count, real = picture_of(root), [0], os.rename

            def rename(source, target):
                count[0] += 1
                if count[0] == stop:
                    raise OSError("disk koptu")
                real(source, target)

            with patch.object(os, "rename", rename):
                code = self.run_from(package, "--yes", root)
            if count[0] < stop:
                self.assertEqual(code, 0)
                break
            moves += 1
            if code == 0:
                self.assertEqual(update.version_of(root), "0.6.0")
                self.assertEqual((root / "projects/p/a.txt").read_text(encoding="utf-8"), "a")
                continue
            self.assertEqual(picture_of(root), before, stop)
        self.assertGreater(moves, 15)

    def test_a_power_cut_at_any_point_is_put_right_next_time(self):
        class Cut(BaseException):
            pass

        package = self.tree("paket", "0.6.0")
        for stop in range(1, 40):
            root = self.tree(f"k{stop}", "0.5.0", files={"runtime/python/python.exe": "eski python"})
            write_text(root / "projects/p/a.txt", "a")
            before, count, real = picture_of(root), [0], os.rename

            def rename(source, target):
                count[0] += 1
                if count[0] == stop:
                    raise Cut
                real(source, target)

            with patch.object(os, "rename", rename), contextlib.suppress(Cut):
                self.run_from(package, "--yes", root)
            if count[0] < stop:
                break
            self.assertTrue(update.installed(root), stop)
            twice = [0]

            def again(source, target):
                twice[0] += 1
                if twice[0] == 2:
                    raise Cut
                real(source, target)

            with patch.object(os, "rename", again), contextlib.suppress(Cut):
                update.settle(update.wide(root))
            update.settle(update.wide(root))
            if update.version_of(root) == "0.5.0":
                self.assertEqual({name: data for name, data in picture_of(root, {STAGE, FORMER}).items()}, before, stop)
            self.assertEqual(self.run_from(package, "--yes", root), 0, (stop, self.said.getvalue()[-400:]))
            self.current(root, "0.6.0")
            self.assertEqual((root / "projects/p/a.txt").read_text(encoding="utf-8"), "a")
        self.assertGreater(stop, 15)

    def test_a_version_that_does_not_start_is_undone(self):
        root = self.tree("kurulu", "0.5.0")
        before = picture_of(root)
        with patch.object(update, "works", lambda root: "ImportError: x"):
            self.assertEqual(self.run_from(self.tree("paket", "0.6.0"), "--yes", root), 1)
        self.assertIn("ImportError: x", self.said.getvalue())
        self.assertEqual(picture_of(root), before)

    def test_going_back_and_forward_again(self):
        root, package = self.tree("kurulu", "0.5.0", manifest=False), self.tree("paket", "0.6.0")
        locked = root / "docs/kilitli.txt"
        write_text(locked, "salt okunur")
        locked.chmod(stat.S_IREAD)
        self.assertEqual(self.run_from(package, "--yes", root), 0)
        before = picture_of(root)
        self.answers = ["h"]
        self.assertEqual(self.run_from(root, "--back", root), 0)
        self.assertEqual(picture_of(root), before)
        self.answers = ["e"]
        with patch.object(update, "works", lambda root: "bozuk"):
            self.assertEqual(self.run_from(root, "--back", root), 1)
        self.assertIn("bozuk", self.said.getvalue())
        self.assertEqual(picture_of(root), before)
        self.answers = ["e"]
        self.assertEqual(self.run_from(root, "--back", root), 0)
        self.current(root, "0.5.0")
        for _ in range(2):
            self.assertEqual(self.run_from(package, "--yes", root), 0, self.said.getvalue()[-300:])
        self.current(root, "0.6.0")

    def test_a_running_program_is_waited_for(self):
        root, open_ones = self.tree("kurulu", "0.5.0"), [[LAUNCHER], ["chrome.exe"], []]
        self.answers = ["", ""]
        with patch.object(update, "busy", lambda root: open_ones.pop(0)):
            self.assertEqual(self.run_from(self.tree("paket", "0.6.0"), "--yes", root), 0)
        self.assertIn("chrome.exe", self.said.getvalue())
        self.current(root, "0.6.0")

    def test_a_program_that_runs_from_the_folder_is_seen(self):
        root = self.folder / "Çalışan"
        root.mkdir()
        target = root / "bekle.exe"
        target.write_bytes(Path(os.environ["SystemRoot"], "System32/PING.EXE").read_bytes())
        process = subprocess.Popen([str(target), "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            self.assertEqual(update.busy(update.wide(root)), ["bekle.exe"])
        finally:
            process.kill()
            process.wait()

    def test_nothing_is_done_with_a_wrong_folder_or_package(self):
        root, package = self.tree("kurulu", "0.7.0"), self.tree("paket", "0.6.0")
        before = picture_of(root)
        self.answers = [""]
        self.assertEqual(self.run_from(package, root), 0)
        self.assertEqual(self.run_from(package, root), 1)
        write_text(root / ".git/HEAD", "x")
        self.assertEqual(self.run_from(package, "--yes", root), 1)
        self.assertEqual(self.run_from(package, "--yes", package), 1)
        self.assertEqual(self.run_from(package, "--yes", self.folder), 1)
        (root / ".git/HEAD").unlink()
        (package / "app/a.py").unlink()
        self.assertEqual(self.run_from(package, "--yes", root), 1)
        self.assertIn("Paket eksik", self.said.getvalue())
        self.assertEqual(picture_of(root), before)

    def test_the_installed_program_is_found(self):
        found, other, package = self.tree("bir", "0.5.0"), self.tree("iki", "0.4.0"), self.tree("paket", "0.6.0")
        self.values[PLACES] = [str(package), str(found), str(self.folder / "yok"), str(found)]
        self.answers = [""]
        self.assertEqual(self.run_from(package), 0)
        self.current(found, "0.6.0")
        self.values[PLACES] = [str(found), str(other)]
        self.answers = ["9", "2", ""]
        self.assertEqual(self.run_from(package), 0)
        self.current(other, "0.6.0")
        self.values.clear()
        third = self.tree("uc uc", "0.5.0")
        self.answers = [f'"{third / LAUNCHER}"', ""]
        self.assertEqual(self.run_from(package), 0)
        self.current(third, "0.6.0")
        self.assertEqual(self.run_from(found), 0)
        self.assertIn("zaten kurulu", self.said.getvalue())

    def test_a_shortcut_names_its_folder(self):
        root = self.tree("kısayollu klasör", "0.5.0")
        menu = self.folder / "gezgin/Microsoft/Windows/Start Menu/Programs"
        menu.mkdir(parents=True)
        (menu / "Xtudio.lnk").write_bytes(b"L\0\0\0x" + str(root / LAUNCHER).encode("utf-16-le") + b"\0\0")
        with patch.object(update, "linked", LINKED), patch.object(Path, "home", lambda: self.folder / "ev"), patch.dict(os.environ, {"PUBLIC": str(self.folder)}):
            self.assertEqual(update.candidates(self.folder), [root])

    def test_the_first_installation_and_the_small_package(self):
        place = self.folder / "yerel/Programs/Xtudio"
        self.answers = ["", ""]
        self.assertEqual(self.run_from(self.small()), 1)
        self.assertFalse(place.exists())
        self.answers = ["", ""]
        real = subprocess.run
        with patch.object(subprocess, "run", side_effect=lambda command, **options: None if "desktop_shortcut" in str(command) else real(command, **options)) as ran:
            self.assertEqual(self.run_from(self.tree("paket", "0.6.0")), 0, self.said.getvalue())
        self.assertIn("desktop_shortcut", str(ran.call_args))
        self.current(place, "0.6.0")
        self.assertFalse((place / FORMER).exists())

    def test_a_project_inside_the_package_is_mentioned(self):
        root, package = self.tree("kurulu", "0.5.0"), self.tree("paket", "0.6.0")
        Project.create(package / "projects/Deneme", "Deneme")
        self.assertEqual(self.run_from(package, "--yes", root), 0)
        self.assertIn(str(package / "projects/Deneme"), self.said.getvalue())

    def test_a_folder_without_permission_is_left_alone(self):
        root = self.tree("kurulu", "0.5.0")
        before = picture_of(root)
        with patch.object(update, "writable", lambda root: False):
            self.assertEqual(self.run_from(self.tree("paket", "0.6.0"), "--yes", root), 1)
        with patch.object(update, "carry", side_effect=OSError(28, "No space left")):
            self.assertEqual(self.run_from(self.folder / "paket", "--yes", root), 1)
        self.assertEqual(picture_of(root), before)

    def test_very_long_paths_are_copied(self):
        deep = "examples/" + "/".join(["uzun" * 10] * 6) + "/son.txt"
        root = self.folder / "kurulu"
        self.tree("kurulu", "0.5.0")
        package = self.tree("paket", "0.6.0")
        source = update.wide(package) / deep
        source.parent.mkdir(parents=True)
        source.write_text("derin", encoding="utf-8")
        write_json(package / MANIFEST, update.describe(update.wide(package)))
        self.assertEqual(self.run_from(package, "--yes", root), 0, self.said.getvalue())
        self.assertEqual((update.wide(root) / deep).read_text(encoding="utf-8"), "derin")

    def test_the_batch_file_is_one_windows_can_run(self):
        data = (ROOT / "Kur.bat").read_bytes()
        self.assertTrue(data.isascii())
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))

    def test_the_program_tells_where_it_is(self):
        kept = {}

        class Settings:
            value = staticmethod(lambda key, usual, type=None: kept.get(key, usual))
            setValue = staticmethod(kept.__setitem__)

        first, second = self.tree("bir", "0.6.0"), self.tree("iki", "0.6.0")
        for root in (first, second, first, self.folder):
            tell_place(Settings, root)
        self.assertEqual(kept[PLACES], [str(first), str(second)])


LINKED = update.linked

if __name__ == "__main__":
    unittest.main()

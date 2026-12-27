import unicodedata
import csv
import io
import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path

from app.bootstrap import ROOT
from .errors import AutomationError, ComputerError
from .geometry import Region

READER = Path(__file__).with_name("screen_text.ps1")
LANGUAGES = {"tur": "tr", "eng": "en", "deu": "de", "fra": "fr", "spa": "es"}
LARGEST, ENLARGED, ANSWER_LIMIT = 10000, 2, 20
BUNDLED = ROOT / "runtime/tesseract/tesseract.exe"


def folded(text):
    return " ".join(str(text).replace("İ", "i").replace("I", "ı").casefold().replace("ı", "i").split())


def plain(text):
    return "".join(letter for letter in unicodedata.normalize("NFD", folded(text)) if not unicodedata.combining(letter))


def squeezed(text):
    return "".join(plain(text).split())


def contains(text, wanted):
    return folded(wanted) in folded(text) or plain(wanted) in plain(text)


def matches(lines, wanted, fold=folded):
    target, found, exact = fold(wanted), [], []
    if not target:
        return found
    for words in lines:
        for start in range(len(words)):
            joined = ""
            for end in range(start, len(words)):
                joined = f"{joined} {fold(words[end][0])}".strip()
                if target in joined:
                    if start + 1 > end or target not in " ".join(fold(word[0]) for word in words[start + 1:end + 1]):
                        (exact if joined == target else found).append(union([word[1] for word in words[start:end + 1]]))
                    break
    return exact or found or (matches(lines, wanted, plain) if fold is folded else [])


def union(boxes):
    left, top = min(box[0] for box in boxes), min(box[1] for box in boxes)
    right, bottom = max(box[0] + box[2] for box in boxes), max(box[1] + box[3] for box in boxes)
    return left, top, right - left, bottom - top


class ScreenText:
    def __init__(self):
        self.process, self.lacking = None, set()

    def close(self):
        if self.process:
            try:
                self.process.stdin.close()
            except OSError:
                pass
            try:
                self.process.wait(2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(2)
            self.process.stdout.close()
            self.process = None

    @property
    def readers(self):
        return 1 if os.environ.get("RPA_TESSERACT") or not BUNDLED.is_file() else 2

    def lines(self, image, lang=None, second=False):
        import cv2
        from .vision import write_image
        factor = ENLARGED if max(image.shape[:2]) * ENLARGED <= LARGEST and image.shape[0] * image.shape[1] < 2_500_000 else 1
        if factor > 1:
            image = cv2.resize(image, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
        executable = os.environ.get("RPA_TESSERACT")
        with tempfile.TemporaryDirectory(prefix="xtudio-text-") as folder:
            path = Path(folder) / "screen.png"
            write_image(path, image)
            found = self.tesseract(executable, path, lang) if executable else self.tesseract(BUNDLED, path, lang) if second and BUNDLED.is_file() else self.local(path, lang)
        return [[(text, (x / factor, y / factor, width / factor, height / factor)) for text, x, y, width, height in row] for row in found]

    def local(self, path, lang):
        if not BUNDLED.is_file():
            return self.windows(path, lang)
        if not self.lacking & {lang, None}:
            try:
                return self.windows(path, lang)
            except AutomationError as exc:
                if "language is not installed" in str(exc):
                    self.lacking.add(lang)
        return self.tesseract(BUNDLED, path, lang)

    def windows(self, path, lang):
        if os.name != "nt":
            raise ComputerError("Set RPA_TESSERACT to a local Tesseract executable to enable OCR.")
        if self.process is None or self.process.poll() is not None:
            self.process = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(READER)],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                            creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            self.process.stdin.write(json.dumps({"path": str(path.resolve()), "lang": LANGUAGES.get(lang, lang) or ""}) + "\n")
            self.process.stdin.flush()
            answer = json.loads(self.answer())
        except (OSError, ValueError) as exc:
            raise ComputerError("Windows text reader did not answer.") from exc
        if "error" in answer:
            raise ComputerError(f"Windows text reader: {answer['error']}")
        return answer["lines"]

    def answer(self):
        process, said = self.process, []
        listener = threading.Thread(target=lambda: said.append(process.stdout.readline()), daemon=True)
        listener.start()
        listener.join(ANSWER_LIMIT)
        if not said:
            process.kill()
            process.wait(2)
            self.process = None
        return said[0] if said else ""

    @staticmethod
    def tesseract(executable, path, lang):
        own, home = executable == BUNDLED, None
        if own:
            home = BUNDLED.parent / "tessdata"
            lang = "+".join(name for name in dict.fromkeys((lang, "tur", "eng")) if name and (home / f"{name}.traineddata").is_file())
        try:
            done = subprocess.run([str(executable), "stdin", "stdout", *(["--tessdata-dir", home.name] if own else []), "-l", lang or "eng", "tsv"], input=path.read_bytes(),
                                  capture_output=True, timeout=30, cwd=BUNDLED.parent if own else None, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ComputerError("Text reader did not answer.") from exc
        if done.returncode:
            raise ComputerError(done.stderr.decode("utf-8", "replace").strip())
        rows = {}
        for row in csv.DictReader(io.StringIO(done.stdout.decode("utf-8", "replace")), delimiter="\t", quoting=csv.QUOTE_NONE):
            if (row.get("text") or "").strip():
                key = tuple(row[name] for name in ("block_num", "par_num", "line_num"))
                rows.setdefault(key, []).append([row["text"], *(int(row[name]) for name in ("left", "top", "width", "height"))])
        return list(rows.values())


def region_of(box, origin):
    return Region(origin.x + round(box[0]), origin.y + round(box[1]), max(1, round(box[2])), max(1, round(box[3])))

import datetime as dt
import logging
import os
import platform
import re
import traceback
from logging.handlers import RotatingFileHandler

from app.identity import NAME, VERSION
from app.language import tr

LOG = logging.getLogger("xtudio")
FILE, SIZE, KEPT = "xtudio.log", 1_000_000, 3
REPORT, REPORTS, LAST = "hata-raporu", 20, 60
SECRETS = re.compile(r"(?i)((?:password|passwd|parola|[s\u015f]ifre|token|secret|api[_-]?key|authorization)[\"']?\s*[:=]\s*[\"']?(?:(?:bearer|basic)\s+)?)([^\s\"',;}]+)")


class Quiet(logging.Formatter):
    def format(self, record):
        return veiled(super().format(record))


def veiled(text):
    return SECRETS.sub(r"\1***", text)


def moved(source, target):
    try:
        os.replace(source, target)
    except OSError:
        return


def start(folder):
    stop()
    logging.raiseExceptions = False
    handler = RotatingFileHandler(folder / FILE, maxBytes=SIZE, backupCount=KEPT, encoding="utf-8", delay=True)
    handler.rotator = moved
    handler.setFormatter(Quiet("%(asctime)s  %(levelname)-7s  %(message)s", "%Y-%m-%d %H:%M:%S"))
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    LOG.info("%s %s, %s, Python %s", NAME, VERSION, platform.platform(), platform.python_version())


def stop():
    for handler in LOG.handlers[:]:
        LOG.removeHandler(handler)
        handler.close()


def tail(folder):
    try:
        return "\n".join((folder / FILE).read_text(encoding="utf-8", errors="replace").splitlines()[-LAST:])
    except OSError:
        return ""


def report(folder, kind, value, trace, place=""):
    now, found = dt.datetime.now(), "".join(traceback.format_exception(kind, value, trace))
    LOG.error("%s", found)
    parts = (f"{NAME} {VERSION}", f"{now:%Y-%m-%d %H:%M:%S}", platform.platform(), tr("Açık sayfa: {}", place) if place else "",
             "", found, tr("Günlüğün son satırları"), tail(folder))
    path = folder / f"{REPORT} {now:%Y-%m-%d %H.%M.%S}.txt"
    try:
        path.write_text(veiled("\n".join(parts)), encoding="utf-8")
        for old in sorted(folder.glob(f"{REPORT} *.txt"))[:-REPORTS]:
            old.unlink()
    except OSError:
        return None
    return path

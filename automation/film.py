import base64
import ctypes
import re
import sys
import threading
import time
from ctypes import wintypes
from itertools import count
from pathlib import Path

LARGEST, SEEK, PATIENCE, CLOSING, HIDDEN = 1920, .5, 3, 8, .25
TAIL = .2
FILMS, PART = "screenshots/videos", ".part.mp4"
ARROW = ((0, 0), (0, 16), (4, 12), (7, 19), (10, 18), (7, 11), (12, 11))
KEPT = {"all": {"PASS", "FAIL", "ERROR", "BLOCKED", "CANCELLED"}, "failure": {"FAIL", "ERROR", "BLOCKED", "CANCELLED"}}


class MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("bounds", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


class CursorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), ("cursor", wintypes.HANDLE), ("place", wintypes.POINT)]


def area_of(monitor):
    info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
    ctypes.windll.user32.GetMonitorInfoW(wintypes.HANDLE(monitor), ctypes.byref(info))
    edge = info.bounds
    return edge.left, edge.top, edge.right - edge.left, edge.bottom - edge.top


def monitor_of(handle=None, point=None):
    user = ctypes.windll.user32
    user.MonitorFromWindow.restype = user.MonitorFromPoint.restype = wintypes.HANDLE
    return area_of(user.MonitorFromPoint(wintypes.POINT(*map(int, point)), 2) if point else user.MonitorFromWindow(wintypes.HWND(handle), 2))


def owner_of_window(handle):
    owner = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(handle), ctypes.byref(owner))
    return owner.value


def behind(handle):
    user, place, owner = ctypes.windll.user32, wintypes.RECT(), owner_of_window(handle)
    user.WindowFromPoint.restype = wintypes.HWND
    if user.IsIconic(wintypes.HWND(handle)):
        return True
    if not user.GetWindowRect(wintypes.HWND(handle), ctypes.byref(place)):
        return False
    spots = [wintypes.POINT(place.left + (place.right - place.left) * x // 6, place.top + (place.bottom - place.top) * y // 5) for x in range(1, 6) for y in range(1, 5)]
    seen = [owner_of_window(found) for spot in spots if (found := user.WindowFromPoint(spot))]
    return sum(item != owner for item in seen) > len(seen) * HIDDEN


def fitted(width, height):
    scale = min(1, LARGEST / max(width, height))
    return tuple(max(64, int(side * scale) // 2 * 2) for side in (width, height))


class Scene:
    def __init__(self, engines):
        self.engines, self.stage, self.covered = engines, "", False

    def browser(self, web):
        from .hush import windows_of
        shown = [handle for owner in web.owners() for handle in windows_of(owner)]
        return next((handle for handle in shown if not ctypes.windll.user32.IsIconic(wintypes.HWND(handle))), shown[0] if shown else None)

    def uncover(self, handle):
        self.covered = behind(handle)
        return monitor_of(handle)

    def area(self):
        self.covered = False
        web, windows, vision = map(self.engines.get, ("web", "windows", "vision"))
        spot = vision.aimed[1] if vision and vision.aimed else None
        seen = windows.seen if windows and ctypes.windll.user32.IsWindow(wintypes.HWND(windows.seen)) else None
        ways = {"web": lambda: web and web.context and (handle := self.browser(web)) and self.uncover(handle),
                "windows": lambda: seen and monitor_of(seen),
                "vision": lambda: spot and monitor_of(point=(spot.x + spot.width / 2, spot.y + spot.height / 2))}
        order = [self.stage, *(name for name in ways if name != self.stage)] if self.stage in ways else ways
        return next((area for name in order if (area := ways[name]())), None)

    def owners(self):
        web, windows = map(self.engines.get, ("web", "windows"))
        return [*(web.owners() if web and web.context else ()), *([owner_of_window(windows.seen)] if windows and windows.seen else ())]

    def idle(self):
        return not self.engines

    def opened(self):
        web = self.engines.get("web")
        return bool(web and web.context)


class ScreenSource:
    def __init__(self, scene):
        from mss import mss
        self.scene, self.capture, self.pages = scene, mss(), PageSource(scene)
        self.area, self.looked, self.began, self.last, self.waited = None, 0, time.monotonic(), None, 0

    def found(self):
        return self.area is not None

    def look(self):
        now = time.monotonic()
        if now - self.looked > (SEEK if self.area else 0):
            self.looked = now
            self.area = self.scene.area() or self.area
            if self.scene.idle():
                self.began = now
            elif not self.area and now - self.began > PATIENCE and self.scene.stage in {"windows", "vision"}:
                self.area = monitor_of(point=(0, 0))
        return self.area

    def frame(self):
        import numpy as np
        area = self.look()
        if not area:
            return None
        if self.scene.covered:
            if self.pages.ready():
                self.last = None
                return self.pages.frame()
            self.waited = self.waited or time.monotonic()
            if self.last is None and time.monotonic() - self.waited < 1:
                return None
        self.pages.last = None
        shot = self.capture.grab(dict(zip(("left", "top", "width", "height"), area)))
        pointer = self.pointer(area)
        now = bytes(shot.raw), pointer, area
        if now == self.last:
            return None
        self.last = now
        image = np.frombuffer(now[0], np.uint8).reshape(shot.height, shot.width, 4)
        return self.pointed(image, pointer) if pointer else image

    @staticmethod
    def pointer(area):
        info = CursorInfo(size=ctypes.sizeof(CursorInfo))
        if not ctypes.windll.user32.GetCursorInfo(ctypes.byref(info)) or info.flags != 1:
            return None
        x, y = info.place.x - area[0], info.place.y - area[1]
        return (x, y) if 0 <= x < area[2] and 0 <= y < area[3] else None

    @staticmethod
    def pointed(image, place):
        import cv2
        import numpy as np
        image, shape = image.copy(), np.array([[place[0] + x, place[1] + y] for x, y in ARROW], np.int32)
        cv2.fillPoly(image, [shape], (255, 255, 255, 255), cv2.LINE_AA)
        cv2.polylines(image, [shape], True, (0, 0, 0, 255), 1, cv2.LINE_AA)
        return image

    def close(self):
        self.capture.close()


class PageSource:
    def __init__(self, scene):
        self.scene, self.last = scene, None

    def found(self):
        return self.scene.opened()

    def ready(self):
        web = self.scene.engines.get("web")
        return web.frames.get(web.page) if web else None

    def frame(self):
        import cv2
        import numpy as np
        data = self.ready()
        if data is None or data is self.last:
            return None
        self.last = data
        image = cv2.imdecode(np.frombuffer(base64.b64decode(data), np.uint8), cv2.IMREAD_COLOR)
        return None if image is None else cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)

    def close(self):
        self.last = None


class Film:
    def __init__(self, path, engines, hidden, resting, tell, sound=False):
        self.path, self.part = Path(path), Path(path).with_suffix(PART)
        self.scene, self.source, self.resting, self.tell = Scene(engines), PageSource if hidden else ScreenSource, resting, tell
        self.sound = sound
        self.lines, self.band, self.told, self.strip = [(0, "")], 0, None, None
        self.over, self.began, self.rested, self.count, self.fps, self.failed = threading.Event(), None, 0, 0, 1, False
        self.worker = threading.Thread(target=self._work, daemon=True)
        self.worker.start()

    def moment(self):
        return 0 if self.began is None else round(time.monotonic() - self.began - self.rested, 1)

    def say(self, text):
        self.lines.append((self.moment(), text))

    def line(self, moment):
        return next(text for start, text in reversed(self.lines) if start <= moment)

    def _titled(self, picture, text):
        import numpy as np
        from .film_caption import drawn
        if text != self.told:
            self.told, self.strip = text, drawn(text, picture.shape[1], self.band)
        return np.vstack((picture, self.strip))

    def _work(self):
        ctypes.windll.kernel32.SetThreadPriority(wintypes.HANDLE(-2), -1)
        try:
            self._shoot()
        except Exception as exc:
            self.failed = True
            self.tell(exc)

    def _shoot(self):
        from . import film_sound, video_writer
        from .film_caption import band_of
        source, writer, planes, picture, size, fresh = self.source(self.scene), None, None, None, None, False
        sound = film_sound.opened(self.scene.owners) if self.sound else None
        self.fps, pace = video_writer.FPS, 1 / video_writer.FPS
        try:
            while not self.over.is_set():
                now = time.monotonic()
                if self.resting():
                    if sound and self.began:
                        sound.rest()
                    self.over.wait(pace)
                    self.rested += time.monotonic() - now if self.began else 0
                    continue
                if sound:
                    sound.resume()
                try:
                    image = source.frame()
                except Exception:
                    image = None
                if self.began is None and (image is not None or source.found()):
                    self.began = now
                    if sound:
                        sound.begin()
                if image is not None:
                    if writer is None:
                        self.path.parent.mkdir(parents=True, exist_ok=True)
                        size = fitted(image.shape[1], image.shape[0])
                        self.band = band_of(size[0])
                        writer = video_writer.open_writer(self.part, size[0], size[1] + self.band, sound is not None)
                    picture, fresh = video_writer.shaped(image, size), True
                while writer and self.count <= (now - self.began - self.rested) * self.fps:
                    text = self.line(self.count / self.fps)
                    if fresh or text != self.told:
                        planes, fresh = video_writer.planes_of(self._titled(picture, text), writer.size), False
                    writer.write(planes)
                    self.count += 1
                if sound and writer:
                    sound.feed(writer)
                self.over.wait(max(.01, pace - (time.monotonic() - now)))
            if writer and (image := source.frame()) is not None:
                writer.write(video_writer.planes_of(self._titled(video_writer.shaped(image, size), self.lines[-1][1]), writer.size))
                self.count += 1
            if sound and writer:
                time.sleep(TAIL)
                sound.feed(writer)
        finally:
            source.close()
            if sound:
                sound.close()
            if writer:
                writer.close()

    def finish(self, keep):
        self.over.set()
        self.worker.join(CLOSING)
        if self.worker.is_alive():
            return False
        try:
            if keep and self.count and not self.failed:
                self.part.replace(self.path)
                return True
            self.part.unlink(missing_ok=True)
            if self.path.parent.is_dir() and not any(self.path.parent.iterdir()):
                self.path.parent.rmdir()
        except OSError as exc:
            self.tell(exc)
        return False


def film_place(project, name):
    title = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).split())[:60].rstrip(". ")
    stem = f"{FILMS}/{time.strftime('%Y-%m-%d %H.%M.%S')} {title}".rstrip()
    names = (stem + (f" ({number})" if number > 1 else "") + ".mp4" for number in count(1))
    return next(name for name in names if not project.path(name).exists() and not project.path(name).with_suffix(PART).exists())


def wanted(policy, status):
    return status in KEPT.get(policy, ())


def filmed(options):
    return sys.platform == "win32" and options.get("video", "failure") in KEPT

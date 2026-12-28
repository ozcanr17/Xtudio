import ctypes
import re
import threading
import time
import wave
from collections import deque
from functools import lru_cache

import numpy as np

from app.language import tr
from .app_sound import BROWSER, CODED, Family, app_client
from .errors import ComputerError
from .steps import unfolded

RATE, STEP, KEPT, LONGEST = 24000, 480, 600, 300
EDGES = (90, 350, 800, 1700, 3500, 7000)
PART, PARTS, FAINT, SILENT = RATE, 40, .03, 3e-5
SPAN, LATE, REOPEN, CHECKED = 131072, .15, .3, 2
ALIKE, QUIET = 80, .001
SHARED, LOOPBACK, HELD = 0, 0x20000 | 0x80000000 | 0x08000000, 2000000
NAMED = re.compile(r"surec_adi_veya_pid\s*=\s*[\"']([^\"']+)")
FLOATS, SETTLED, SEEK = 3, RATE // 5, .4


@lru_cache(maxsize=1)
def capture_client():
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

    class CaptureClient(IUnknown):
        _iid_ = GUID("{C8ADBD64-E71E-48A0-A4DE-185C395CD317}")
        _methods_ = (
            COMMETHOD([], HRESULT, "GetBuffer", (["out"], ctypes.POINTER(ctypes.c_void_p), "data"), (["out"], ctypes.POINTER(ctypes.c_uint32), "frames"),
                      (["out"], ctypes.POINTER(ctypes.c_ulong), "flags"), (["out"], ctypes.POINTER(ctypes.c_uint64), "place"), (["out"], ctypes.POINTER(ctypes.c_uint64), "clock")),
            COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], ctypes.c_uint32, "frames")),
            COMMETHOD([], HRESULT, "GetNextPacketSize", (["out"], ctypes.POINTER(ctypes.c_uint32), "frames")))

    return CaptureClient


def speakers():
    from pycaw.pycaw import AudioUtilities
    device = AudioUtilities.GetSpeakers()
    if device is None:
        raise ComputerError("Windows has no default render endpoint.")
    return device


class Loopback:
    def __init__(self, process=None):
        from pycaw.api.audioclient import IAudioClient, WAVEFORMATEX
        device, kind = None if process else speakers(), capture_client()
        self.device, self.checked = device and device.id, time.perf_counter()
        self.client = app_client(process) if process else device._dev.Activate(IAudioClient._iid_, 1, None).QueryInterface(IAudioClient)
        self.client.Initialize(SHARED, LOOPBACK, HELD, 0, ctypes.byref(WAVEFORMATEX(FLOATS, 1, RATE, RATE * 4, 4, 32, 0)), None)
        self.capture = self.client.GetService(ctypes.byref(kind._iid_)).QueryInterface(kind)
        self.client.Start()

    def read(self, place):
        while self.capture.GetNextPacketSize():
            data, frames, flags, _, clock = self.capture.GetBuffer()
            samples = np.zeros(frames, np.float32) if flags & 2 or not data else np.frombuffer(ctypes.string_at(data, frames * 4), np.float32)
            self.capture.ReleaseBuffer(frames)
            place(samples, clock / 1e7)

    def stale(self):
        if self.device is None or time.perf_counter() - self.checked < CHECKED:
            return False
        self.checked = time.perf_counter()
        return speakers().id != self.device

    def close(self):
        self.client.Stop()


class Listener(threading.Thread):
    def __init__(self, receive, process=None, began=None):
        super().__init__(daemon=True)
        self.process = process
        self.receive, self.ready, self.ended = receive, threading.Event(), threading.Event()
        self.trouble, self.began = None, time.perf_counter() if began is None else began
        self.count = self.index(time.perf_counter())

    def listen(self):
        self.start()
        self.ready.wait(5)
        if self.trouble or not self.ready.is_set():
            self.stop()
            raise ComputerError("Application sound cannot be captured." if self.process else "Windows has no accessible default render endpoint.") from self.trouble
        return self

    def stop(self):
        self.ended.set()
        if self.is_alive():
            self.join(2)

    def index(self, moment):
        return max(0, int((moment - self.began) * RATE))

    def pad(self, wanted):
        if wanted - self.count > STEP:
            self.give(np.zeros(wanted - self.count, np.float32))

    def give(self, samples):
        self.count += len(samples)
        self.receive(samples)

    def place(self, samples, moment):
        self.pad(self.index(moment))
        self.give(samples)

    def run(self):
        import comtypes
        comtypes.CoInitialize()
        stream = None
        try:
            while not self.ended.wait(.02):
                try:
                    if stream is None or stream.stale():
                        stream = Loopback(self.process)
                        self.ready.set()
                    stream.read(self.place)
                except Exception as exc:
                    if not self.ready.is_set():
                        self.trouble = exc
                        return
                    stream = None
                    self.ended.wait(REOPEN)
                self.pad(self.index(time.perf_counter() - LATE))
        finally:
            self.ready.set()
            try:
                stream and stream.close()
            except Exception:
                pass
            stream = None
            comtypes.CoUninitialize()


def spectra(samples, size):
    whole, pitch = np.fft.rfft(samples, size), np.fft.rfftfreq(size, 1 / RATE)
    return [np.where((pitch >= low) & (pitch < high), whole, 0) for low, high in zip(EDGES, EDGES[1:])]


def strengths(samples):
    size = len(samples) + RATE // 4
    return [np.fft.irfft(band, size)[:len(samples)].astype(np.float32) for band in spectra(samples, size)]


class Voice:
    __slots__ = ("length", "parts", "sizes", "views")

    def __init__(self, samples):
        self.length, self.views = len(samples), {}
        cuts = list(range(0, len(samples), PART))
        if len(cuts) > 1 and len(samples) - cuts[-1] < PART // 2:
            cuts.pop()
        bands = strengths(samples)
        found = [(start, [(number, band[start:end]) for number, band in enumerate(bands)]) for start, end in zip(cuts, [*cuts[1:], len(samples)])]
        force = {(start, number): float(np.sqrt((piece ** 2).sum())) for start, pieces in found for number, piece in pieces}
        loudest = max(force.values(), default=0)
        if loudest < QUIET:
            raise ComputerError("The recorded sound is silent.")
        kept = sorted(found, key=lambda part: -max(force[part[0], number] for number, _ in part[1]))[:PARTS]
        chosen = [(start, number, piece, force[start, number]) for start, pieces in kept for number, piece in pieces if force[start, number] >= loudest * FAINT]
        total = sum(power ** .5 for *_, power in chosen)
        self.parts = [(start, number, piece, power, power ** .5 / total) for start, number, piece, power in chosen]
        self.sizes = {start: max(len(piece) for begin, _, piece, *_ in self.parts if begin == start) for start, *_ in self.parts}

    def view(self, position, size):
        if (position, size) not in self.views:
            self.views[position, size] = np.conj(np.fft.rfft(self.parts[position][2], size))
        return self.views[position, size]

    def likeness(self, read, first, bins):
        scores, lags = np.zeros(bins), (bins + 2) * STEP
        size = 1 << int(np.ceil(np.log2(lags + max(self.sizes.values()))))
        for start, length in self.sizes.items():
            live = read(first + start - STEP, first + start - STEP + lags + length)
            views, energies = spectra(live, size), {}
            for position, (begin, number, piece, power, weight) in enumerate(self.parts):
                if begin != start:
                    continue
                if number not in energies:
                    band = np.fft.irfft(views[number], size)[:len(live)]
                    energies[number] = np.concatenate([[0], np.cumsum(band * band)])
                energy, span = energies[number], len(piece)
                around = np.sqrt(np.maximum(energy[span:span + lags] - energy[:lags], span * SILENT ** 2))
                whole = np.zeros(size, np.complex128)
                whole[:size // 2 + 1] = views[number] * self.view(position, size)
                close = np.abs(np.fft.ifft(whole)[:lags]) * 2 / (power * around)
                best = close.reshape(-1, STEP).max(axis=1)
                scores += np.maximum(np.maximum(best[:-2], best[1:-1]), best[2:]) * weight
        return np.minimum(scores, 1)


class Track:
    def __init__(self, process=None, began=None):
        self.process, self.blocks, self.lock = process, deque(), threading.Lock()
        self.listener = Listener(self.receive, process, began)
        self.count = self.listener.count
        self.listener.listen()

    def receive(self, samples):
        with self.lock:
            self.blocks.append((self.count, samples.astype(np.float16)))
            self.count += len(samples)
            while self.count - self.blocks[0][0] > KEPT * RATE:
                self.blocks.popleft()

    def read(self, start, end):
        result = np.zeros(end - start, np.float32)
        with self.lock:
            blocks = [(place, block) for place, block in self.blocks if place < end and place + len(block) > start]
        for place, block in blocks:
            low, high = max(start, place), min(end, place + len(block))
            result[low - start:high - start] = block[low - place:high - place]
        return result


class Ear:
    def __init__(self, process=None, owners=tuple):
        self.process, self.trouble, self.over = process or None, None, threading.Event()
        self.began, self.tracks, self.known = time.perf_counter(), [], {}
        if self.process is None:
            self.tracks.append(Track(began=self.began))
        else:
            self.family = Family(self.process, owners)
            self.seek()
            threading.Thread(target=self.follow, daemon=True).start()

    def follow(self):
        while not self.over.wait(SEEK):
            self.seek()

    def seek(self):
        heads = self.family.heads()
        for process in heads - self.known.keys():
            try:
                self.known[process] = Track(process, self.began)
                self.tracks = [*self.tracks, self.known[process]]
            except ComputerError as exc:
                self.known[process], self.trouble = None, exc
        for process in self.known.keys() - heads:
            if gone := self.known.pop(process):
                gone.listener.stop()
        oldest = self.index() - KEPT * RATE
        self.tracks = [track for track in self.tracks if track.process in self.known or track.count > oldest]
        if self.over.is_set():
            self.hush()

    @property
    def count(self):
        live = [track.count for track in self.tracks if not track.listener.ended.is_set()]
        return min(live) if live else self.index(time.perf_counter() - LATE)

    @property
    def first(self):
        return max(0, self.count - KEPT * RATE)

    def index(self, moment=None):
        return max(0, int(((time.perf_counter() if moment is None else moment) - self.began) * RATE))

    def read(self, start, end):
        result = np.zeros(end - start, np.float32)
        for track in self.tracks:
            result += track.read(start, end)
        return result

    def missing(self):
        if self.tracks or self.process is None:
            return None
        return self.trouble or ComputerError(tr("Testin açtığı tarayıcı yok, sesi dinlenemedi. Önce tarayıcıyı açan bir adım ekle.") if self.process == BROWSER else
                                             tr("“{}” açık değil, sesi dinlenemedi. Önce uygulamayı aç veya bütün bilgisayarı dinle.", self.process))

    def hunt(self, voice, start, within, minimum, checkpoint=lambda: None):
        opened = self.index()
        place, last = max(start, self.first), opened + int(within * RATE)
        close, at, loud = 0.0, start, False
        room = max(1, (SPAN - max(voice.sizes.values())) // STEP - 2)
        while True:
            checkpoint()
            ready = min(self.count - voice.length, last) - place
            bins = min(room, ready // STEP)
            if bins >= 1:
                scores = voice.likeness(self.read, place, bins)
                best = int(scores.argmax())
                loud = loud or bool(np.abs(self.read(place, place + bins * STEP + voice.length)).max() > SILENT * 10)
                if scores[best] > close:
                    close, at = float(scores[best]), place + best * STEP
                place += bins * STEP
                if close >= minimum and place - at > SETTLED:
                    break
            elif place + STEP > last:
                break
            else:
                time.sleep(max(.05, min(.4, len(voice.parts) * .003)))
        if missing := self.missing():
            raise missing
        return {"score": close, "after": (at - opened) / RATE, "loud": loud}

    def hush(self):
        for track in self.tracks:
            track.listener.stop()

    def close(self):
        self.over.set()
        self.hush()


def bounds(samples):
    level = np.abs(samples)
    peak = float(level.max()) if len(level) else 0
    if peak < QUIET:
        return None
    loud, spare = np.flatnonzero(level > peak * .01), RATE // 20
    return max(0, int(loud[0]) - spare) / RATE, min(len(samples), int(loud[-1]) + spare) / RATE


def write_sound(path, samples, lift=True, level=1, start=0):
    peak = float(np.abs(samples).max()) if len(samples) else 0
    lifted = samples * min(30, .7 / peak) if lift and 0 < peak < .7 else samples
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", ""))
        file.writeframes((np.clip(lifted[start:], -1, 1) * level * 32767).astype("<i2").tobytes())


def read_sound(path):
    try:
        with wave.open(str(path), "rb") as file:
            if file.getsampwidth() != 2:
                raise ComputerError("Unsupported sound file.")
            rate, samples = file.getframerate(), np.frombuffer(file.readframes(file.getnframes()), "<i2").reshape(-1, file.getnchannels()).mean(axis=1) / 32768
    except (OSError, EOFError, wave.Error) as exc:
        raise ComputerError("Sound file is unavailable.") from exc
    if rate != RATE:
        samples = np.interp(np.arange(int(len(samples) * RATE / rate)) * rate / RATE, np.arange(len(samples)), samples)
    return samples.astype(np.float32)


def section(samples, record):
    end = record.get("end")
    return samples[int(record.get("start", 0) * RATE):None if end is None else int(end * RATE)]


def listening(project, case):
    heard, places = False, set()
    if case.get("mode") == "python":
        try:
            text = project.path(case["script"]).read_text(encoding="utf-8")
        except (KeyError, OSError, ValueError):
            return False, places
        heard = "windows_sesini_" in text
        return heard, {"", *(BROWSER if name == CODED else name for name in NAMED.findall(text))} if heard and any(word in text for word in ("kayitli", "kayitsiz")) else places
    for step in unfolded(project, case.get("steps")):
        params = step.get("params") or {}
        if step.get("action") in {"assert.audio", "audio.signal"}:
            heard, place = True, params.get("process") or ""
            if params.get("expected") in {"match", "no_match"} and "${" not in str(place):
                places.add(place)
    return heard, places


def recorded(project, key):
    _, record = project.lookup("sounds", key)
    return record, Voice(section(read_sound(project.path(record["file"])), record))

import ctypes
import threading
import time
import wave
from collections import deque
from functools import lru_cache

import numpy as np

from .errors import ComputerError

RATE, STEP, KEPT, LONGEST = 24000, 480, 600, 300
EDGES = (90, 350, 800, 1700, 3500, 7000)
PART, PARTS, FAINT, SILENT = RATE, 40, .03, 3e-5
SPAN, LATE, REOPEN, CHECKED = 131072, .15, .3, 2
ALIKE, QUIET = 80, .001
SHARED, LOOPBACK, HELD = 0, 0x20000 | 0x80000000 | 0x08000000, 2000000
FLOATS, SETTLED = 3, RATE // 5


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
    def __init__(self):
        from pycaw.api.audioclient import IAudioClient, WAVEFORMATEX
        device, kind = speakers(), capture_client()
        self.device, self.checked = device.id, time.perf_counter()
        self.client = device._dev.Activate(IAudioClient._iid_, 1, None).QueryInterface(IAudioClient)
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
        if time.perf_counter() - self.checked < CHECKED:
            return False
        self.checked = time.perf_counter()
        return speakers().id != self.device

    def close(self):
        self.client.Stop()


class Listener(threading.Thread):
    RATE = RATE

    def __init__(self, receive):
        super().__init__(daemon=True)
        self.receive, self.ready, self.ended = receive, threading.Event(), threading.Event()
        self.trouble, self.began, self.count = None, time.perf_counter(), 0

    def listen(self):
        self.start()
        self.ready.wait(5)
        if self.trouble or not self.ready.is_set():
            self.stop()
            raise ComputerError("Windows has no accessible default render endpoint.") from self.trouble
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
                        stream = Loopback()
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


class Ear:
    def __init__(self):
        self.blocks, self.first, self.count, self.lock = deque(), 0, 0, threading.Lock()
        self.listener = Listener(self.receive).listen()

    def receive(self, samples):
        with self.lock:
            self.blocks.append((self.count, samples.astype(np.float16)))
            self.count += len(samples)
            while self.count - self.blocks[0][0] > KEPT * RATE:
                self.blocks.popleft()
            self.first = self.blocks[0][0]

    def index(self, moment=None):
        return self.listener.index(time.perf_counter() if moment is None else moment)

    def read(self, start, end):
        result = np.zeros(end - start, np.float32)
        with self.lock:
            blocks = [(place, block) for place, block in self.blocks if place < end and place + len(block) > start]
        for place, block in blocks:
            low, high = max(start, place), min(end, place + len(block))
            result[low - start:high - start] = block[low - place:high - place]
        return result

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
        return {"score": close, "after": (at - opened) / RATE, "loud": loud}

    def close(self):
        self.listener.stop()


def bounds(samples):
    level = np.abs(samples)
    peak = float(level.max()) if len(level) else 0
    if peak < QUIET:
        return None
    loud, spare = np.flatnonzero(level > peak * .01), RATE // 20
    return max(0, int(loud[0]) - spare) / RATE, min(len(samples), int(loud[-1]) + spare) / RATE


def write_sound(path, samples):
    peak = float(np.abs(samples).max()) if len(samples) else 0
    lifted = samples * min(30, .7 / peak) if 0 < peak < .7 else samples
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", ""))
        file.writeframes((np.clip(lifted, -1, 1) * 32767).astype("<i2").tobytes())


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


def listening(project, case, seen=()):
    heard = matched = False
    if case.get("mode") == "python":
        try:
            text = project.path(case["script"]).read_text(encoding="utf-8")
        except (KeyError, OSError, ValueError):
            return False, False
        heard = "windows_sesini_" in text
        return heard, heard and any(word in text for word in ("kayitli", "kayitsiz"))
    for step in case.get("steps") or ():
        params = step.get("params") or {}
        if not step.get("enabled", True):
            continue
        if step.get("action") in {"assert.audio", "audio.signal"}:
            heard, matched = True, matched or params.get("expected") in {"match", "no_match"}
        elif step.get("action") == "flow.shared" and params.get("shared") not in seen:
            try:
                inner = listening(project, project.lookup("shared_steps", str(params.get("shared")))[1], (*seen, params.get("shared")))
            except (OSError, ValueError):
                continue
            heard, matched = heard or inner[0], matched or inner[1]
    return heard, matched


def recorded(project, key):
    _, record = project.lookup("sounds", key)
    return record, Voice(section(read_sound(project.path(record["file"])), record))

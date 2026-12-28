import ctypes
import uuid
from ctypes import wintypes

from app.language import tr

FPS, KEY_EVERY, CLOCK, QUALITY_LEVEL = 8, 8, 10_000_000, 50
MAJOR, SUBTYPE, SIZE, RATE, ASPECT, INTERLACE, BITRATE, PROFILE = (
    "48eba18e-f8c9-4687-bf11-0a74c9f96a8f", "f7e34c9a-42e8-4714-b74b-cb29d72c35e5", "1652c33d-d6b2-4012-b834-72030849a37d", "c459a2e8-3d2c-4e44-b132-fee5156c7bb0",
    "c6376a1e-8d0a-4027-be45-6d9a0ad39bb6", "e2724bb8-e676-4806-b4b2-a8d6efb44ccd", "20332624-fb0d-4d9e-bd0d-cbf6786c102e", "ad76a80b-2d5c-4e0b-b375-64e520137036")
VIDEO, H264, I420 = "73646976-0000-0010-8000-00aa00389b71", "34363248-0000-0010-8000-00aa00389b71", "30323449-0000-0010-8000-00aa00389b71"
CONTROL, QUALITY, KEYS = "1c0608e9-370c-4710-8a58-cb6181c42423", "fcbf57a3-7ea5-4b0c-9644-69b40c39c391", "95f31b26-95a4-41aa-9303-246a7fc6eef1"
AUDIO, PCM, AAC = "73647561-0000-0010-8000-00aa00389b71", "00000001-0000-0010-8000-00aa00389b71", "00001610-0000-0010-8000-00aa00389b71"
CHANNELS, PITCH, BYTES, BITS, BLOCK = ("37e48bf5-645e-4c5b-89de-ada9e29b696a", "5faeeae7-0290-4c31-9e8a-c534f68d9dba", "1aab75c8-cfef-451c-ab95-ac034b8e1731",
                                       "f2deb57f-40fa-4764-aa33-ed4f2d1ff669", "322de230-9eeb-43bd-ab7a-ff412251541d")
FREE_FLOW, HERTZ, VOICE_BYTES = "08b845d8-2b74-4afe-9d53-be16d2d5ae4f", 48000, 12000
SOUND, ENDED = 0xFFFFFFFD, 2
SET_NUMBER, SET_PAIR, SET_GUID = 21, 22, 24
Pointer = ctypes.c_void_p


class Guid(ctypes.Structure):
    _fields_ = [("data", ctypes.c_ubyte * 16)]


def guid(text):
    return Guid((ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le))


class Unknown:
    __slots__ = ("pointer",)

    def __init__(self):
        self.pointer = Pointer()

    def call(self, slot, *values):
        kinds = [type(value) if isinstance(value, ctypes._SimpleCData) else Pointer for value in values]
        table = ctypes.cast(self.pointer, ctypes.POINTER(ctypes.POINTER(Pointer))).contents
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, Pointer, *kinds)(table[slot])(self.pointer, *values)

    def release(self):
        if self.pointer:
            table = ctypes.cast(self.pointer, ctypes.POINTER(ctypes.POINTER(Pointer))).contents
            ctypes.WINFUNCTYPE(wintypes.ULONG, Pointer)(table[2])(self.pointer)
            self.pointer = Pointer()

    def put(self, **pairs):
        for slot, items in (("number", SET_NUMBER), ("pair", SET_PAIR), ("kind", SET_GUID)):
            for key, value in pairs.get(slot, {}).items():
                self.call(items, ctypes.byref(guid(key)), ctypes.byref(guid(value)) if items == SET_GUID else ctypes.c_uint64(value) if items == SET_PAIR else ctypes.c_uint32(value))
        return self


def made(function, *values, first=False):
    result = Unknown()
    place = ctypes.byref(result.pointer)
    function.restype = ctypes.HRESULT
    function(*((place, *values) if first else (*values, place)))
    return result


class Media:
    def __init__(self):
        self.platform, self.host = ctypes.WinDLL("mfplat"), ctypes.WinDLL("mfreadwrite")
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        self.platform.MFStartup.restype = ctypes.HRESULT
        self.platform.MFStartup(0x20070, 1)

    def kind(self, major, subtype, number, pair=None):
        return made(self.platform.MFCreateMediaType).put(kind={MAJOR: major, SUBTYPE: subtype}, number=number, pair=pair or {})

    def leave(self):
        self.platform.MFShutdown()
        ctypes.windll.ole32.CoUninitialize()


def sound_of(path):
    import numpy as np
    media, parts, reader = Media(), [], None
    plain = media.kind(AUDIO, PCM, {BITS: 16})
    try:
        reader = made(media.host.MFCreateSourceReaderFromURL, ctypes.c_wchar_p(str(path)), None)
        reader.call(7, wintypes.DWORD(SOUND), None, plain.pointer)
        flags, sample, buffer, place, size = wintypes.DWORD(), Unknown(), Unknown(), Pointer(), wintypes.DWORD()
        while not flags.value & ENDED:
            reader.call(9, wintypes.DWORD(SOUND), wintypes.DWORD(0), None, ctypes.byref(flags), None, ctypes.byref(sample.pointer))
            if not sample.pointer:
                continue
            sample.call(41, ctypes.byref(buffer.pointer))
            buffer.call(3, ctypes.byref(place), None, ctypes.byref(size))
            parts.append(np.frombuffer(ctypes.string_at(place, size.value), "<i2"))
            buffer.call(4)
            buffer.release()
            sample.release()
    except OSError:
        return None
    finally:
        plain.release()
        if reader:
            reader.release()
        media.leave()
    whole = np.concatenate(parts) if parts else np.zeros(0, "<i2")
    return whole[:len(whole) // 2 * 2].reshape(-1, 2).mean(axis=1).astype(np.float32) / 32768


class SystemWriter(Media):
    def __init__(self, path, width, height, quality=QUALITY_LEVEL, sound=False):
        super().__init__()
        self.size, self.count, self.sink, self.voice, self.heard, self.last = (width, height), 0, None, None, 0, 0.0
        shape = {SIZE: width << 32 | height, RATE: FPS << 32 | 1, ASPECT: 1 << 32 | 1}
        ways = made(self.platform.MFCreateAttributes, wintypes.UINT(4), first=True).put(number={CONTROL: 3, QUALITY: quality, KEYS: FPS * KEY_EVERY})
        flow = made(self.platform.MFCreateAttributes, wintypes.UINT(1), first=True).put(number={FREE_FLOW: 1})
        out, given = self.kind(VIDEO, H264, {BITRATE: 2_000_000, INTERLACE: 2, PROFILE: 77}, shape), self.kind(VIDEO, I420, {INTERLACE: 2}, shape)
        spoken = {CHANNELS: 1, PITCH: HERTZ, BITS: 16}
        voiced, raw = self.kind(AUDIO, AAC, {**spoken, BYTES: VOICE_BYTES}), self.kind(AUDIO, PCM, {**spoken, BLOCK: 2, BYTES: HERTZ * 2})
        self.stream = wintypes.DWORD()
        try:
            self.sink = made(self.host.MFCreateSinkWriterFromURL, ctypes.c_wchar_p(str(path)), None, flow.pointer)
            self.sink.call(3, out.pointer, ctypes.byref(self.stream))
            self.sink.call(4, self.stream, given.pointer, ways.pointer)
            if sound:
                self.voice = wintypes.DWORD()
                self.sink.call(3, voiced.pointer, ctypes.byref(self.voice))
                self.sink.call(4, self.voice, raw.pointer, None)
            self.sink.call(5)
        except OSError:
            if self.sink:
                self.sink.release()
            self.leave()
            raise
        finally:
            for item in (ways, flow, out, given, voiced, raw):
                item.release()

    def give(self, stream, data, start, span):
        length = data.nbytes
        buffer, sample, place = made(self.platform.MFCreateMemoryBuffer, wintypes.DWORD(length)), made(self.platform.MFCreateSample), Pointer()
        try:
            buffer.call(3, ctypes.byref(place), None, None)
            ctypes.memmove(place, data.ctypes.data, length)
            buffer.call(4)
            buffer.call(6, wintypes.DWORD(length))
            sample.call(42, buffer.pointer)
            sample.call(36, ctypes.c_int64(start))
            sample.call(38, ctypes.c_int64(span))
            self.sink.call(6, stream, sample.pointer)
        finally:
            sample.release()
            buffer.release()

    def write(self, planes):
        self.give(self.stream, planes, self.count * CLOCK // FPS, CLOCK // FPS)
        self.count += 1

    def hear(self, samples):
        import numpy as np
        if self.voice is None or not len(samples):
            return
        given = np.concatenate(([self.last], samples))
        self.last = given[-1]
        doubled = (np.clip(np.column_stack(((given[:-1] + given[1:]) / 2, given[1:])).ravel(), -1, 1) * 32767).astype("<i2")
        self.give(self.voice, doubled, self.heard * CLOCK // HERTZ, len(doubled) * CLOCK // HERTZ)
        self.heard += len(doubled)

    def close(self):
        if self.sink is None:
            return
        try:
            self.sink.call(11)
        finally:
            self.sink.release()
            self.sink = None
            self.leave()


class PlainWriter:
    def __init__(self, path, width, height):
        import cv2
        self.size, self.sink = (width, height), cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (width, height))
        if not self.sink.isOpened():
            raise OSError(tr("Bu bilgisayarda ekran videosu oluşturulamadı."))

    def write(self, planes):
        import cv2
        self.sink.write(cv2.cvtColor(planes, cv2.COLOR_YUV2BGR_I420))

    def hear(self, samples):
        return None

    def close(self):
        self.sink.release()


def open_writer(path, width, height, sound=False):
    for voiced in (True, False) if sound else (False,):
        try:
            return SystemWriter(path, width, height, sound=voiced)
        except (OSError, AttributeError):
            continue
    return PlainWriter(path, width, height)


def shaped(image, size):
    import cv2
    import numpy as np
    height, width = image.shape[:2]
    if (width, height) != size:
        scale = min(size[0] / width, size[1] / height)
        inner = max(1, min(size[0], round(width * scale))), max(1, min(size[1], round(height * scale)))
        image = cv2.resize(image, inner, interpolation=cv2.INTER_AREA)
        if inner != size:
            whole, left, top = np.zeros((size[1], size[0], 4), np.uint8), (size[0] - inner[0]) // 2, (size[1] - inner[1]) // 2
            whole[top:top + inner[1], left:left + inner[0]] = image
            image = whole
    return image


def planes_of(image, size):
    import cv2
    return cv2.cvtColor(shaped(image, size), cv2.COLOR_BGRA2YUV_I420)

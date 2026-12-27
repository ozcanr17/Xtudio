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


class SystemWriter:
    def __init__(self, path, width, height, quality=QUALITY_LEVEL):
        self.size, self.count, self.sink = (width, height), 0, None
        self.platform, self.host = ctypes.WinDLL("mfplat"), ctypes.WinDLL("mfreadwrite")
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        self.platform.MFStartup.restype = ctypes.HRESULT
        self.platform.MFStartup(0x20070, 1)
        shape = {SIZE: width << 32 | height, RATE: FPS << 32 | 1, ASPECT: 1 << 32 | 1}
        ways = made(self.platform.MFCreateAttributes, wintypes.UINT(4), first=True).put(number={CONTROL: 3, QUALITY: quality, KEYS: FPS * KEY_EVERY})
        out = made(self.platform.MFCreateMediaType).put(kind={MAJOR: VIDEO, SUBTYPE: H264}, number={BITRATE: 2_000_000, INTERLACE: 2, PROFILE: 77}, pair=shape)
        given = made(self.platform.MFCreateMediaType).put(kind={MAJOR: VIDEO, SUBTYPE: I420}, number={INTERLACE: 2}, pair=shape)
        self.stream = wintypes.DWORD()
        try:
            self.sink = made(self.host.MFCreateSinkWriterFromURL, ctypes.c_wchar_p(str(path)), None, None)
            self.sink.call(3, out.pointer, ctypes.byref(self.stream))
            self.sink.call(4, self.stream, given.pointer, ways.pointer)
            self.sink.call(5)
        finally:
            for item in (ways, out, given):
                item.release()

    def write(self, planes):
        length = self.size[0] * self.size[1] * 3 // 2
        buffer, sample, place = made(self.platform.MFCreateMemoryBuffer, wintypes.DWORD(length)), made(self.platform.MFCreateSample), Pointer()
        try:
            buffer.call(3, ctypes.byref(place), None, None)
            ctypes.memmove(place, planes.ctypes.data, length)
            buffer.call(4)
            buffer.call(6, wintypes.DWORD(length))
            sample.call(42, buffer.pointer)
            sample.call(36, ctypes.c_int64(self.count * CLOCK // FPS))
            sample.call(38, ctypes.c_int64(CLOCK // FPS))
            self.sink.call(6, self.stream, sample.pointer)
            self.count += 1
        finally:
            sample.release()
            buffer.release()

    def close(self):
        if self.sink is None:
            return
        try:
            self.sink.call(11)
        finally:
            self.sink.release()
            self.sink = None
            self.platform.MFShutdown()
            ctypes.windll.ole32.CoUninitialize()


class PlainWriter:
    def __init__(self, path, width, height):
        import cv2
        self.size, self.sink = (width, height), cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (width, height))
        if not self.sink.isOpened():
            raise OSError(tr("Bu bilgisayarda ekran videosu oluşturulamadı."))

    def write(self, planes):
        import cv2
        self.sink.write(cv2.cvtColor(planes, cv2.COLOR_YUV2BGR_I420))

    def close(self):
        self.sink.release()


def open_writer(path, width, height):
    try:
        return SystemWriter(path, width, height)
    except (OSError, AttributeError):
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

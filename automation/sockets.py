import asyncio
import base64
import hashlib
import os
import struct
from urllib.parse import urlsplit

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
TEXT, CLOSE, PING, PONG = 1, 8, 9, 10
HEAD_LIMIT = 65536


def reply_key(key):
    return base64.b64encode(hashlib.sha1(key.encode("ascii") + GUID).digest()).decode("ascii")


def masked(data, mask):
    size = len(data)
    pattern = (mask * (size // 4 + 1))[:size]
    return (int.from_bytes(data, "big") ^ int.from_bytes(pattern, "big")).to_bytes(size, "big")


class Socket:
    def __init__(self, reader, writer, masking):
        self.reader, self.writer, self.masking = reader, writer, masking

    def push(self, data, kind=TEXT):
        size, flag = len(data), 128 if self.masking else 0
        head = bytes([128 | kind])
        head += bytes([flag | size]) if size < 126 else bytes([flag | 126]) + struct.pack("!H", size) if size < 65536 else bytes([flag | 127]) + struct.pack("!Q", size)
        if self.masking:
            mask = os.urandom(4)
            head, data = head + mask, masked(data, mask)
        self.writer.write(head + data)

    async def send(self, data):
        self.push(data)
        await self.writer.drain()

    async def frame(self):
        first, second = await self.reader.readexactly(2)
        size = second & 127
        if size > 125:
            size = struct.unpack("!H" if size == 126 else "!Q", await self.reader.readexactly(2 if size == 126 else 8))[0]
        mask = await self.reader.readexactly(4) if second & 128 else b""
        data = await self.reader.readexactly(size)
        return first & 128, first & 15, masked(data, mask) if mask else data

    async def receive(self):
        parts = []
        while True:
            try:
                final, kind, data = await self.frame()
            except (asyncio.IncompleteReadError, OSError):
                return None
            if kind == CLOSE:
                return None
            if kind == PING:
                self.push(data, PONG)
            elif kind != PONG:
                parts.append(data)
                if final:
                    return b"".join(parts)

    def close(self):
        try:
            self.writer.close()
        except OSError:
            pass


async def head_of(reader):
    raw = (await reader.readuntil(b"\r\n\r\n")).decode("latin-1").split("\r\n")
    return raw[0], {name.strip().lower(): value.strip() for name, _, value in (line.partition(":") for line in raw[1:] if line)}


async def connect(url):
    place = urlsplit(url)
    reader, writer = await asyncio.open_connection(place.hostname, place.port, limit=HEAD_LIMIT)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    writer.write(f"GET {place.path} HTTP/1.1\r\nHost: {place.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode("ascii"))
    status, headers = await head_of(reader)
    if " 101 " not in status or headers.get("sec-websocket-accept") != reply_key(key):
        writer.close()
        raise ConnectionRefusedError(status)
    return Socket(reader, writer, True)


async def accept(reader, writer, path):
    status, headers = await head_of(reader)
    parts = status.split()
    if len(parts) < 2 or parts[1] != path or "origin" in headers or "sec-websocket-key" not in headers:
        writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        writer.close()
        return None
    writer.write(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {reply_key(headers['sec-websocket-key'])}\r\n\r\n".encode("ascii"))
    return Socket(reader, writer, False)

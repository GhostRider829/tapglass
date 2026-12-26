"""The phone's picture, kept in memory.

Adapted from phone-harness `wireless_iphone/airplay.py` (MIT, Copyright (c) 2026 shawn pana,
see LICENSE-phone-harness-MIT.txt). The AirPlay receiver half is gone: UxPlay delivers the
video now (see ../uxplay_feed.py), so nothing here depends on pylibairplay.
"""
import asyncio
import enum
import sys
import time
from dataclasses import dataclass

import av


class Codec(enum.Enum):
    H264 = "h264"
    H265 = "hevc"


@dataclass
class Unit:
    """One access unit, Annex B, as the live viewer wants it."""
    codec: Codec
    data: bytes
    keyframe: bool


class Screen:
    """Keep the last decoded frame; convert pixels only on demand."""

    def __init__(self):
        self.decoder = None
        self.frame = None
        self.count = 0
        self.updated = 0.0
        self.errors = 0
        self.first_frame = asyncio.Event()
        self.ended = asyncio.Event()
        self.forward = None
        self.keyframe = None
        self.startup = []
        self.startup_until = 0.0

    def video(self, unit):
        if self.ended.is_set():
            return
        try:
            if self.decoder is None:
                if not unit.keyframe:
                    return
                self.decoder = av.CodecContext.create(unit.codec.value, "r")
                self.decoder.thread_count = 1
            for frame in self.decoder.decode(av.Packet(unit.data)):
                self.frame = frame
                self.count += 1
                self.updated = time.monotonic()
                if self.count == 1:
                    self.first_frame.set()
                    self.startup_until = self.updated + .25
                    print("Live:", self.status(), flush=True)
        except av.error.FFmpegError:
            self.decoder = None
            self.frame = None
            self.keyframe = None
            self.startup = None
            self.errors += 1
            if self.errors == 1:
                print("Waiting for a new video keyframe.", flush=True)
            return
        self.keyframe = unit.data if unit.keyframe and unit.codec == Codec.H264 else None
        if self.forward:
            self.forward(unit)
        elif self.startup is not None:
            if self.keyframe:
                self.startup.clear()
            if (unit.codec != Codec.H264 or time.monotonic() > self.startup_until
                    or len(self.startup) >= 12
                    or sum(map(len, self.startup)) + len(unit.data) > 2 * 1024 * 1024):
                self.startup = None
            elif self.startup or self.keyframe:
                self.startup.append(unit.data)

    def take_startup(self):
        packets, self.startup = self.startup, None
        if self.keyframe:
            return [self.keyframe]
        if packets and time.monotonic() <= self.startup_until:
            return packets
        return []

    def usable(self, max_age=75):
        # A static screen sends nothing until something changes.
        return (not self.ended.is_set() and self.frame is not None and
                time.monotonic() - self.updated < max_age)

    def status(self):
        if self.ended.is_set():
            return "Disconnected"
        if self.frame is None:
            return f"Waiting for video. Decode errors: {self.errors}"
        return f"{self.frame.width}x{self.frame.height}, {self.count} frames decoded"

    def close(self, reason=None):
        self.forward = None
        self.frame = self.decoder = self.keyframe = self.startup = None
        self.ended.set()

    async def text(self):
        if self.frame is None:
            raise RuntimeError(self.status())
        rows = await recognize(self.frame.to_image())
        if self.ended.is_set():
            raise RuntimeError("Disconnected")
        return rows


async def recognize(image):
    """Local Windows OCR (only used by the optional screen-reading operations)."""
    if sys.platform != "win32":
        raise RuntimeError("This OCR implementation requires Windows.")
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine

    engine = OcrEngine.try_create_from_user_profile_languages()
    if not engine:
        raise RuntimeError("Windows has no OCR language for this user.")
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        image.convert("L").tobytes(), BitmapPixelFormat.GRAY8, image.width, image.height)
    try:
        result = await engine.recognize_async(bitmap)
        rows = []
        for line in result.lines:
            boxes = [word.bounding_rect for word in line.words]
            if not boxes:
                continue
            x0, y0 = min(b.x for b in boxes), min(b.y for b in boxes)
            x1 = max(b.x + b.width for b in boxes)
            y1 = max(b.y + b.height for b in boxes)
            rows.append(dict(text=line.text, x=(x0 + x1) / 2, y=(y0 + y1) / 2,
                             w=x1 - x0, h=y1 - y0, source="pixels", confidence=None))
        return rows
    finally:
        bitmap.close()

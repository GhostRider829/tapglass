"""Plays the phone's sound on this PC: 16 bit stereo PCM through winmm (waveOut), via ctypes.

UxPlay decodes the sound and forwards it as L16 RTP (-artp, see uxplay_feed.py), so this
file only plays it. Nothing is written to disk.
"""
import ctypes
from ctypes import wintypes

LIMIT, START = 32, 8  # packets of ~11 ms: the most queued, and how many before sound starts


def say(text):
    print("Sound:", text, flush=True)


class WaveFormat(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", wintypes.WORD), ("channels", wintypes.WORD), ("rate", wintypes.DWORD),
                ("bytes_sec", wintypes.DWORD), ("align", wintypes.WORD), ("bits", wintypes.WORD),
                ("extra", wintypes.WORD)]


class WaveHeader(ctypes.Structure):
    _fields_ = [("data", ctypes.c_void_p), ("length", wintypes.DWORD), ("recorded", wintypes.DWORD),
                ("user", ctypes.c_size_t), ("flags", wintypes.DWORD), ("loops", wintypes.DWORD),
                ("next", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]


winmm = ctypes.WinDLL("winmm")
winmm.waveOutOpen.argtypes = [ctypes.POINTER(ctypes.c_void_p), wintypes.UINT, ctypes.POINTER(WaveFormat),
                              ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
for _name in ("waveOutPrepareHeader", "waveOutUnprepareHeader", "waveOutWrite"):
    getattr(winmm, _name).argtypes = [ctypes.c_void_p, ctypes.POINTER(WaveHeader), wintypes.UINT]
winmm.waveOutReset.argtypes = winmm.waveOutClose.argtypes = [ctypes.c_void_p]
winmm.waveOutSetVolume.argtypes = [ctypes.c_void_p, wintypes.DWORD]


class Speaker:
    """16 bit stereo on the default output. Writes never block."""

    def __init__(self, rate=44100):
        self.rate, self.handle, self.busy, self.waiting = rate, None, [], []
        self.gain, self.dropped, self.gaps, self.retry = 1.0, 0, 0, 0

    def open(self):
        fmt = WaveFormat(1, 2, self.rate, self.rate * 4, 4, 16, 0)
        handle = ctypes.c_void_p()
        code = winmm.waveOutOpen(ctypes.byref(handle), 0xFFFFFFFF, ctypes.byref(fmt), 0, 0, 0)
        if code:
            self.retry = 200  # about 2 s of packets before asking Windows again
            say(f"no output device (code {code})")
            return False
        self.handle = handle
        self.volume(self.gain)
        return True

    def volume(self, gain):
        self.gain = max(0.0, min(1.0, gain))
        if self.handle:
            level = round(self.gain * 0xFFFF)
            winmm.waveOutSetVolume(self.handle, level << 16 | level)

    def reclaim(self):
        while self.busy and self.busy[0][0].flags & 1:  # WHDR_DONE
            header, _ = self.busy.pop(0)
            winmm.waveOutUnprepareHeader(self.handle, ctypes.byref(header), ctypes.sizeof(header))

    def play(self, pcm):
        if self.handle is None:
            if self.retry:
                self.retry -= 1
                return
            if not self.open():
                return
        self.reclaim()
        if len(self.busy) + len(self.waiting) >= LIMIT:  # clocks drift: stay close to the picture
            self.dropped += 1
            return
        self.waiting.append(pcm)
        if not self.busy and len(self.waiting) < START:
            return
        if not self.busy:
            self.gaps += 1
        ready, self.waiting = self.waiting, []
        for block in ready:
            buffer = ctypes.create_string_buffer(block, len(block))
            header = WaveHeader(ctypes.cast(buffer, ctypes.c_void_p).value, len(block))
            size = ctypes.sizeof(header)
            code = (winmm.waveOutPrepareHeader(self.handle, ctypes.byref(header), size)
                    or winmm.waveOutWrite(self.handle, ctypes.byref(header), size))
            if code:  # the device went away
                self.close()
                return
            self.busy.append((header, buffer))

    def close(self):
        handle, self.handle = self.handle, None
        if handle:
            winmm.waveOutReset(handle)
            for header, _ in self.busy:
                winmm.waveOutUnprepareHeader(handle, ctypes.byref(header), ctypes.sizeof(header))
            winmm.waveOutClose(handle)
        self.busy, self.waiting = [], []

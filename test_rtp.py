"""Offline checks for app/rtp.py: single NAL, STAP-A, FU-A, loss, L16 byte order."""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "app"))
import rtp

def pkt(seq, ts, marker, body):
    return bytes([0x80, 0x60 | (0x80 if marker else 0)]) + struct.pack(">HII", seq, ts, 1) + body

sps, pps = bytes([0x67]) + b"s" * 5, bytes([0x68]) + b"p" * 3
idr = bytes([0x65]) + bytes(range(200)) * 3
d = rtp.H264Depay()
stap = bytes([0x78]) + struct.pack(">H", len(sps)) + sps + struct.pack(">H", len(pps)) + pps
out = d.feed(pkt(1, 90, False, stap))
cut = [idr[1:250], idr[250:500], idr[500:]]
fu = lambda i, c: bytes([0x7C, (0x80 if i == 0 else 0) | (0x40 if i == 2 else 0) | 5]) + c
for i, c in enumerate(cut):
    out += d.feed(pkt(2 + i, 90, i == 2, fu(i, c)))
assert len(out) == 1 and out[0][1] is True, out
assert out[0][0] == b"\0\0\0\1" + sps + b"\0\0\0\1" + pps + b"\0\0\0\1" + idr
p = bytes([0x41]) + b"x" * 10
out = d.feed(pkt(5, 180, True, p))
assert out == [(b"\0\0\0\1" + p, False)]
# a lost packet drops the unit, the next one is fine
d.feed(pkt(6, 270, False, fu(0, b"a" * 10)))
assert d.feed(pkt(8, 270, True, fu(2, b"c" * 10))) == [] and d.lost == 1
assert d.feed(pkt(9, 360, True, p)) == [(b"\0\0\0\1" + p, False)]
assert rtp.l16_to_pcm(pkt(1, 0, False, b"\x01\x02\x03\x04")) == b"\x02\x01\x04\x03"
assert rtp.payload(b"short") is None
print("rtp: ok")

"""Small RTP readers for what UxPlay forwards (-vrtp H.264, -artp L16). Pure Python, no network."""
import array
import struct
import sys

START = b"\x00\x00\x00\x01"


def payload(packet):
    """-> (sequence, timestamp, marker, payload) or None for something that is not RTP."""
    if len(packet) < 12 or packet[0] >> 6 != 2:
        return None
    cc, ext, pad = packet[0] & 15, packet[0] & 16, packet[0] & 32
    seq, ts = struct.unpack_from(">HI", packet, 2)
    i = 12 + 4 * cc
    if ext:
        if len(packet) < i + 4:
            return None
        i += 4 + 4 * struct.unpack_from(">H", packet, i + 2)[0]
    end = len(packet) - (packet[-1] if pad else 0)
    if i > end:
        return None
    return seq, ts, bool(packet[1] & 0x80), packet[i:end]


class H264Depay:
    """RTP (RFC 6184) to Annex B access units. A unit with a lost packet is dropped whole."""

    def __init__(self):
        self.nals, self.ts, self.expect, self.bad, self.fu = [], None, None, False, None
        self.lost = 0

    def feed(self, packet):
        """Returns [(data, keyframe)], usually empty or one item."""
        p = payload(packet)
        if p is None:
            return []
        seq, ts, marker, body = p
        out = []
        if self.expect is not None and seq != self.expect:
            self.lost += 1
            self.bad, self.fu = True, None
        self.expect = (seq + 1) & 0xFFFF
        if self.ts is not None and ts != self.ts:
            out += self.flush()  # the marker bit was lost: close the unit anyway
        self.ts = ts
        if body:
            kind = body[0] & 31
            if 1 <= kind <= 23:
                self.nals.append(bytes(body))
            elif kind == 24:  # STAP-A: several small NALs
                i = 1
                while i + 2 <= len(body):
                    n = struct.unpack_from(">H", body, i)[0]
                    self.nals.append(bytes(body[i + 2:i + 2 + n]))
                    i += 2 + n
            elif kind == 28 and len(body) > 2:  # FU-A: one NAL in pieces
                head, start, end = (body[0] & 0xE0) | (body[1] & 31), body[1] & 0x80, body[1] & 0x40
                if start:
                    self.fu = bytearray([head])
                if self.fu is not None:
                    self.fu += body[2:]
                    if end:
                        self.nals.append(bytes(self.fu))
                        self.fu = None
                else:
                    self.bad = True
        if marker:
            out += self.flush()
        return out

    def flush(self):
        nals, bad = self.nals, self.bad
        self.nals, self.bad, self.fu = [], False, None
        if not nals or bad:
            return []
        key = any(n and n[0] & 31 == 5 for n in nals)
        return [(b"".join(START + n for n in nals), key)]


def l16_to_pcm(packet):
    """L16 is big-endian; the sound card wants little-endian."""
    p = payload(packet)
    if p is None or len(p[3]) < 2:
        return b""
    pcm = array.array("h")
    pcm.frombytes(p[3][:len(p[3]) & ~1])
    if sys.byteorder == "little":
        pcm.byteswap()
    return pcm.tobytes()

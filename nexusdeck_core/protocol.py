# SPDX-License-Identifier: GPL-3.0-or-later
# HID protocol framing, SBC encoding, jack/shortcut parsing, and headphone PCM limiter.
import array
import ctypes as C
import ctypes.util
import struct
import zlib

SPEAKER_MAX = 79
HEADPHONE_MAX = 79
HP_LIMIT_THRESHOLD = 16384  # -6 dBFS: normal audio passes untouched
HP_LIMIT_CEILING = 24576    # ~-2.5 dBFS: headroom ceiling for DS4 headphone DAC/SBC
_HP_LIMIT_LUT = None

def crc_packet(report):
    report[-4:] = struct.pack('<I', zlib.crc32(b'\xa2' + report[:-4]) & 0xffffffff)
    return bytes(report)

def feedback_packet(pid, bt, rgb=None, rumble=None, trigger=None):
    if pid in (0x05c4, 0x09cc):
        if trigger is not None:
            raise ValueError('Los gatillos adaptativos requieren DualSense.')
        p = bytearray(78 if bt else 32)
        p[0] = 0x11 if bt else 0x05
        if bt: p[1] = 0xc0
        offset = 2 if bt else 0
        if rumble is not None:
            p[1+offset] |= 1
            p[4+offset:6+offset] = bytes(rumble)
        if rgb is not None:
            p[1+offset] |= 2
            p[6+offset:9+offset] = bytes(rgb)
        return crc_packet(p) if bt else bytes(p)
    if pid not in (0x0ce6, 0x0df2):
        raise ValueError('Mando no compatible.')
    # USB layout, translated to Linux BT report 0x31 (sequence/tag bytes).
    p = bytearray(63)
    p[0] = 2
    if rumble is not None:
        p[1] |= 3
        p[3:5] = bytes(rumble)
    if rgb is not None:
        p[2] |= 4
        p[45:48] = bytes(rgb)
    if trigger is not None:
        p[1] |= 0x0c
        for start in (11, 22):
            p[start:start+3] = bytes((1, 40, trigger)) if trigger else bytes((5, 0, 0))
    if not bt: return bytes(p)
    report = bytearray(78)
    report[0:3] = bytes((0x31, 0, 0x10))
    report[3:50] = p[1:48]
    return crc_packet(report)

def audio_control(enable, volume, preserve_led=False, route="speaker"):
    if route not in ("speaker", "headphones"): raise ValueError("Salida audio inválida.")
    p = bytearray(78)
    p[0:4] = bytes((0x11, 0xc0, 0xa0 if enable else 0, 0xf3 if enable and not preserve_led else 0xf0))
    if enable:
        if route=="headphones": p[21]=p[22]=volume
        else: p[24]=volume
    return crc_packet(p)

def audio_packet(counter, frames, route="speaker"):
    if route not in ("speaker", "headphones"): raise ValueError("Salida audio inválida.")
    if len(frames) != 4 or any(len(f) != 109 or f[0] != 0x9c for f in frames):
        raise ValueError('Se requieren cuatro tramas SBC de 109 bytes.')
    p = bytearray(462)
    p[0:6] = bytes((0x17, 0x40, 0xa0, counter & 255, (counter >> 8) & 255, 0x24 if route=="headphones" else 2))
    p[6:442] = b''.join(frames)
    return crc_packet(p)

class SbcStruct(C.Structure):
    _fields_ = [('flags', C.c_ulong), ('frequency', C.c_uint8), ('blocks', C.c_uint8),
                ('subbands', C.c_uint8), ('mode', C.c_uint8), ('allocation', C.c_uint8),
                ('bitpool', C.c_uint8), ('endian', C.c_uint8), ('priv', C.c_void_p), ('priv_alloc_base', C.c_void_p)]

class Encoder:
    def __init__(self):
        self.lib = C.CDLL(ctypes.util.find_library('sbc') or 'libsbc.so.1')
        self.ctx = SbcStruct()
        self.lib.sbc_init.argtypes = [C.POINTER(SbcStruct), C.c_ulong]
        self.lib.sbc_finish.argtypes = [C.POINTER(SbcStruct)]
        self.lib.sbc_get_codesize.argtypes = [C.POINTER(SbcStruct)]
        self.lib.sbc_get_codesize.restype = C.c_size_t
        self.lib.sbc_get_frame_length.argtypes = [C.POINTER(SbcStruct)]
        self.lib.sbc_get_frame_length.restype = C.c_size_t
        self.lib.sbc_encode.argtypes = [C.POINTER(SbcStruct), C.c_void_p, C.c_size_t, C.c_void_p, C.c_size_t, C.POINTER(C.c_ssize_t)]
        self.lib.sbc_encode.restype = C.c_ssize_t
        if self.lib.sbc_init(C.byref(self.ctx), 0) < 0: raise RuntimeError('No se pudo iniciar SBC.')
        self.ctx.frequency, self.ctx.blocks, self.ctx.subbands = 1, 3, 1
        self.ctx.mode, self.ctx.allocation, self.ctx.bitpool, self.ctx.endian = 3, 1, 48, 0
        if self.lib.sbc_get_codesize(C.byref(self.ctx)) != 512 or self.lib.sbc_get_frame_length(C.byref(self.ctx)) != 109:
            self.close()
            raise RuntimeError('La biblioteca SBC no ofrece el formato DS4 requerido.')
    def encode(self, pcm):
        if len(pcm) != 512: raise ValueError('PCM incorrecto.')
        output = C.create_string_buffer(109)
        written = C.c_ssize_t()
        n = self.lib.sbc_encode(C.byref(self.ctx), pcm, len(pcm), output, len(output), C.byref(written))
        if n != 512 or written.value != 109 or output.raw[:3] != b'\x9c\x7f\x30':
            raise RuntimeError('SBC inválido.')
        return output.raw
    def close(self):
        self.lib.sbc_finish(C.byref(self.ctx))

def _valid_bt_input(data):
    return len(data)==78 and data[0]==0x11 and bool(data[1]&0x80) and struct.unpack_from('<I',data,74)[0]==zlib.crc32(b'\xa1'+data[:74])

def jack_from_report(data):
    # BT full input: USB state byte 30 + two BT header bytes.
    # Verify the HID input CRC and ignore short/basic or audio-only reports.
    if not _valid_bt_input(data): return None
    return bool(data[32] & 0x20)

def volume_shortcut_from_report(data):
    # Touchpad click (USB byte 7 bit 1 -> BT byte 9 bit 1) + D-pad Up (0) / Down (4) (USB byte 5 -> BT byte 7).
    if not _valid_bt_input(data): return None
    if not (data[9] & 0x02): return 0
    dpad = data[7] & 0x0f
    if dpad == 0: return 1
    if dpad == 4: return -1
    return 0

def safe_volume(route, value):
    maximum=HEADPHONE_MAX if route=='headphones' else SPEAKER_MAX
    return max(0,min(maximum,int(value)))

def _hp_limit_lut():
    global _HP_LIMIT_LUT
    if _HP_LIMIT_LUT is None:
        t = HP_LIMIT_THRESHOLD
        span = HP_LIMIT_CEILING - t
        lut = [0] * 65536
        for u in range(65536):
            s = u - 65536 if u >= 32768 else u
            mag = -s if s < 0 else s
            if mag > t:
                d = mag - t
                limited = t + int(round(span * d / (d + span)))
                s = -limited if s < 0 else limited
            lut[u] = s
        _HP_LIMIT_LUT = tuple(lut)
    return _HP_LIMIT_LUT

def limit_headphone_pcm(pcm):
    if not pcm or len(pcm) & 1:
        return pcm
    lut = _hp_limit_lut()
    raw = array.array('H')
    raw.frombytes(pcm)
    out = array.array('h', map(lut.__getitem__, raw))
    return out.tobytes()

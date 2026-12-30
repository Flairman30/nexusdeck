# SPDX-License-Identifier: GPL-3.0-or-later
# Independent Linux adaptation of report framing from DS4Windows Nexus.
# See NOTICE-upstream.txt and NOTICE-Nexus.md.
import array
import asyncio
import ctypes as C
import ctypes.util
import glob
import json
import math
import pwd
import stat
import tempfile
import os
import re
import select
import shutil
import struct
import subprocess
import threading
import time
import zlib
from pathlib import Path

SONY = {0x05c4: 'DualShock 4 V1', 0x09cc: 'DualShock 4 V2', 0x0ce6: 'DualSense', 0x0df2: 'DualSense Edge'}

def read_battery(hid_path, supplies=None):
    """Only accept a power_supply belonging to the selected HID device."""
    try:
        hid = Path(hid_path).resolve(strict=True)
        candidates = list((hid/'power_supply').glob('*'))
        candidates += list(Path('/sys/class/power_supply').glob('*') if supplies is None else supplies)
        for item in candidates:
            try:
                resolved = Path(item).resolve(strict=True)
                if hid not in resolved.parents: continue
                capacity = int((resolved/'capacity').read_text().strip())
                if not 0 <= capacity <= 100: continue
                try: state = (resolved/'status').read_text().strip()
                except OSError: state = 'Unknown'
                return capacity, state
            except (OSError, ValueError): continue
    except OSError: pass
    return None, 'Unknown'

def battery_color(capacity):
    if capacity is None: return None
    if capacity <= 20: return (255,0,0)
    if capacity <= 50: return (240,160,0)
    return (0,220,40)

def valid_rgb(rgb):
    return isinstance(rgb,(list,tuple)) and len(rgb)==3 and all(type(x) is int and 0<=x<=255 for x in rgb)

def scaled_rgb(rgb, brightness):
    return tuple(round(x*brightness/100) for x in rgb)

def read_hid_info(node):
    # Match the proven 0.1.x discovery route first. No strict resolution is
    # needed to enumerate a controller, and battery must never block discovery.
    for uevent in (node/'device'/'uevent', node.parent.parent/'uevent'):
        try:
            meta=dict(line.split('=',1) for line in uevent.read_text().splitlines() if '=' in line)
            bus,vendor,product=map(lambda x:int(x,16),meta['HID_ID'].split(':'))
            return (bus,vendor,product),meta
        except (OSError,ValueError,KeyError): continue
    return None,{}

def ioctl_hid_info(path):
    # Linux HIDIOCGRAWINFO; read identifiers only, no input or output reports.
    try:
        import fcntl
        fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW)
        try:
            buf=bytearray(8)
            fcntl.ioctl(fd,0x80084803,buf,True)
            bus,vendor,product=struct.unpack('=IHH',buf)
            return bus,vendor,product
        finally: os.close(fd)
    except (OSError,ImportError,ValueError): return None

def scan(diagnostics=None):
    devices=[]
    nodes={}
    for path in sorted(glob.glob('/sys/class/hidraw/hidraw*')):
        nodes[Path(path).name]=Path(path)
    for path in sorted(glob.glob('/sys/bus/hid/devices/*/hidraw/hidraw*')):
        nodes.setdefault(Path(path).name,Path(path))
    dev_paths=sorted(glob.glob('/dev/hidraw*'))
    for path in dev_paths:
        nodes.setdefault(Path(path).name,Path('/sys/class/hidraw')/Path(path).name)
    identified=0
    bridge_hidden=0
    for name,node in sorted(nodes.items()):
        if not re.fullmatch(r'hidraw[0-9]+',name): continue
        path='/dev/'+name
        info,meta=read_hid_info(node)
        if info is None: info=ioctl_hid_info(path)
        if info is None: continue
        identified+=1
        bus,vendor,product=info
        if vendor!=0x054c or product not in SONY or bus not in (3,5): continue
        # Core identity and detection are independent of all optional readings.
        # Process-local hash avoids exposing controller addresses and works even
        # if an embedded Decky Python lacks optional hashlib extensions.
        try: hid=(node/'device').resolve(strict=True)
        except (OSError,RuntimeError,ValueError): hid=node/'device'
        # BlueZ can expose a *real* Bluetooth controller via UHID as well.
        # Only hide our own virtual USB controller, never its entire sysfs family.
        if bus==3 and meta.get("HID_PHYS")==BRIDGE_PHYS:
            bridge_hidden+=1
            continue
        identity=f"{bus}:{product}:{hash(meta.get('HID_UNIQ') or str(hid))}"
        battery,charging=None,'Unknown'
        try: battery,charging=read_battery(hid)
        except Exception: pass  # optional feature; never drop an identified controller
        devices.append(dict(id=path,key=identity,name=SONY[product],transport='Bluetooth' if bus==5 else 'USB',
                            pid=product,writable=os.access(path,os.W_OK),speaker=bus==5 and product==0x09cc,
                            battery=battery,charging=charging))
    if diagnostics is not None:
        diagnostics.update(nodes=len(nodes), dev_nodes=len(dev_paths), identified=identified, sony=len(devices), bridge_hidden=bridge_hidden)
    return devices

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

def write(fd, packet):
    if os.write(fd, packet) != len(packet):
        raise OSError('Escritura HID incompleta.')

def write_with_timeout(fd, packet, timeout):
    deadline = time.monotonic() + timeout
    while True:
        try:
            write(fd, packet)
            return
        except BlockingIOError:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise
            select.select([], [fd], [], min(remaining, 0.01))

def open_device(path):
    if not isinstance(path, str) or not re.fullmatch(r'/dev/hidraw\d+', path):
        raise ValueError('Dispositivo inválido.')
    device = next((d for d in scan() if d['id'] == path), None)
    if not device: raise ValueError('Mando desconectado.')
    fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
    # Revalidate after opening: never accept a stale device selection.
    try:
        if not any(d['id']==path and d['key']==device['key'] for d in scan()) or os.fstat(fd).st_rdev != os.stat(path).st_rdev:
            raise ValueError('El mando cambió; actualiza la lista.')
        return device, fd
    except Exception:
        os.close(fd)
        raise

def tone_pcm(index):
    return struct.pack('<256h', *(v for i in range(128) for v in (int(2300*math.sin(2*math.pi*440*(index*128+i)/32000)),)*2))

def audio_session():
    """Connect host audio tools to the logged-in Deck user's local Pulse socket."""
    env = os.environ.copy()
    user = pwd.getpwuid(os.geteuid())
    if os.geteuid() == 0:
        # Decky normally uses the user's UID; if running as root, drop privileges
        # only for the audio subprocess, never change SteamOS permissions.
        name = os.environ.get('DECKY_USER', 'deck')
        try:
            target = pwd.getpwnam(name)
            if target.pw_uid != 0:
                user = target
        except KeyError:
            pass
    runtime = Path('/run/user') / str(user.pw_uid)
    socket = runtime / 'pulse/native'
    env.update(HOME=user.pw_dir, USER=user.pw_name, LOGNAME=user.pw_name,
               XDG_RUNTIME_DIR=str(runtime), PULSE_SERVER='unix:'+str(socket),
               DBUS_SESSION_BUS_ADDRESS='unix:path='+str(runtime/'bus'))
    # Decky can bundle its own libraries; host tools need their native libraries.
    original = env.pop('LD_LIBRARY_PATH_ORIG', None)
    env.pop('LD_LIBRARY_PATH', None)
    env.pop('LD_PRELOAD', None)
    if original: env['LD_LIBRARY_PATH'] = original
    env.pop('PULSE_COOKIE', None)
    env.pop('PULSE_SOURCE', None)
    env.pop('PULSE_SINK', None)
    env['LC_ALL'] = 'C'
    kwargs = {'env': env}
    if os.geteuid() == 0 and user.pw_uid != 0:
        kwargs.update(user=user.pw_uid, group=user.pw_gid,
                      extra_groups=os.getgrouplist(user.pw_name,user.pw_gid))
    try:
        is_socket = stat.S_ISSOCK(socket.stat().st_mode)
    except OSError:
        is_socket = False
    return kwargs, str(socket), is_socket

def tool_path(name):
    standard = '/usr/bin/'+name
    return standard if os.access(standard, os.X_OK) else shutil.which(name)

def audio_tools_ready():
    return bool(tool_path('parec'))

def short_error(message):
    return ' '.join(str(message).split())[:300] or 'sin detalles'

def pulse_command(args, session):
    path = tool_path('pactl')
    if not path: return '', 'pactl no disponible'
    try:
        result = subprocess.run([path]+args, capture_output=True, text=True, timeout=3, **session)
        return (result.stdout.strip(), '') if result.returncode == 0 else ('', short_error(result.stderr or result.stdout or f'pactl código {result.returncode}'))
    except (OSError, subprocess.TimeoutExpired) as e:
        return '', short_error(e)

def candidate_monitors(session):
    # Prefer actual default sink and accept only known monitor sources.
    sink, error = pulse_command(['get-default-sink'], session)
    if not sink:
        info, err = pulse_command(['info'], session)
        for line in info.splitlines():
            if line.startswith('Default Sink:'):
                sink = line.split(':',1)[1].strip()
                break
        error = err or error
    sources, sour_error = pulse_command(['list','short','sources'], session)
    monitors = [parts[1] for row in sources.splitlines()
                if len(parts:=row.split()) >= 2 and parts[1].endswith('.monitor') and not parts[1].startswith('nexus_deck_bridge_')]
    if sink and re.fullmatch(r'[A-Za-z0-9_.:-]+',sink):
        name = sink+'.monitor'
        if not monitors or name in monitors:
            return [name], error
    if len(monitors) == 1:
        return monitors, error
    return [], sour_error or error or 'No se encontró un monitor de salida inequívoco.'

class Capture:
    def __init__(self, source, session):
        self.stderr = tempfile.TemporaryFile()
        self.proc = None
        self.source = source
        try:
            self.proc = subprocess.Popen([tool_path('parec'), '--raw','--format=s16le',
                '--rate=32000','--channels=2','--latency-msec=48',
                '--process-time-msec=16','--device='+source,
                '--client-name=Nexus Deck','--stream-name=DS4 Speaker'],
                stdout=subprocess.PIPE, stderr=self.stderr, **session)
        except Exception:
            self.stderr.close()
            raise

    def details(self):
        self.stderr.seek(0)
        return short_error(self.stderr.read(4096).decode('utf-8','replace'))

    def read(self, size, stop, timeout=5):
        data = bytearray()
        end = time.monotonic()+timeout
        while len(data) < size and not stop.is_set():
            if time.monotonic() >= end:
                raise RuntimeError('Sin muestras PCM: '+self.details())
            if select.select([self.proc.stdout], [], [], min(.1,max(0,end-time.monotonic())))[0]:
                chunk = os.read(self.proc.stdout.fileno(), size-len(data))
                if not chunk:
                    raise RuntimeError('Captura cerrada: '+self.details())
                data.extend(chunk)
            elif self.proc.poll() is not None:
                raise RuntimeError('parec terminó: '+self.details())
        return bytes(data) if len(data)==size else None

    def close(self):
        if self.proc:
            if self.proc.poll() is None:
                self.proc.terminate()
                try: self.proc.wait(timeout=1)
                except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait()
            self.proc.stdout.close()
        self.stderr.close()

def monitor_sources():
    session, _, _ = audio_session()
    sources, error = pulse_command(['list','short','sources'],session)
    monitors = sorted(set(parts[1] for row in sources.splitlines()
                      if len(parts:=row.split())>=2 and parts[1].endswith('.monitor') and not parts[1].startswith('nexus_deck_bridge_')
                      and re.fullmatch(r'[A-Za-z0-9_.:-]+',parts[1])))
    return monitors,error

def valid_source(source):
    return isinstance(source,str) and (source=='@DEFAULT_MONITOR@' or
           (len(source)<=240 and source.endswith('.monitor') and bool(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.:-]*',source))))

def start_capture(stop, source='@DEFAULT_MONITOR@'):
    if not valid_source(source): raise ValueError('Fuente de audio inválida (solo monitores de salida).')
    if not audio_tools_ready():
        raise RuntimeError('No se encontró parec en SteamOS.')
    session, socket, exists = audio_session()
    failures = []
    # The direct Pulse monitor alias bypasses the failing get-default-sink call.
    # Never fall back to the default SOURCE (which may be a microphone).
    for phase in ((0,1) if source=='@DEFAULT_MONITOR@' else (0,)):
        if phase == 0:
            candidates = [source]
        else:
            candidates, error = candidate_monitors(session)
            if error: failures.append('pactl: '+error)
        for source in candidates:
            if stop.is_set(): return None, None
            capture = None
            try:
                capture = Capture(source,session)
                first = capture.read(2048,stop,timeout=5)
                if first is not None: return capture, first
                capture.close()
                return None, None
            except (OSError,RuntimeError) as e:
                failures.append(source+': '+short_error(e))
                if capture: capture.close()
    raise RuntimeError('No se pudo capturar audio. Socket '+socket+
                       (' encontrado. ' if exists else ' no encontrado. ')+' | '.join(failures))

# Reference protocol ceilings, not measured acoustic/electrical limits.
SPEAKER_MAX = 79
HEADPHONE_MAX = 79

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

class JackReader:
    def __init__(self,path,write_fd):
        self.fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW)
        try:
            if os.fstat(self.fd).st_rdev!=os.fstat(write_fd).st_rdev:
                raise RuntimeError('El mando cambió.')
        except Exception:
            os.close(self.fd); raise
        self.state=None
        self.candidate=None
        self.changed_at=0
        self.last_valid=time.monotonic()
        self.shortcut=0
        self._shortcut_next_at=0

    def poll(self):
        # Read jack status and optional Touchpad+D-pad volume shortcut. Never grab or inject controller input.
        latest=None
        latest_shortcut=None
        for _ in range(64):
            try: data=os.read(self.fd,1024)
            except BlockingIOError: break
            if not data: raise RuntimeError('Mando desconectado.')
            if _valid_bt_input(data):
                latest=bool(data[32] & 0x20)
                if data[9] & 0x02:
                    dpad=data[7] & 0x0f
                    latest_shortcut=1 if dpad==0 else (-1 if dpad==4 else 0)
                else:
                    latest_shortcut=0
        now=time.monotonic()
        if latest is not None:
            self.last_valid=now
            self.shortcut=latest_shortcut
            if latest!=self.candidate:
                self.candidate=latest
                self.changed_at=now
            elif now-self.changed_at>=0.08:
                self.state=latest
        if now-self.last_valid>1.5:
            raise RuntimeError('No se recibe estado del jack; selecciona salida manual.')
        return self.state

    def consume_volume_step(self, now=None, repeat_interval=0.18, step=4):
        if self.shortcut == 0:
            self._shortcut_next_at = 0
            return 0
        t = time.monotonic() if now is None else now
        if t >= self._shortcut_next_at:
            self._shortcut_next_at = t + repeat_interval
            return self.shortcut * step
        return 0

    def close(self):
        os.close(self.fd)

def safe_volume(route, value):
    maximum=HEADPHONE_MAX if route=='headphones' else SPEAKER_MAX
    return max(0,min(maximum,int(value)))

HP_LIMIT_THRESHOLD = 16384  # -6 dBFS: normal audio passes untouched
HP_LIMIT_CEILING = 24576    # ~-2.5 dBFS: headroom ceiling for DS4 headphone DAC/SBC
_HP_LIMIT_LUT = None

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

class SilentSink:
    NAME = 'Nexus_Deck_Silent'
    def __init__(self):
        self.module = None
        self.prev_sink = None
    def _move_inputs(self, target_sink):
        out, err = pulse_command(['list', 'short', 'sink-inputs'])
        if err or not out:
            return
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0].isdigit():
                pulse_command(['move-sink-input', parts[0], target_sink])
    def start(self):
        prev, err = pulse_command(['get-default-sink'])
        if err or not prev or prev == self.NAME:
            return None
        mod, err = pulse_command(['load-module', 'module-null-sink', 'sink_name=' + self.NAME, 'sink_properties=device.description=' + self.NAME])
        if err or not mod.isdigit():
            return None
        self.module = mod
        self.prev_sink = prev
        _, err = pulse_command(['set-default-sink', self.NAME])
        if err:
            self.stop()
            return None
        self._move_inputs(self.NAME)
        return self.NAME + '.monitor'
    def stop(self):
        if self.prev_sink:
            pulse_command(['set-default-sink', self.prev_sink])
            self._move_inputs(self.prev_sink)
            self.prev_sink = None
        if self.module:
            pulse_command(['unload-module', self.module])
            self.module = None

def audio_worker(path, volume, live, stop, report=None, source="@DEFAULT_MONITOR@", preserve_led=True, volume_reader=None, expected_key=None, route="speaker", gain=100, route_volumes=None, route_report=None, mute_deck_reader=None):
    if gain!=100: raise ValueError("Amplificación deshabilitada.")
    enc = Encoder()
    fd = None
    jack=None
    capture = None
    silent_sink = None
    armed = False
    try:
        d, fd = open_device(path)
        if expected_key is not None and d['key']!=expected_key: raise ValueError('El mando cambió; selecciónalo de nuevo.')
        if not d['speaker']: raise ValueError('Altavoz experimental disponible solo para DualShock 4 V2 Bluetooth.')
        auto=route=='auto'
        pending = None
        if auto:
            try: jack=JackReader(path,fd)
            except OSError as e: raise RuntimeError('No se puede leer el jack; selecciona salida manual. '+str(e)) from e
            if report: report('Detectando jack del mando…')
            until=time.monotonic()+1.0
            state=None
            while state is None and not stop.is_set() and time.monotonic()<until:
                state=jack.poll()
                if state is None: stop.wait(.025)
            if stop.is_set(): return
            if state is None: raise RuntimeError('No se detecta estado del jack; usa salida manual.')
            route='headphones' if state else 'speaker'
            volume=route_volumes(route) if route_volumes else (8 if state else volume)
        if live:
            capture_source = source
            if route == 'headphones' and mute_deck_reader and mute_deck_reader():
                sink = SilentSink()
                mon = sink.start()
                if mon:
                    silent_sink = sink
                    capture_source = mon
            if report: report('Conectando con el audio de SteamOS…')
            capture, pending = start_capture(stop, capture_source)
            if capture is None or stop.is_set(): return
        if stop.is_set(): return
        volume=safe_volume(route,route_volumes(route) if route_volumes else volume)
        write_with_timeout(fd, audio_control(True, volume, preserve_led, route), 0.05)
        armed = True
        if route_report: route_report(route,volume)
        if report: report('Audio activo ('+('audífonos' if route=='headphones' else 'parlante')+'): '+(capture.source if capture else 'tono de prueba'))
        counter = 0
        next_volume_at = 0
        next_keepalive_at = time.monotonic() + 0.2
        deadline = time.monotonic()
        while not stop.is_set() and (live or counter < 500):
            if capture:
                samples = pending if pending is not None else capture.read(2048,stop,timeout=5)
                pending = None
                if samples is None: break
                if route == 'headphones':
                    samples = limit_headphone_pcm(samples)
                frames = [enc.encode(samples[i:i+512]) for i in range(0, 2048, 512)]
            else:
                frames = [enc.encode(tone_pcm(counter+i)) for i in range(4)]
            if stop.is_set(): break
            if jack:
                state=jack.poll()
                if state is not None:
                    target='headphones' if state else 'speaker'
                    if target!=route:
                        # Silence both outputs before changing routing; keep capture running.
                        write_with_timeout(fd,audio_control(True,0,preserve_led,route), 0.05)
                        route=target
                        volume=safe_volume(route,route_volumes(route) if route_volumes else (8 if state else 18))
                        write_with_timeout(fd,audio_control(True,volume,preserve_led,route), 0.05)
                        next_keepalive_at = time.monotonic() + 0.2
                        if route_report: route_report(route,volume)
                        if report: report('Audio activo: '+('audífonos conectados' if state else 'parlante del mando'))
            if (volume_reader or route_volumes) and time.monotonic() >= next_volume_at:
                new_volume = safe_volume(route,route_volumes(route) if route_volumes else volume_reader())
                if new_volume != volume:
                    write_with_timeout(fd, audio_control(True, new_volume, preserve_led, route), 0.05)
                    volume = new_volume
                    next_keepalive_at = time.monotonic() + 0.2
                    if route_report: route_report(route,volume)
                    next_volume_at = time.monotonic()+.25
            if live and time.monotonic() >= next_keepalive_at:
                try:
                    write_with_timeout(fd, audio_control(True, volume, True, route), 0.02)
                except BlockingIOError:
                    pass
                next_keepalive_at = time.monotonic() + 0.2
            try:
                write_with_timeout(fd, audio_packet(counter, frames, route), 0.02)
            except BlockingIOError:
                pass  # skip one congested BT frame rather than tearing down the stream
            counter += 4
            deadline = max(deadline + 0.016, time.monotonic())
            stop.wait(max(0, deadline-time.monotonic()))
    finally:
        if capture:
            try: capture.close()
            except OSError: pass
        if silent_sink:
            try: silent_sink.stop()
            except OSError: pass
        if jack:
            try: jack.close()
            except OSError: pass
        if fd is not None:
            try:
                if armed: write_with_timeout(fd, audio_control(False, 0), 0.05)
            except OSError: pass
            finally: os.close(fd)
        enc.close()

def audio_settings_path():
    configured=os.environ.get('DECKY_PLUGIN_SETTINGS_DIR')
    if configured and os.path.isabs(configured):
        return Path(configured)/'audio-settings.json'
    return Path.home()/'.config'/'nexus-deck'/'audio-settings.json'

def load_audio_settings(path):
    settings={'speaker':18,'headphones':8,'auto_jack':True,'mute_deck_on_headphones':False}
    try:
        raw=json.loads(path.read_text())
        if not isinstance(raw,dict): return settings
        for route in ('speaker','headphones'):
            value=raw.get(route)
            if type(value) is int: settings[route]=safe_volume(route,value)
        if type(raw.get('auto_jack')) is bool: settings['auto_jack']=raw['auto_jack']
        if type(raw.get('mute_deck_on_headphones')) is bool: settings['mute_deck_on_headphones']=raw['mute_deck_on_headphones']
    except (OSError,ValueError,TypeError): pass
    return settings

def save_audio_settings(path,settings):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,prefix='.audio-',delete=False) as fp:
            tmp=Path(fp.name)
            json.dump(settings,fp)
        os.replace(tmp,path)
    finally:
        if tmp is not None:
            try: tmp.unlink(missing_ok=True)
            except OSError: pass

UPDATE_INTERVAL = 6*60*60
UPDATE_MANUAL_COOLDOWN = 10

def normalize_repository(value):
    if not isinstance(value,str): return None
    value=value.strip()
    if value.startswith('https://github.com/'): value=value[len('https://github.com/'):]
    value=value.rstrip('/')
    if value.endswith('.git'): value=value[:-4]
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}',value): return None
    if value.split('/')[1] in ('.','..'): return None
    return value

def version_tuple(value):
    if not isinstance(value,str): return None
    m=re.fullmatch(r'v?(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})',value)
    return tuple(map(int,m.groups())) if m else None

def package_metadata(path=None):
    try:
        data=json.loads((path or Path(__file__).with_name('package.json')).read_text())
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError): return {}

def load_update_repository(path,manifest):
    # A distributed package with a publisher repository always takes precedence.
    official=normalize_repository(manifest.get('update_repository'))
    if official: return official,True
    try:
        data=json.loads(path.read_text())
        return normalize_repository(data.get('repository')) or '',False
    except (OSError,ValueError,AttributeError): return '',False

def release_result(repository,installed,payload):
    if not isinstance(payload,dict) or payload.get('draft') is not False or payload.get('prerelease') is not False:
        raise ValueError('GitHub no devolvió una Release estable.')
    tag=payload.get('tag_name')
    remote=version_tuple(tag)
    local=version_tuple(installed)
    if remote is None or local is None: raise ValueError('La versión debe usar una etiqueta vX.Y.Z.')
    latest='.'.join(map(str,remote))
    available=remote>local
    # Build only an HTTPS link to the configured repository, never an arbitrary URL
    # from a remote response. No archive is downloaded or executed by the plugin.
    url='https://github.com/'+repository+'/releases/tag/'+tag
    assets=payload.get('assets')
    has_zip=any(isinstance(a,dict) and isinstance(a.get('name'),str) and a['name'].lower().endswith('.zip') for a in assets) if isinstance(assets,list) else False
    if available:
        msg='Nueva versión disponible: '+latest
        if not has_zip: msg+=' (la Release no contiene un ZIP adjunto).'
    elif remote==local: msg='Estás usando la última versión.'
    else: msg='Tu versión es más reciente que la publicada.'
    return {'state':'available' if available else 'current','latest':latest,'release_url':url,'has_zip':has_zip,'message':msg}

def fetch_latest_release(repository,installed):
    # Optional HTTPS feature; importing network modules here keeps the audio
    # backend independent of SSL support in a given Decky Python runtime.
    import urllib.request
    import urllib.error
    class NoUpdateRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            return None
    if normalize_repository(repository)!=repository or not repository: raise ValueError('Repositorio inválido.')
    url='https://api.github.com/repos/'+repository+'/releases/latest'
    req=urllib.request.Request(url,headers={'Accept':'application/vnd.github+json','User-Agent':'NexusDeck/'+installed})
    opener=urllib.request.build_opener(NoUpdateRedirect())
    try:
        with opener.open(req,timeout=8) as response:
            raw=response.read(1024*1024+1)
        if len(raw)>1024*1024: raise ValueError('Respuesta de GitHub demasiado grande.')
        return release_result(repository,installed,json.loads(raw))
    except urllib.error.HTTPError as e:
        if e.code==404: raise RuntimeError('No hay una Release pública disponible o el repositorio no existe.') from e
        if e.code in (403,429): raise RuntimeError('GitHub limitó las consultas. Intenta más tarde.') from e
        raise RuntimeError('GitHub devolvió error '+str(e.code)+'.') from e
    except (urllib.error.URLError,TimeoutError) as e:
        raise RuntimeError('No se pudo conectar a GitHub. Comprueba la conexión.') from e

def desired_audio_route(auto_jack, speaker_on, jack_connected):
    if auto_jack and jack_connected is True: return 'headphones'
    if speaker_on: return 'speaker'
    return None

# Experimental DS4 V2 bridge; adapted from ds-bridge 0.1.1 (MIT).
# See NOTICE-ds-bridge-MIT.txt. No driver unbinding, grabs or permission changes.
BRIDGE_PHYS = 'nexus-deck/virtual'
UHID_EVENT_SIZE = 4376

def bridge_input(report):
    if len(report)!=78 or report[0]!=0x11: return None
    if struct.unpack_from('<I',report,74)[0] != zlib.crc32(b'\xa1'+report[:74])&0xffffffff: return None
    # USB holds only three touch samples; never advertise a fourth.
    return b'\x01'+report[3:35]+bytes((min(report[35],3),))+report[36:63]+bytes(3)

def bridge_output(report):
    if len(report)!=32 or report[0]!=5 or not report[1]&7: return None
    bt=bytearray(78)
    bt[:4]=bytes((0x11,0xc0,0,report[1]&7))
    bt[6:13]=report[4:11]
    return crc_packet(bt)

def bridge_calibration(report):
    if len(report)!=41 or report[0]!=5: raise ValueError('Calibración Bluetooth inválida.')
    if struct.unpack_from('<I',report,37)[0]!=zlib.crc32(b'\xa3'+report[:37])&0xffffffff:
        raise ValueError('CRC de calibración inválido.')
    # USB interleaves positive/negative gyro values; Bluetooth groups them.
    return b'\x02'+report[1:7]+b''.join(report[i:i+2] for i in (7,13,9,15,11,17))+report[19:37]

def bridge_descriptor(path):
    rd=path.read_bytes()
    if not 1<=len(rd)<=4096: raise ValueError('Descriptor USB inválido.')
    return rd

def load_bridge_mode(path):
    try:
        if json.loads(path.read_text()).get('mode')=='bridge': return 'bridge'
    except (OSError,ValueError,AttributeError): pass
    return 'native'

def capture_usb_descriptor(path):
    for d in scan():
        if d['pid']!=0x09cc or d['transport']!='USB': continue
        node=Path('/sys/class/hidraw')/Path(d['id']).name/'device'
        real=node.resolve(strict=True)
        if '/devices/virtual/' in str(real) or not any(re.fullmatch(r'usb[0-9]+',p) for p in real.parts): continue
        rd=bridge_descriptor(real/'report_descriptor')
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            tmp=Path(f.name)
            try:
                f.write(rd);f.flush();os.replace(tmp,path)
            finally: tmp.unlink(missing_ok=True)
        return len(rd)
    raise ValueError('Conecta un DualShock 4 V2 con un cable USB de datos.')

class BridgeSession:
    def __init__(self,device,rd):
        self.device=device.copy()
        self.rd=rd
        self.stop=threading.Event()
        self.ready=threading.Event()
        self.error=''
        self.sink=''
        self.module=None
        self.hid=None
        self.uhid=None
        self.created=False
        self.feature_cache={}
        self.started=False
        self.input_seen=False

    def event(self,kind,payload=b''):
        packet=(struct.pack('<I',kind)+payload).ljust(UHID_EVENT_SIZE,b'\0')
        if len(packet)!=UHID_EVENT_SIZE: raise ValueError('Evento UHID demasiado largo.')
        write(self.uhid,packet)

    def read_feature(self,num,size):
        import fcntl
        buf=bytearray(size);buf[0]=num
        got=fcntl.ioctl(self.hid,0xc0004807 | (size<<16),buf,True)
        if got!=size or buf[0]!=num: raise ValueError('Reporte HID incompleto.')
        return bytes(buf)

    def feature(self,num):
        if num in self.feature_cache: return self.feature_cache[num]
        if num==2:
            result=bridge_calibration(self.read_feature(5,41))
        elif num in (0x12,0x81):
            # Locally administered address, distinct from the real Bluetooth pad.
            result=bytes((num,))+self.mac[::-1]+bytes(9 if num==0x12 else 0)
        elif num==0xa3: result=self.read_feature(num,49)
        else: raise ValueError('Feature no implementada.')
        self.feature_cache[num]=result
        return result

    def send_output(self,report):
        packet=bridge_output(report)
        if packet: write_with_timeout(self.hid,packet,0.02)

    def handle(self,ev):
        if len(ev)<4: raise OSError('Evento UHID incompleto.')
        ev=ev.ljust(UHID_EVENT_SIZE,b'\0')
        kind=struct.unpack_from('<I',ev)[0]
        if kind==2: self.started=True
        elif kind==3: raise RuntimeError('El kernel detuvo el mando virtual.')
        elif kind==9:
            ident,num,rtype=struct.unpack_from('<IBB',ev,4)
            try:
                if rtype!=0: raise ValueError('Tipo de reporte no admitido.')
                result=self.feature(num);err=0
            except (OSError,ValueError): result=b'';err=5
            self.event(10,struct.pack('<IHH',ident,err,len(result))+result)
        elif kind==13:
            ident,num,rtype,size=struct.unpack_from('<IBBH',ev,4)
            # Only allow USB output reports for LED/rumble; never write feature settings.
            err=5
            if rtype==1 and num==5 and size==32:
                try: self.send_output(ev[12:44]);err=0
                except (OSError,ValueError): pass
            self.event(14,struct.pack('<IH',ident,err))
        elif kind==6:
            size=struct.unpack_from('<H',ev,4100)[0]
            if size==32 and ev[4102]==1: self.send_output(ev[4:36])

    def create_sink(self):
        session,_,_=audio_session()
        self.pulse_session=session
        previous,_=pulse_command(['get-default-sink'],session)
        if not previous:
            info,_=pulse_command(['info'],session)
            previous=next((line.split(':',1)[1].strip() for line in info.splitlines() if line.startswith('Default Sink:')), '')
        if not previous: raise RuntimeError('No se pudo identificar la salida de audio habitual.')
        sink='nexus_deck_bridge_'+os.urandom(6).hex()
        result,error=pulse_command(['load-module','module-null-sink','sink_name='+sink,
                                    'sink_properties=device.description=Nexus_Deck_Bridge','rate=48000','channels=2'],session)
        if error or not result.isdigit(): raise RuntimeError('Salida de audio virtual: '+(error or 'respuesta inválida'))
        self.module=result
        self.sink=sink
        current,_=pulse_command(['get-default-sink'],session)
        if not current:
            info,_=pulse_command(['info'],session)
            current=next((line.split(':',1)[1].strip() for line in info.splitlines() if line.startswith('Default Sink:')), '')
        if not current: raise RuntimeError('No se pudo verificar la salida predeterminada.')
        if current==sink:
            _,err=pulse_command(['set-default-sink',previous],session)
            if err: raise RuntimeError('No se pudo conservar la salida predeterminada.')
        sources,err=pulse_command(['list','short','sources'],session)
        if err or not any(len(p:=x.split())>=2 and p[1]==sink+'.monitor' for x in sources.splitlines()):
            raise RuntimeError('Monitor de audio virtual no disponible.')

    def run(self):
        try:
            d=self.device
            confirmed,fd=open_device(d['id'])
            try:
                if confirmed['key']!=d['key']: raise ValueError('El mando cambió.')
                self.hid=os.open(d['id'],os.O_RDWR|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW)
                if os.fstat(self.hid).st_rdev!=os.fstat(fd).st_rdev or not any(x['id']==d['id'] and x['key']==d['key'] for x in scan()):
                    raise ValueError('El mando cambió durante la conexión.')
            finally: os.close(fd)
            self.uhid=os.open('/dev/uhid',os.O_RDWR|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW)
            # Read-only calibration switches original hardware into full report mode.
            self.feature(2)
            # Stable, locally administered address if the physical MAC is available.
            _,meta=read_hid_info(Path('/sys/class/hidraw')/Path(d['id']).name)
            raw=meta.get('HID_UNIQ','')
            if re.fullmatch(r'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}',raw):
                addr=bytearray.fromhex(raw.replace(':',''))
                addr[0]=(addr[0]&0xfc)|2;addr[-1]^=0x80
                self.mac=bytes(addr)
            else: self.mac=bytes((2,))+os.urandom(5)
            self.create_sink()
            if self.stop.is_set(): return
            self.event(11,struct.pack('<128s64s64sHHIIII',b'Wireless Controller',BRIDGE_PHYS.encode(),
               self.mac.hex(':').encode(),len(self.rd),3,0x054c,0x09cc,0x0100,0)+self.rd)
            self.created=True
            deadline=time.monotonic()+8
            while not self.stop.is_set():
                readers,_,_=select.select([self.hid,self.uhid],[],[],.1)
                if self.uhid in readers:
                    try: self.handle(os.read(self.uhid,UHID_EVENT_SIZE))
                    except BlockingIOError: pass
                if self.hid in readers:
                    try:
                        report=os.read(self.hid,256)
                        if not report: raise OSError('Mando desconectado.')
                        usb=bridge_input(report)
                        if usb and self.started:
                            self.event(12,struct.pack('<H',len(usb))+usb)
                            self.input_seen=True
                    except BlockingIOError: pass
                if self.started and self.input_seen: self.ready.set()
                elif time.monotonic()>deadline: raise RuntimeError('El mando virtual no recibió reportes válidos.')
        except Exception as e:
            self.error=short_error(e)
        finally:
            self.ready.clear()
            if self.created:
                try: self.event(1)
                except OSError: pass
            if self.created and self.hid is not None:
                try: write(self.hid,feedback_packet(0x09cc,True,rumble=(0,0)))
                except OSError: pass
            for fd in (self.uhid,self.hid):
                if fd is not None:
                    try: os.close(fd)
                    except OSError: pass
            if self.module and self.sink:
                mods,err=pulse_command(['list','short','modules'],self.pulse_session)
                if not err and any(x.split()[:2]==[self.module,'module-null-sink'] and 'sink_name='+self.sink in x for x in mods.splitlines()):
                    pulse_command(['unload-module',self.module],self.pulse_session)


class Backend:
    async def _main(self):
        self.task = None
        self.stop_event = threading.Event()
        self.effect_active = False
        self.effect_stop = asyncio.Event()
        self.message = 'Listo. Conecta un mando Sony.'
        self.lock = asyncio.Lock()
        self.leds = {}
        self.applied = {}
        self.audio_device = None
        self.audio_volume = 18
        self.audio_route = "speaker"
        self.settings_path=audio_settings_path()
        stored=load_audio_settings(self.settings_path)
        self.route_volumes = {"speaker":stored["speaker"],"headphones":stored["headphones"]}
        self.auto_jack = stored["auto_jack"]
        self.mute_deck_on_headphones = stored["mute_deck_on_headphones"]
        self.settings_error='' 
        self.speaker_on = False
        self.policy_key = None
        self.policy_device = None
        self.policy_source = '@DEFAULT_MONITOR@'
        self.policy_compat = False
        self.jack_state = None
        self.jack_error = ''
        self.jack_reader = None
        self.jack_identity = None
        self.jack_retry = 0
        self.managed_signature = None
        self.failed_signature = None
        self.bridge_settings=self.settings_path.with_name('bridge-settings.json')
        self.bridge_rd=self.settings_path.with_name('ds4-v2-usb.rd')
        self.bridge_mode=load_bridge_mode(self.bridge_settings)
        self.bridge_session=None
        self.bridge_task=None
        self.bridge_retry=0
        self.bridge_audio_retry=0
        self.bridge_message=''
        self.led_task = asyncio.create_task(self._battery_loop())
        self.jack_task = asyncio.create_task(self._jack_loop())
        self.update_settings_path=self.settings_path.with_name('update-settings.json')
        manifest=package_metadata()
        self.current_version=manifest.get('version','0.0.0')
        self.update_repository,self.update_locked=load_update_repository(self.update_settings_path,manifest)
        self.update_lock=asyncio.Lock()
        self.last_update_check=None
        self.update_state={'state':'idle' if self.update_repository else 'unconfigured','latest':None,'release_url':None,'message':'Pulsa Buscar actualización.' if self.update_repository else 'Configura el repositorio público de GitHub.'}
        self.update_task=asyncio.create_task(self._update_loop())

    async def _unload(self):
        self.effect_stop.set()
        self.update_task.cancel()
        try: await self.update_task
        except asyncio.CancelledError: pass
        async with self.lock:
            self.auto_jack=False
            self.speaker_on=False
            await self._stop_stream_locked()
            await self._stop_bridge()
        self.jack_task.cancel()
        try: await self.jack_task
        except asyncio.CancelledError: pass
        self._close_jack()
        self.led_task.cancel()
        try: await self.led_task
        except asyncio.CancelledError: pass

    def _update_status(self):
        return {**self.update_state,'repository':self.update_repository,'locked':self.update_locked,'current':self.current_version}

    async def configure_updates(self,repository):
        async with self.update_lock:
            if self.update_locked:
                return {'ok':False,'message':'El repositorio oficial viene configurado en esta versión.'}
            repo=normalize_repository(repository)
            if not repo:
                return {'ok':False,'message':'Usa una dirección HTTPS de GitHub: propietario/repositorio.'}
            try: save_audio_settings(self.update_settings_path,{'repository':repo})
            except (OSError,ValueError) as e: return {'ok':False,'message':'No se pudo guardar: '+short_error(e)}
            self.update_repository=repo
            self.last_update_check=None
            self.update_state={'state':'idle','latest':None,'release_url':None,'message':'Repositorio guardado.'}
        return await self.check_updates()

    async def check_updates(self,manual=True):
        # Independent lock and worker thread; no blocking the controller/audio loop.
        async with self.update_lock:
            if not self.update_repository:
                return {'ok':False,**self._update_status()}
            now=time.monotonic()
            if self.last_update_check is not None and now-self.last_update_check<(UPDATE_MANUAL_COOLDOWN if manual else UPDATE_INTERVAL):
                return {'ok':self.update_state['state'] not in ('error','unconfigured'),**self._update_status()}
            self.update_state={**self.update_state,'state':'checking','message':'Consultando GitHub…'}
            try:
                result=await asyncio.to_thread(fetch_latest_release,self.update_repository,self.current_version)
                self.update_state=result
                return {'ok':True,**self._update_status()}
            except Exception as e:
                self.update_state={'state':'error','latest':None,'release_url':None,'message':short_error(e)}
                return {'ok':False,**self._update_status()}
            finally:
                self.last_update_check=time.monotonic()

    async def _update_loop(self):
        # No network traffic before a publisher or user chooses a public repository.
        await asyncio.sleep(2)
        while True:
            if self.update_repository: await self.check_updates(manual=False)
            await asyncio.sleep(60)

    def _save_settings(self):
        try:
            save_audio_settings(self.settings_path,{**self.route_volumes,'auto_jack':self.auto_jack,'mute_deck_on_headphones':self.mute_deck_on_headphones})
            self.settings_error=''
        except (OSError,ValueError) as e:
            self.settings_error='No se pudo guardar volumen: '+short_error(e)

    def _close_jack(self):
        if self.jack_reader:
            try: self.jack_reader.close()
            except OSError: pass
        self.jack_reader=None
        self.jack_identity=None
        self.jack_state=None

    def _choose_policy_device(self,devices):
        eligible=[d for d in devices if d['speaker'] and d['writable']]
        if self.policy_key is None and eligible:
            self.policy_key=eligible[0]['key']
        return next((d for d in eligible if d['key']==self.policy_key),None)

    def _poll_jack(self,d):
        if not d or not self.auto_jack:
            self._close_jack()
            self.jack_error=''
            return
        identity=(d['id'],d['key'])
        if self.jack_identity!=identity:
            self._close_jack()
        if not self.jack_reader:
            if time.monotonic()<self.jack_retry: return
            try:
                confirmed,fd=open_device(d['id'])
                try:
                    if confirmed['key']!=d['key']: raise RuntimeError('El mando cambió.')
                    self.jack_reader=JackReader(d['id'],fd)
                finally: os.close(fd)
                self.jack_identity=identity
            except (OSError,ValueError,RuntimeError) as e:
                self._close_jack()
                self.jack_error='No se puede leer el jack: '+short_error(e)
                self.jack_retry=time.monotonic()+3
                return
        try:
            self.jack_state=self.jack_reader.poll()
            self.jack_error=''
            if self.task and not self.task.done() and self.audio_route=='headphones':
                consume=getattr(self.jack_reader,'consume_volume_step',None)
                step=consume() if consume else 0
                if step:
                    new_vol=safe_volume('headphones',self.route_volumes['headphones']+step)
                    if new_vol!=self.route_volumes['headphones']:
                        self.route_volumes['headphones']=new_vol
                        self._save_settings()
        except (OSError,ValueError,RuntimeError) as e:
            self._close_jack()
            self.jack_error=short_error(e)
            self.jack_retry=time.monotonic()+3

    async def _stop_stream_locked(self):
        self.stop_event.set()
        if self.task: await self.task
        self.managed_signature=None

    def _bridge_active(self):
        return bool(self.bridge_session and self.bridge_session.ready.is_set() and self.bridge_task and not self.bridge_task.done())

    async def _stop_bridge(self):
        if self.bridge_session: self.bridge_session.stop.set()
        if self.bridge_task: await self.bridge_task
        self.bridge_session=None
        self.bridge_task=None

    async def _reconcile_bridge(self,d):
        if self.effect_active: return
        session=self.bridge_session
        if session and (self.bridge_mode!='bridge' or not d or session.device['key']!=d['key'] or session.device['id']!=d['id'] or self.bridge_task.done()):
            if self.managed_signature: await self._stop_stream_locked()
            await self._stop_bridge()
            self.bridge_retry=time.monotonic()+30
            if session.error: self.bridge_message='Bluetooth de respaldo: '+session.error
        if self.bridge_mode!='bridge':
            self.bridge_message='Bluetooth normal.'
            return
        if not d:
            self.bridge_retry=0
            self.bridge_message='Esperando DualShock 4 V2 por Bluetooth.'
            return
        if self.bridge_session: 
            self.bridge_message='USB HID virtual activo.' if self._bridge_active() else 'Iniciando Bridge…'
            return
        if time.monotonic()<self.bridge_retry: return
        try:
            rd=bridge_descriptor(self.bridge_rd)
            if not os.access('/dev/uhid',os.R_OK|os.W_OK): raise OSError('Sin acceso a /dev/uhid.')
            self.bridge_session=BridgeSession(d,rd)
            self.bridge_task=asyncio.create_task(asyncio.to_thread(self.bridge_session.run))
            self.bridge_message='Iniciando Bridge…'
        except (OSError,ValueError) as e:
            self.bridge_retry=time.monotonic()+30
            self.bridge_message='Bluetooth de respaldo: '+('captura primero el descriptor USB.' if isinstance(e,FileNotFoundError) else short_error(e))

    async def configure_bridge(self,mode):
        if mode not in ('native','bridge'): return {'ok':False,'message':'Modo inválido.'}
        async with self.lock:
            try: save_audio_settings(self.bridge_settings,{'mode':mode})
            except OSError as e: return {'ok':False,'message':short_error(e)}
            self.bridge_mode=mode
            self.bridge_retry=0
            if mode=='native' and self.bridge_session:
                await self._stop_stream_locked()
                await self._stop_bridge()
            self.failed_signature=None
            self.bridge_message='Preferencia guardada.'
            return {'ok':True,'message':self.bridge_message}

    async def capture_bridge_descriptor(self):
        async with self.lock:
            try:
                size=capture_usb_descriptor(self.bridge_rd)
                self.bridge_retry=0
                return {'ok':True,'message':f'Descriptor USB guardado ({size} bytes). Desconecta el cable y conecta por Bluetooth.'}
            except (OSError,ValueError) as e: return {'ok':False,'message':short_error(e)}

    async def _reconcile_audio(self,d):
        # Called only under self.lock. Never interrupts an explicit test tone or effect.
        if self.effect_active: return
        if self.task and not self.task.done() and self.managed_signature is None: return
        route=desired_audio_route(self.auto_jack,self.speaker_on,self.jack_state) if d else None
        source,compat=self.policy_source,self.policy_compat
        if d and self._bridge_active() and self.bridge_session.device['key']==d['key']:
            route=desired_audio_route(self.auto_jack,True,self.jack_state)
            source,compat=self.bridge_session.sink+'.monitor',False
        sig=(d['id'],d['key'],route,source,compat,bool(self.mute_deck_on_headphones and route=='headphones')) if route else None
        if self.failed_signature!=sig: self.failed_signature=None
        elif sig and source.startswith('nexus_deck_bridge_') and self.failed_signature==sig and time.monotonic()>=self.bridge_audio_retry:
            self.failed_signature=None
        if self.task and not self.task.done():
            if sig==self.managed_signature: return
            await self._stop_stream_locked()
        if sig is None or sig==self.failed_signature: return
        self.managed_signature=sig
        if source.startswith('nexus_deck_bridge_'): self.bridge_audio_retry=time.monotonic()+15
        result=self._start_audio_locked(d['id'],self.route_volumes[route],True,
                    source,compat,route,100,
                    managed_signature=sig)
        if not result['ok']:
            self.message=result['message']
            self.failed_signature=sig
            self.managed_signature=None

    async def _jack_loop(self):
        # Read-only background observation; no capture until requested by policy.
        d=None
        next_scan=0
        cached_key=None
        try:
            while True:
                await asyncio.sleep(.04)
                async with self.lock:
                    if time.monotonic()>=next_scan or cached_key!=self.policy_key:
                        d=self._choose_policy_device(scan())
                        cached_key=self.policy_key
                        next_scan=time.monotonic()+.8
                    self.policy_device=d['id'] if d else None
                    self._poll_jack(d)
                    await self._reconcile_bridge(d)
                    await self._reconcile_audio(d)
        finally: self._close_jack()

    async def configure_audio(self,device=None,auto_jack=None,speaker_on=None,source=None,compatibility=None,mute_deck_on_headphones=None):
        async with self.lock:
            if (auto_jack is not None and type(auto_jack) is not bool) or (speaker_on is not None and type(speaker_on) is not bool) or (compatibility is not None and type(compatibility) is not bool) or (mute_deck_on_headphones is not None and type(mute_deck_on_headphones) is not bool) or (source is not None and not valid_source(source)):
                return {'ok':False,'message':'Configuración de audio inválida.'}
            devices=scan()
            if device is not None:
                d=next((d for d in devices if d['id']==device and d['speaker'] and d['writable']),None)
                if not d: return {'ok':False,'message':'Conecta un DualShock 4 V2 por Bluetooth.'}
                if self.policy_key!=d['key']:
                    self._close_jack()
                    self.speaker_on=False
                    self.jack_retry=0
                self.policy_key=d['key']
            else: d=self._choose_policy_device(devices)
            self.policy_device=d['id'] if d else None
            if auto_jack is not None:
                self.auto_jack=auto_jack
                self._save_settings()
            if mute_deck_on_headphones is not None:
                self.mute_deck_on_headphones=mute_deck_on_headphones
                self._save_settings()
            if speaker_on is not None:
                if speaker_on and not d: return {'ok':False,'message':'Conecta el mando primero.'}
                self.speaker_on=speaker_on
            if source is not None: self.policy_source=source
            if compatibility is not None: self.policy_compat=compatibility
            self.failed_signature=None
            self.jack_retry=0
            if not self.auto_jack: self._close_jack()
            await self._reconcile_audio(d)
            return {'ok':True,'message':'Audio configurado.'}

    def _settings(self,device):
        return self.leds.get(device['key'],{'mode':'auto','rgb':[25,110,240],'brightness':100})

    def _apply_led(self,d,settings,force=False):
        if self._bridge_active() and self.bridge_session.device['key']==d['key']: return False
        mode = settings['mode']
        if mode=='auto':
            self.applied.pop(d['key'],None)
            return False
        rgb = battery_color(d['battery']) if mode=='battery' else settings['rgb']
        if rgb is None: return False
        rgb = scaled_rgb(rgb,settings['brightness'])
        stamp = (d['id'],rgb)
        if not force and self.applied.get(d['key'])==stamp: return False
        confirmed, fd = open_device(d['id'])
        try:
            if confirmed['key']!=d['key']: raise RuntimeError('El mando cambió.')
            write(fd,feedback_packet(d['pid'],d['transport']=='Bluetooth',rgb=rgb))
        finally: os.close(fd)
        self.applied[d['key']]=stamp
        return True

    async def _battery_loop(self):
        while True:
            await asyncio.sleep(5)
            async with self.lock:
                devices=scan()
                present={d['key'] for d in devices}
                for key in list(self.applied):
                    if key not in present: self.applied.pop(key,None)
                for d in devices:
                    if self.effect_active or not d['writable'] or (self.task and not self.task.done() and d['id']==self.audio_device): continue
                    settings=self._settings(d)
                    if settings['mode']=='auto': continue
                    try: self._apply_led(d,settings)
                    except (OSError,RuntimeError,ValueError): self.applied.pop(d['key'],None)

    async def status(self):
        devices=await asyncio.to_thread(scan)
        for d in devices: d['led']=self._settings(d)
        active=bool(self.task and not self.task.done())
        return {'devices':devices, 'active':active, 'message':self.message,
                'audio_tools':audio_tools_ready(), 'audio_device':self.audio_device if active else None,
                'audio_volume':self.audio_volume,'audio_route':self.audio_route,'route_volumes':dict(self.route_volumes),'auto_jack':self.auto_jack,'mute_deck_on_headphones':self.mute_deck_on_headphones,'speaker_on':self.speaker_on,'jack_connected':self.jack_state,'jack_error':self.jack_error,'policy_device':self.policy_device,'policy_source':self.policy_source,'policy_compat':self.policy_compat,'settings_error':self.settings_error,'updates':self._update_status(),'bridge':{'mode':self.bridge_mode,'active':self._bridge_active(),'descriptor':self.bridge_rd.is_file(),'message':self.bridge_message,'sink':self.bridge_session.sink if self._bridge_active() else None}}

    async def set_led(self,device,mode,rgb,brightness):
        if mode not in ('auto','manual','battery') or not valid_rgb(rgb) or type(brightness) is not int or not 0<=brightness<=100:
            return {'ok':False,'message':'Configuración LED inválida.'}
        async with self.lock:
            if self.effect_active:
                return {'ok':False,'message':'Espera a que termine la prueba de efecto.'}
            d=next((d for d in scan() if d['id']==device),None)
            if not d: return {'ok':False,'message':'Mando desconectado.'}
            if self._bridge_active() and self.bridge_session.device['key']==d['key']: return {'ok':False,'message':'El Bridge controla la iluminación.'}
            if self.task and not self.task.done() and device==self.audio_device:
                return {'ok':False,'message':'Detén el audio antes de cambiar el modo LED.'}
            settings={'mode':mode,'rgb':list(rgb),'brightness':brightness}
            try:
                self._apply_led(d,settings,force=True)
                self.leds[d['key']]=settings
                return {'ok':True,'message':{'auto':'Modo juego: Nexus Deck no impone colores. El juego/Steam Input debe admitir LED.',
                        'manual':'Color personalizado enviado.','battery':'Modo batería: color según carga.' if d['battery'] is not None else 'Modo batería: esperando datos del mando.'}[mode]}
            except (OSError,RuntimeError,ValueError) as e: return {'ok':False,'message':str(e)}

    async def diagnostics(self):
        report={}
        devices=await asyncio.to_thread(scan,report)
        return {'message':f"HID: {report['nodes']} nodos; /dev: {report['dev_nodes']}; identificados: {report['identified']}; Sony: {len(devices)} (BT: {sum(d['transport']=='Bluetooth' for d in devices)}, USB: {sum(d['transport']=='USB' for d in devices)}); Bridge excluido: {report['bridge_hidden']}.",
                'devices':devices}

    async def list_audio_sources(self):
        try:
            monitors, error=await asyncio.to_thread(monitor_sources)
            return {'sources':monitors,'message':error or 'Fuentes actualizadas.'}
        except Exception as e:
            return {'sources':[],'message':short_error(e)}

    async def effect(self, device, action, value=0):
        fd = None
        bt = False
        pid = None
        reset = None
        async with self.lock:
            if self._bridge_active(): return {'ok':False,'message':'El Bridge controla los efectos.'}
            if self.task and not self.task.done():
                return {'ok':False,'message':'Detén el audio antes de probar efectos.'}
            if self.effect_active:
                return {'ok':False,'message':'Ya hay una prueba de efecto en curso.'}
            try:
                if action not in ('rumble','trigger') or type(value) is not int or not 0<=value<=100:
                    raise ValueError('Efecto o intensidad inválido.')
                d, fd = open_device(device)
                bt=d['transport']=='Bluetooth'; pid=d['pid']
                kwargs={'rumble':(value,value)} if action=='rumble' else {'trigger':value}
                reset={'rumble':(0,0)} if action=='rumble' else {'trigger':0}
                write(fd,feedback_packet(pid,bt,**kwargs))
                self.effect_active=True
                self.effect_stop=asyncio.Event()
                stop_event=self.effect_stop
            except Exception as e:
                if fd is not None:
                    try: os.close(fd)
                    except OSError: pass
                return {'ok':False,'message':str(e)}
        try:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=1 if action=='rumble' else 3)
            except asyncio.TimeoutError:
                pass
            return {'ok':True,'message':'Reporte enviado. Confirma el efecto en el mando.'}
        except Exception as e:
            return {'ok':False,'message':str(e)}
        finally:
            try:
                write_with_timeout(fd,feedback_packet(pid,bt,**reset),0.05)
            except (OSError,ValueError): pass
            finally:
                try: os.close(fd)
                except OSError: pass
                self.effect_active=False

    async def set_audio_volume(self,volume,route=None):
        route=route or self.audio_route
        if route not in ('speaker','headphones') or type(volume) is not int or volume!=safe_volume(route,volume):
            return {'ok':False,'message':'Volumen inválido.'}
        self.route_volumes[route]=volume
        self._save_settings()
        if route==self.audio_route: self.audio_volume=volume
        return {'ok':True,'message':'Volumen actualizado.'}

    async def start_audio(self, device, volume, live=False, source='@DEFAULT_MONITOR@', compatibility=False, route='speaker', gain=100, speaker_volume=None, headphone_volume=None):
        async with self.lock:
            if self._bridge_active(): return {'ok':False,'message':'Vuelve al modo Bluetooth normal para probar audio manual.'}
            return self._start_audio_locked(device,volume,live,source,compatibility,route,gain,speaker_volume,headphone_volume)

    def _start_audio_locked(self,device,volume,live=False,source='@DEFAULT_MONITOR@',compatibility=False,route='speaker',gain=100,speaker_volume=None,headphone_volume=None,managed_signature=None):
        if self.effect_active: return {'ok':False,'message':'Espera a que termine la prueba de efecto.'}
        if self.task and not self.task.done(): return {'ok':False,'message':'Ya se está enviando audio.'}
        if type(volume) is not int or not 0<=volume<=(HEADPHONE_MAX if route=='headphones' else SPEAKER_MAX) or type(live) is not bool or type(compatibility) is not bool or not valid_source(source):
            return {'ok':False,'message':'Parámetros de audio inválidos.'}
        if route not in ('speaker','headphones','auto') or type(gain) is not int or gain!=100:
            return {'ok':False,'message':'Salida o amplificación inválida.'}
        for r,v in (('speaker',speaker_volume),('headphones',headphone_volume)):
            if v is not None and (type(v) is not int or v!=safe_volume(r,v)):
                return {'ok':False,'message':'Volumen inválido.'}
        d=next((d for d in scan() if d['id']==device and d['speaker']),None)
        if not d: return {'ok':False,'message':'Conecta un DS4 V2 por Bluetooth.'}
        if not d['writable']: return {'ok':False,'message':'Sin permisos de escritura HID.'}
        if managed_signature is not None and d['key']!=managed_signature[1]:
            return {'ok':False,'message':'El mando cambió.'}
        self.stop_event=threading.Event()
        stop_event=self.stop_event
        if route!='auto': self.route_volumes[route]=safe_volume(route,volume)
        if speaker_volume is not None: self.route_volumes['speaker']=speaker_volume
        if headphone_volume is not None: self.route_volumes['headphones']=headphone_volume
        self.audio_volume=self.route_volumes.get(route,0)
        self.audio_route=route
        def route_report(r,v):
            self.audio_route=r
            self.audio_volume=v
        self.managed_signature=managed_signature
        self.audio_device=device
        self.message='Enviando audio experimental…'
        async def run():
            try:
                await asyncio.to_thread(audio_worker,device,volume,live,stop_event,
                    lambda msg:setattr(self,'message',msg),source,not compatibility,
                    lambda:self.audio_volume,d['key'],route,gain,lambda r:self.route_volumes[r],route_report,
                    mute_deck_reader=lambda:self.mute_deck_on_headphones)
                self.message='Audio detenido.'
            except Exception as e: self.message='Error de audio: '+str(e)
            finally:
                self.audio_device=None
                if managed_signature is not None and not stop_event.is_set():
                    self.failed_signature=managed_signature
                if compatibility: self.applied.pop(d['key'],None)
        self.task=asyncio.create_task(run())
        return {'ok':True,'message':self.message}

    async def stop_audio(self):
        async with self.lock:
            if self._bridge_active():
                return {'ok':False,'message':'Selecciona Bluetooth normal para detener el audio del Bridge.'}
            self.auto_jack=False
            self.speaker_on=False
            self._save_settings()
            self._close_jack()
            await self._stop_stream_locked()
            return {'ok':True,'message':self.message}


async def _backend(holder):
    # Older Decky Loader versions pass the Plugin class as 'self'; newer ones
    # pass an instance. In both cases the actual logic lives in a real instance.
    core=getattr(holder,'_nexus_backend',None)
    if core is None:
        core=Backend()
        await core._main()
        holder._nexus_backend=core
    return core

class Plugin:
    async def _main(self):
        await _backend(self)

    async def _unload(self):
        core=getattr(self,'_nexus_backend',None)
        if core is not None:
            try: await core._unload()
            finally: self._nexus_backend=None

    async def status(self):
        return await (await _backend(self)).status()

    async def diagnostics(self):
        return await (await _backend(self)).diagnostics()

    async def set_led(self,device,mode,rgb,brightness):
        return await (await _backend(self)).set_led(device,mode,rgb,brightness)

    async def list_audio_sources(self):
        return await (await _backend(self)).list_audio_sources()

    async def effect(self,device,action,value=0):
        return await (await _backend(self)).effect(device,action,value)

    async def set_audio_volume(self,volume,route=None):
        return await (await _backend(self)).set_audio_volume(volume,route)

    async def start_audio(self,device,volume,live=False,source='@DEFAULT_MONITOR@',compatibility=False,route='speaker',gain=100,speaker_volume=None,headphone_volume=None):
        return await (await _backend(self)).start_audio(device,volume,live,source,compatibility,route,gain,speaker_volume,headphone_volume)

    async def configure_bridge(self,mode):
        return await (await _backend(self)).configure_bridge(mode)

    async def capture_bridge_descriptor(self):
        return await (await _backend(self)).capture_bridge_descriptor()

    async def configure_updates(self,repository):
        return await (await _backend(self)).configure_updates(repository)

    async def check_updates(self):
        return await (await _backend(self)).check_updates()

    async def configure_audio(self,device=None,auto_jack=None,speaker_on=None,source=None,compatibility=None,mute_deck_on_headphones=None):
        return await (await _backend(self)).configure_audio(device,auto_jack,speaker_on,source,compatibility,mute_deck_on_headphones)

    async def stop_audio(self):
        return await (await _backend(self)).stop_audio()

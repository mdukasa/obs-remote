"""Listen on the phone: stream what OBS plays for monitoring to the app (Windows only, standard library).

OBS plays every source set to "Monitor Only" or "Monitor and Output" on its monitoring device
(Settings > Audio > Advanced). This module records OBS's own sound with WASAPI process loopback, which takes
it before Windows' volume and mute: the phone hears it even while the PC's speakers are muted or turned down,
and hears nothing else the PC plays. Where Windows can't do that (before Windows 10 2004), it records the
monitoring device instead, which the PC's mute silences. Either way the sound becomes 24 kHz mono 16-bit PCM
for each phone that's listening. Capture runs only while at least one phone listens.
"""
import array
import base64
import ctypes
import hashlib
import json
import queue
import struct
import subprocess
import threading
import time
import uuid
from ctypes import POINTER, byref, c_int, c_int64, c_uint32, c_void_p, c_wchar_p

import autofix

RATE = 24000      # what the phone gets: 24 kHz mono s16le, 48 KB/s
CHUNK = 960       # 40 ms per piece sent to a phone
LOCK = threading.Lock()
LISTENERS = set()  # one queue per phone
STATE = {"device": None, "error": None}


class GUID(ctypes.Structure):
    _fields_ = [("b", ctypes.c_ubyte * 16)]


def guid(s):
    g = GUID()
    ctypes.memmove(byref(g), uuid.UUID(s).bytes_le, 16)
    return g


CLSID_MMDeviceEnumerator = guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_IMMDeviceEnumerator = guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_IAudioClient = guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2")
IID_IAudioCaptureClient = guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317")
CLSCTX_ALL = 0x17
LOOPBACK = 0x00020000
EVENTCALLBACK = 0x00040000
AUTOCONVERTPCM = 0x80000000
SILENT = 0x2
IID_IUnknown = guid("00000000-0000-0000-C000-000000000046")
IID_IAgileObject = guid("94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90")
IID_IActivateAudioInterfaceCompletionHandler = guid("41D949AB-9862-444A-80F6-C261334DA5EB")


def vcall(obj, index, argtypes=(), *args, restype=ctypes.HRESULT):
    """Call method number `index` of a COM object's vtable. HRESULT failures raise OSError."""
    vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    return ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)(vtbl[index])(obj, *args)


def release(obj):
    if obj and obj.value:
        vcall(obj, 2, restype=ctypes.c_ulong)


class Loopback:
    """WASAPI loopback recording of one render device ("default" = Windows' default playback device)."""

    def __init__(self, device_id):
        self.ole = ctypes.OleDLL("ole32")
        self.ole.CoInitializeEx(None, 0)  # multithreaded apartment for this thread
        self.enum, self.dev, self.client, self.cap = c_void_p(), c_void_p(), c_void_p(), c_void_p()
        try:
            self.ole.CoCreateInstance(byref(CLSID_MMDeviceEnumerator), None, CLSCTX_ALL,
                                      byref(IID_IMMDeviceEnumerator), byref(self.enum))
            if not device_id or device_id == "default":
                vcall(self.enum, 4, (c_int, c_int, POINTER(c_void_p)), 0, 0, byref(self.dev))  # eRender, eConsole
            else:
                vcall(self.enum, 5, (c_wchar_p, POINTER(c_void_p)), device_id, byref(self.dev))
            vcall(self.dev, 3, (POINTER(GUID), c_uint32, c_void_p, POINTER(c_void_p)),
                  byref(IID_IAudioClient), CLSCTX_ALL, None, byref(self.client))
            fmt = c_void_p()
            vcall(self.client, 8, (POINTER(c_void_p),), byref(fmt))  # GetMixFormat
            try:
                raw = ctypes.string_at(fmt, 40)
                tag, self.channels, self.rate, _, self.align, bits = struct.unpack_from("<HHIIHH", raw)
                sub = struct.unpack_from("<I", raw, 24)[0] if tag == 0xFFFE else tag
                self.kind = "f" if sub == 3 and bits == 32 else {16: "h", 32: "i"}.get(bits) if sub == 1 else None
                if not self.kind:
                    raise OSError(f"unsupported sound format (tag {sub}, {bits} bit)")
                vcall(self.client, 3, (c_int, c_uint32, c_int64, c_int64, c_void_p, c_void_p),
                      0, LOOPBACK, 2_000_000, 0, fmt, None)  # shared mode, 200 ms buffer
            finally:
                self.ole.CoTaskMemFree(fmt)
            vcall(self.client, 14, (POINTER(GUID), POINTER(c_void_p)), byref(IID_IAudioCaptureClient), byref(self.cap))
            vcall(self.client, 10)  # Start
        except Exception:
            self.close()
            raise
        self.pos = 0.0  # resampler position, carried between packets
        self.step = self.rate / RATE

    def read(self):
        """Everything recorded since the last call, as 24 kHz mono floats. Empty while nothing plays."""
        out = []
        size, data, frames, flags = c_uint32(), c_void_p(), c_uint32(), c_uint32()
        while True:
            vcall(self.cap, 5, (POINTER(c_uint32),), byref(size))  # GetNextPacketSize
            if not size.value:
                return out
            vcall(self.cap, 3, (POINTER(c_void_p), POINTER(c_uint32), POINTER(c_uint32), c_void_p, c_void_p),
                  byref(data), byref(frames), byref(flags), None, None)
            n = frames.value
            try:
                if flags.value & SILENT or not data.value:
                    mono = [0.0] * n
                else:
                    a = array.array(self.kind, ctypes.string_at(data, n * self.align))
                    scale = {"f": 1.0, "h": 1 / 32768, "i": 1 / 2147483648}[self.kind]
                    ch = self.channels
                    if ch == 1:
                        mono = [v * scale for v in a]
                    else:  # average the first two channels
                        mono = [(l + r) * 0.5 * scale for l, r in zip(a[0::ch], a[1::ch])]
            finally:
                vcall(self.cap, 4, (c_uint32,), n)  # ReleaseBuffer
            # resample by averaging each output sample's span (a plain box filter: fine for monitoring)
            p, step, m = self.pos, self.step, len(mono)
            while p + step <= m:
                i, j = int(p), int(p + step)
                seg = mono[i:j] or [mono[i]]
                out.append(sum(seg) / len(seg))
                p += step
            self.pos = p - m

    def close(self):
        if self.client.value:
            try:
                vcall(self.client, 11)  # Stop
            except OSError:
                pass
        for o in (self.cap, self.client, self.dev, self.enum):
            release(o)
        self.cap = self.client = self.dev = self.enum = c_void_p()
        if getattr(self, "event", None):
            ctypes.windll.kernel32.CloseHandle(c_void_p(self.event))
            self.event = None


class _BlobVariant(ctypes.Structure):
    """A PROPVARIANT holding a blob (VT_BLOB): how process loopback's AUDIOCLIENT_ACTIVATION_PARAMS are passed."""
    _fields_ = [("vt", ctypes.c_ushort), ("reserved", ctypes.c_ushort * 3), ("size", c_uint32), ("pad", c_uint32),
                ("data", c_void_p)]


class _CompletionHandler:
    """The smallest COM object ActivateAudioInterfaceAsync accepts: IActivateAudioInterfaceCompletionHandler,
    free-threaded (IAgileObject). Windows calls ActivateCompleted on a thread of its own."""
    QI = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, POINTER(GUID), POINTER(c_void_p))
    REF = ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)
    DONE = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, c_void_p)
    KNOWN = {bytes(i.b) for i in (IID_IUnknown, IID_IAgileObject, IID_IActivateAudioInterfaceCompletionHandler)}

    def __init__(self):
        self.done = threading.Event()

        def qi(this, riid, out):
            if bytes(riid.contents.b) in self.KNOWN:
                out[0] = this
                return 0
            out[0] = None
            return -2147467262  # E_NOINTERFACE

        def completed(this, op):
            self.done.set()
            return 0
        # kept on self: Windows holds raw pointers to these while it uses the object
        self.fns = (self.QI(qi), self.REF(lambda this: 1), self.REF(lambda this: 1), self.DONE(completed))
        self.vtbl = (c_void_p * 4)(*(ctypes.cast(f, c_void_p) for f in self.fns))
        self.obj = (c_void_p * 1)(ctypes.addressof(self.vtbl))
        self.ptr = c_void_p(ctypes.addressof(self.obj))


class ProcessLoopback(Loopback):
    """WASAPI process loopback: the sound one process and its children play, before Windows' volume and mute.
    Asked for as 48 kHz stereo 16-bit (Windows converts); read() and close() are Loopback's."""

    def __init__(self, pid):
        self.ole = ctypes.OleDLL("ole32")
        self.ole.CoInitializeEx(None, 0)
        self.enum, self.dev, self.client, self.cap, self.event = c_void_p(), c_void_p(), c_void_p(), c_void_p(), None
        try:
            # AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK, the pid, PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE
            params = (ctypes.c_ubyte * 12)(*struct.pack("<iIi", 1, pid, 0))
            prop = _BlobVariant(vt=65, size=12, data=ctypes.cast(params, c_void_p))
            handler, op = _CompletionHandler(), c_void_p()
            ctypes.OleDLL("mmdevapi").ActivateAudioInterfaceAsync(
                c_wchar_p(r"VAD\Process_Loopback"), byref(IID_IAudioClient), byref(prop), handler.ptr, byref(op))
            try:
                if not handler.done.wait(5):
                    raise OSError("Windows didn't start recording OBS's sound")
                hr, unk = ctypes.HRESULT(), c_void_p()
                vcall(op, 3, (POINTER(ctypes.HRESULT), POINTER(c_void_p)), byref(hr), byref(unk))  # GetActivateResult
            finally:
                release(op)
            if hr.value < 0 or not unk.value:
                raise OSError(f"Windows couldn't record OBS's sound (0x{hr.value & 0xFFFFFFFF:08X})")
            self.client = unk
            self.channels, self.rate, self.align, self.kind = 2, 48000, 4, "h"
            fmt = ctypes.create_string_buffer(struct.pack("<HHIIHHH", 1, 2, 48000, 48000 * 4, 4, 16, 0), 18)
            vcall(self.client, 3, (c_int, c_uint32, c_int64, c_int64, c_void_p, c_void_p),
                  0, LOOPBACK | EVENTCALLBACK | AUTOCONVERTPCM, 2_000_000, 0, fmt, None)  # shared, 200 ms buffer
            # process loopback only runs in event mode; nothing waits on the event, read() polls as before
            self.event = ctypes.windll.kernel32.CreateEventW(None, 0, 0, None)
            vcall(self.client, 13, (c_void_p,), c_void_p(self.event))  # SetEventHandle
            vcall(self.client, 14, (POINTER(GUID), POINTER(c_void_p)), byref(IID_IAudioCaptureClient), byref(self.cap))
            vcall(self.client, 10)  # Start
        except Exception:
            self.close()
            raise
        self.pos = 0.0
        self.step = self.rate / RATE


def obs_pid():
    """The running obs64.exe; when there are two (one stuck closing), the one with a visible window."""
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq obs64.exe", "/NH", "/FO", "CSV"], capture_output=True,
                         text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    rows = (line.strip().strip('"').split('","') for line in out.splitlines())
    pids = [int(f[1]) for f in rows if len(f) > 1 and f[0].lower() == "obs64.exe" and f[1].isdigit()]
    if len(pids) > 1:
        shown = set()

        def each(hwnd, _):
            if ctypes.windll.user32.IsWindowVisible(hwnd):
                p = ctypes.c_ulong()
                ctypes.windll.user32.GetWindowThreadProcessId(hwnd, byref(p))
                shown.add(p.value)
            return True
        ctypes.windll.user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, c_void_p, c_void_p)(each), None)
        pids.sort(key=lambda p: p not in shown)
    return pids[0] if pids else None


def open_capture(dev_id):
    """OBS's own sound where Windows can (the PC's volume and mute don't touch it), else the monitoring device."""
    pid = obs_pid()
    if pid:
        try:
            return ProcessLoopback(pid)
        except OSError:
            pass  # no process loopback before Windows 10 2004
    return Loopback(dev_id)


def obs_password():
    with open(autofix.WS_CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    return cfg, (cfg.get("server_password", "") if cfg.get("auth_required", True) else None)


def key_ok(key):
    """The page sends base64(sha256("obs-remote-listen:" + OBS websocket password)), so only people who know
    the password can listen, and the password itself never crosses the network."""
    try:
        _, pw = obs_password()
    except OSError:
        return False
    if pw is None:
        return True
    want = base64.b64encode(hashlib.sha256(("obs-remote-listen:" + pw).encode()).digest()).decode()
    return bool(key) and key == want


def monitoring_device():
    """OBS's monitoring device (id, name) from the current profile, asked over obs-websocket."""
    cfg, pw = obs_password()
    obs = autofix.OBS("127.0.0.1", int(cfg.get("server_port", 4455)), pw or "")
    try:
        get = lambda n: obs.call("GetProfileParameter", {"parameterCategory": "Audio", "parameterName": n})
        dev_id = get("MonitoringDeviceId").get("parameterValue") or "default"
        name = get("MonitoringDeviceName").get("parameterValue") or "Default"
        return dev_id, name
    finally:
        obs.close()


def pump():
    """Capture thread: runs while anyone listens, fans 40 ms pieces out to every listener."""
    cap = None
    try:
        dev_id, STATE["device"] = monitoring_device()
        cap = open_capture(dev_id)
        STATE["error"] = None
        buf, start, sent = [], time.monotonic(), 0
        while True:
            with LOCK:
                if not LISTENERS:
                    return
            buf += cap.read()
            # While nothing plays, loopback delivers nothing: fill with silence so phones keep a steady clock.
            due = int((time.monotonic() - start) * RATE)
            if sent + len(buf) < due - CHUNK * 3:
                buf += [0.0] * (due - CHUNK - sent - len(buf))
            while len(buf) >= CHUNK:
                piece, buf = buf[:CHUNK], buf[CHUNK:]
                pcm = array.array("h", (max(-32768, min(32767, int(v * 32767))) for v in piece)).tobytes()
                sent += CHUNK
                with LOCK:
                    for q in LISTENERS:
                        try:
                            q.put_nowait(pcm)
                        except queue.Full:  # a phone that can't keep up skips audio rather than lagging
                            pass
            time.sleep(0.01)
    except Exception as e:
        STATE["error"] = str(e) or type(e).__name__
        with LOCK:
            for q in LISTENERS:
                q.put_nowait(None)
    finally:
        if cap:
            cap.close()
        with LOCK:
            STATE["thread"] = None
            if LISTENERS and not STATE["error"]:  # someone joined while we were stopping
                start_pump()


def start_pump():
    if not STATE.get("thread"):
        STATE["thread"] = threading.Thread(target=pump, daemon=True)
        STATE["thread"].start()


def subscribe():
    q = queue.Queue(maxsize=25)  # 1 s
    with LOCK:
        LISTENERS.add(q)
        STATE["error"] = None
        start_pump()
    return q


def unsubscribe(q):
    with LOCK:
        LISTENERS.discard(q)

"""Read-only Zoom MS-Plus SysEx client over WinMM (ctypes, no dependencies).
Only commands on the READ_ONLY allowlist can be sent; anything else raises."""
import ctypes, ctypes.wintypes as W, time, threading

wm = ctypes.WinDLL('winmm')
MAXPNAMELEN = 32


class MIDIINCAPS(ctypes.Structure):
    _fields_ = [('wMid', W.WORD), ('wPid', W.WORD), ('vDriverVersion', W.UINT),
                ('szPname', W.WCHAR * MAXPNAMELEN), ('dwSupport', W.DWORD)]


class MIDIOUTCAPS(ctypes.Structure):
    _fields_ = [('wMid', W.WORD), ('wPid', W.WORD), ('vDriverVersion', W.UINT),
                ('szPname', W.WCHAR * MAXPNAMELEN), ('wTechnology', W.WORD), ('wVoices', W.WORD),
                ('wNotes', W.WORD), ('wChannelMask', W.WORD), ('dwSupport', W.DWORD)]


class MIDIHDR(ctypes.Structure):
    pass


MIDIHDR._fields_ = [('lpData', ctypes.c_void_p), ('dwBufferLength', W.DWORD), ('dwBytesRecorded', W.DWORD),
                    ('dwUser', ctypes.c_void_p), ('dwFlags', W.DWORD), ('lpNext', ctypes.c_void_p),
                    ('reserved', ctypes.c_void_p), ('dwOffset', W.DWORD), ('dwReserved', ctypes.c_void_p * 8)]

MIM_LONGDATA = 0x3C4
CALLBACK_FUNCTION = 0x30000
MidiInProc = ctypes.WINFUNCTYPE(None, W.HANDLE, W.UINT, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)


def devices():
    ins, outs = [], []
    for i in range(wm.midiInGetNumDevs()):
        c = MIDIINCAPS(); wm.midiInGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c)); ins.append(c.szPname)
    for i in range(wm.midiOutGetNumDevs()):
        c = MIDIOUTCAPS(); wm.midiOutGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c)); outs.append(c.szPname)
    return ins, outs


# Exact command prefixes (bytes after F0 52 00 <dev>) that are permitted. Everything here only reads.
READ_ONLY = {
    (0x60, 0x05),  # file op status
    (0x60, 0x11),  # filesystem info
    (0x60, 0x21),  # close a handle we opened
    (0x60, 0x22),  # read chunk from open handle
    (0x60, 0x25), (0x60, 0x26), (0x60, 0x27),  # find first / next / close
    (0x60, 0x28),  # file length
    (0x60, 0x29),  # disk usage
    (0x60, 0x30),  # raw SPI flash read
}


class Zoom:
    def __init__(self, match='ZOOM'):
        ins, outs = devices()
        ii = [i for i, n in enumerate(ins) if match.lower() in n.lower()]
        oo = [i for i, n in enumerate(outs) if match.lower() in n.lower()]
        if not ii or not oo: raise RuntimeError('pedal not found; in=%r out=%r' % (ins, outs))
        self.hin, self.hout = W.HANDLE(), W.HANDLE()
        self.q, self.cv = [], threading.Condition()
        self._cb = MidiInProc(self._on)
        self.bufs = []
        if wm.midiInOpen(ctypes.byref(self.hin), ii[0], self._cb, 0, CALLBACK_FUNCTION): raise RuntimeError('midiInOpen')
        if wm.midiOutOpen(ctypes.byref(self.hout), oo[0], 0, 0, 0): raise RuntimeError('midiOutOpen')
        for _ in range(8): self._add_buf()
        wm.midiInStart(self.hin)
        self.dev = None

    def _add_buf(self, h=None):
        if h is None:
            mem = ctypes.create_string_buffer(65536); h = MIDIHDR(); h.lpData = ctypes.cast(mem, ctypes.c_void_p); h.dwBufferLength = 65536
            self.bufs.append((mem, h))
            wm.midiInPrepareHeader(self.hin, ctypes.byref(h), ctypes.sizeof(h))
        wm.midiInAddBuffer(self.hin, ctypes.byref(h), ctypes.sizeof(h))

    def _on(self, h, msg, inst, p1, p2):
        if msg != MIM_LONGDATA: return
        hdr = MIDIHDR.from_address(p1)
        data = ctypes.string_at(hdr.lpData, hdr.dwBytesRecorded)
        if data:
            with self.cv: self.q.append(data); self.cv.notify_all()
            threading.Thread(target=self._readd, args=(p1,), daemon=True).start()

    def _readd(self, p1):
        for mem, h in self.bufs:
            if ctypes.addressof(h) == p1: h.dwBytesRecorded = 0; wm.midiInAddBuffer(self.hin, ctypes.byref(h), ctypes.sizeof(h))

    def _send_raw(self, msg):
        b = ctypes.create_string_buffer(bytes(msg), len(msg)); h = MIDIHDR()
        h.lpData = ctypes.cast(b, ctypes.c_void_p); h.dwBufferLength = len(msg)
        wm.midiOutPrepareHeader(self.hout, ctypes.byref(h), ctypes.sizeof(h))
        wm.midiOutLongMsg(self.hout, ctypes.byref(h), ctypes.sizeof(h))
        while not (h.dwFlags & 1): time.sleep(0.001)
        wm.midiOutUnprepareHeader(self.hout, ctypes.byref(h), ctypes.sizeof(h))

    def recv(self, timeout=2.0, pred=lambda m: True):
        end = time.time() + timeout
        with self.cv:
            while True:
                for i, m in enumerate(self.q):
                    if pred(m): return self.q.pop(i)
                r = end - time.time()
                if r <= 0: return None
                self.cv.wait(r)

    def identity(self):
        self._send_raw([0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7])
        r = self.recv(2, lambda m: m[:5] == b'\xf0\x7e\x00\x06\x02' or (len(m) > 4 and m[1] == 0x7E and m[3] == 6))
        if r and len(r) > 7: self.dev = r[6]  # family byte, e.g. 0x6E for MS-Plus
        return r

    def cmd(self, body, timeout=3.0):
        body = list(body)
        if tuple(body[:2]) not in READ_ONLY: raise PermissionError('not on read-only allowlist: %r' % body[:2])
        with self.cv: self.q.clear()
        self._send_raw([0xF0, 0x52, 0x00, self.dev] + body + [0xF7])
        return self.recv(timeout, lambda m: m[:4] == bytes([0xF0, 0x52, 0x00, self.dev]))

    def open_read(self, name, timeout=3.0):
        """60 20 with flags forced to 0: firmware takes the lookup-only path (bit 0 would create/truncate)."""
        if name.upper() == 'G6.ZUF': raise PermissionError('G6.ZUF redirects writes into RAM; never opened')
        nm = list(name.encode('ascii'))[:12]; nm += [0] * (13 - len(nm))
        body = [0x60, 0x20] + [0] * 5 + [0] * 5 + nm
        with self.cv: self.q.clear()
        self._send_raw([0xF0, 0x52, 0x00, self.dev] + body + [0xF7])
        return self.recv(timeout, lambda m: m[:4] == bytes([0xF0, 0x52, 0x00, self.dev]))

    def close(self):
        wm.midiInStop(self.hin); wm.midiInReset(self.hin)
        for mem, h in self.bufs: wm.midiInUnprepareHeader(self.hin, ctypes.byref(h), ctypes.sizeof(h))
        wm.midiInClose(self.hin); wm.midiOutClose(self.hout)


if __name__ == '__main__':
    i, o = devices(); print('IN ', i); print('OUT', o)

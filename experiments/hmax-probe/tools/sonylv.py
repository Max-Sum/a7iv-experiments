"""sonylv: grab Sony live-view JPEGs over PTP/IP (camera-local port tunnelled over SSH to 127.0.0.1:15740).
usage: python3 sonylv.py out_prefix [count]"""
import socket, struct, sys, uuid
H = ('127.0.0.1', 15740)
def rx(s, n):
    b = b''
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c: raise EOFError
        b += c
    return b
def pkt(s):
    ln, ty = struct.unpack('<II', rx(s, 8)); return ty, rx(s, ln - 8)
class Cam:
    def __init__(s):
        s.c = socket.create_connection(H, 10); s.c.settimeout(15)
        pl = uuid.uuid4().bytes + 'hp\0'.encode('utf-16le') + struct.pack('<I', 0x10000)
        s.c.send(struct.pack('<II', 8 + len(pl), 1) + pl)
        ty, b = pkt(s.c); assert ty == 2, ty
        cn = struct.unpack('<I', b[:4])[0]
        s.e = socket.create_connection(H, 10)
        s.e.send(struct.pack('<III', 12, 3, cn)); ty, _ = pkt(s.e); assert ty == 4, ty
        s.tid = 0
    def op(s, code, *p, data=None):
        s.tid += 1
        s.c.send(struct.pack('<IIIHI', 18 + 4 * len(p), 6, 2 if data else 1, code, s.tid) + b''.join(struct.pack('<I', x) for x in p))
        if data is not None:
            s.c.send(struct.pack('<IIIQ', 20, 9, s.tid, len(data)))
            s.c.send(struct.pack('<III', 12 + len(data), 12, s.tid) + data)
        out = b''
        while True:
            ty, b = pkt(s.c)
            if ty == 9: continue
            if ty in (10, 12): out += b[4:]; continue
            if ty == 7: return struct.unpack('<H', b[:2])[0], out
def main():
    pre = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    c = Cam(); print('open', hex(c.op(0x1002, 1)[0]))
    for ph in (1, 2):
        print('sdio', ph, hex(c.op(0x9201, ph, 0, 0)[0]))
    print('extinfo', hex(c.op(0x9202, 0x12c, 0)[0]))
    print('sdio 3', hex(c.op(0x9201, 3, 0, 0)[0]))
    got = 0
    for i in range(n * 10):
        r, d = c.op(0x1009, 0xFFFFC002)
        j = d.find(b'\xff\xd8')
        if r == 0x2001 and j >= 0:
            open(f'{pre}{got}.jpg', 'wb').write(d[j:d.rfind(b'\xff\xd9') + 2]); got += 1
            if got == n: break
        else:
            import time; time.sleep(0.3)
    print('frames', got)
main()

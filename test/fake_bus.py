#!/usr/bin/env python3
"""Emulator bus Dynamixel Protocol 2.0 untuk menguji baca_present_current.py tanpa robot.

20 XM430 (ID 1-20) + OpenCR (ID 200) di port serial virtual (pty). Emulator hanya memegang
sisi master pty, jadi pengecekan "port dipakai proses lain" tidak terpicu olehnya:

    python3 test/fake_bus.py /tmp/robot 0 &      # 0 = daya servo mati, 1 = nyala
    python3 baca_present_current.py --port /tmp/robot --nyalakan-daya --durasi 3

ID 7 menjawab dengan bit alert; ID 5 selalu raw -3 (= -8,07 mA) untuk cek konversi bertanda.
"""
import errno
import math
import os
import select
import sys
import time
import tty
from dynamixel_sdk.protocol2_packet_handler import Protocol2PacketHandler

crc = Protocol2PacketHandler().updateCRC
power = int(sys.argv[2]) if len(sys.argv) > 2 else 0
master, slave = os.openpty()
tty.setraw(slave)
link = sys.argv[1]
if os.path.lexists(link):
    os.remove(link)
os.symlink(os.ttyname(slave), link)
os.close(slave)          # klien membuka sisi slave sendiri lewat symlink


def baca():
    if not select.select([master], [], [], 0.01)[0]:
        return b''
    try:
        return os.read(master, 4096)
    except OSError as e:
        if e.errno == errno.EIO:     # belum ada klien yang membuka slave
            time.sleep(0.01)
            return b''
        raise
t0 = time.monotonic()


def stuff(b):
    out = bytearray()
    for i, x in enumerate(b):
        out.append(x)
        if i >= 2 and b[i - 2:i + 1] == b'\xff\xff\xfd':
            out.append(0xfd)
    return bytes(out)


def status(dxl_id, err, params=b''):
    body = stuff(bytes([0x55, err]) + params)
    n = len(body) + 2
    pkt = bytes([0xff, 0xff, 0xfd, 0x00, dxl_id, n & 0xff, n >> 8]) + body
    c = crc(0, pkt, len(pkt))
    os.write(master, pkt + bytes([c & 0xff, c >> 8]))


def current(i):
    if i == 5:
        return -3 & 0xffff
    return (int(200 * math.sin(time.monotonic() - t0 + i)) - 50) & 0xffff


def alive(i):
    return i == 200 or (power and 1 <= i <= 20)


buf = bytearray()
while True:
    buf += baca()
    k = buf.find(b'\xff\xff\xfd\x00')
    if k < 0 or len(buf) < k + 7:
        continue
    buf = buf[k:]
    n = buf[5] | buf[6] << 8
    if len(buf) < 7 + n:
        continue
    pkt = bytes(buf[:7 + n])
    buf = buf[7 + n:]
    raw = pkt[7:-2].replace(b'\xff\xff\xfd\xfd', b'\xff\xff\xfd')
    dxl_id, inst, prm = pkt[4], raw[0], raw[1:]
    if inst == 0x01 and alive(dxl_id):
        status(dxl_id, 0x80 if dxl_id == 7 else 0, bytes([0x06, 0x04, 46]))   # model 1030
    elif inst == 0x03 and dxl_id == 200:
        if (prm[0] | prm[1] << 8) == 24:
            power = prm[2]
        status(200, 0)
    elif inst == 0x82 and dxl_id == 0xfe:
        addr, ln = prm[0] | prm[1] << 8, prm[2] | prm[3] << 8
        for i in prm[4:]:
            if alive(i) and addr == 126 and ln == 2:
                v = current(i)
                status(i, 0x80 if i == 7 else 0, bytes([v & 0xff, v >> 8]))

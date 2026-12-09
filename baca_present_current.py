#!/usr/bin/env python3
"""
Baca Present Current 20 servo XM430-W350 pada robot OP3 lewat U2D2.

- Protokol 2.0, Sync Read alamat 126 (2 byte) untuk ID 1-20 sekaligus.
- Satuan: 1 LSB = 2,69 mA, nilai signed (two's complement) -> bisa negatif.
  Sumber: e-Manual ROBOTIS XM430-W350 dan XM430-W350.device di RobotisSoccer2Yaw.
- Hasil: tampilan ringkas di terminal + berkas CSV (waktu, raw, mA per servo).

PENTING: jalankan saat op3_manager TIDAK jalan. Satu port U2D2 hanya bisa
dipakai satu program; kalau op3_manager aktif, paket keduanya akan bertabrakan.

Syarat:
    source /opt/ros/jazzy/setup.bash      # dynamixel_sdk sudah ikut ROS 2 Jazzy
    (tanpa ROS: python3 -m venv v && v/bin/pip install dynamixel-sdk)

Pemakaian:
    python3 baca_present_current.py                      # default /dev/ttyUSB0, 2 Mbps, 50 Hz
    python3 baca_present_current.py --nyalakan-daya      # bila daya servo mati (op3_manager belum pernah jalan)
    python3 baca_present_current.py --hz 100 --durasi 30
    python3 baca_present_current.py --ids 1-6,19,20 --csv lengan.csv
Hentikan dengan Ctrl+C; ringkasan min/rata-rata/maks tiap servo akan dicetak.
"""

import argparse
import csv
import os
import sys
import time
from datetime import datetime

try:
    from dynamixel_sdk import COMM_SUCCESS, GroupSyncRead, PacketHandler, PortHandler
except ImportError:
    print("[GAGAL] Modul dynamixel_sdk tidak ditemukan.")
    print("        Di robot (ROS 2 Jazzy): source /opt/ros/jazzy/setup.bash lalu jalankan lagi.")
    print("        Tanpa ROS: python3 -m venv v && v/bin/pip install dynamixel-sdk, "
          "lalu jalankan dengan v/bin/python3.")
    sys.exit(1)

ADDR_PRESENT_CURRENT = 126
LEN_PRESENT_CURRENT = 2
MA_PER_LSB = 2.69
PROTOCOL = 2.0
ID_OPENCR = 200            # OpenCR / sub-controller di bus yang sama
ADDR_DXL_POWER = 24        # dynamixel_power (OPEN-CR.device), 1 = daya servo nyala

# Nama sendi sesuai op3_manager/config/OP3.robot
NAMA_SENDI = {
    1: "r_sho_pitch", 2: "l_sho_pitch", 3: "r_sho_roll", 4: "l_sho_roll",
    5: "r_el", 6: "l_el", 7: "r_hip_yaw", 8: "l_hip_yaw",
    9: "r_hip_roll", 10: "l_hip_roll", 11: "r_hip_pitch", 12: "l_hip_pitch",
    13: "r_knee", 14: "l_knee", 15: "r_ank_pitch", 16: "l_ank_pitch",
    17: "r_ank_roll", 18: "l_ank_roll", 19: "head_pan", 20: "head_tilt",
}


def raw_ke_signed(raw):
    """Nilai 2 byte dari servo -> int16 bertanda (two's complement)."""
    raw &= 0xFFFF
    return raw - 0x10000 if raw & 0x8000 else raw


def raw_ke_ma(raw):
    return raw_ke_signed(raw) * MA_PER_LSB


def urai_ids(teks):
    """'1-6,19,20' -> [1,2,3,4,5,6,19,20]"""
    hasil = []
    for bagian in teks.split(","):
        bagian = bagian.strip()
        if not bagian:
            continue
        if "-" in bagian:
            a, b = bagian.split("-", 1)
            hasil.extend(range(int(a), int(b) + 1))
        else:
            hasil.append(int(bagian))
    for i in hasil:
        if not 0 <= i <= 252:
            raise ValueError(f"ID {i} di luar rentang 0-252")
    return sorted(set(hasil))


def pemakai_port(nama):
    """Daftar (pid, perintah) proses lain yang sedang membuka port ini (dibaca dari /proc)."""
    try:
        target = os.path.realpath(nama)
    except OSError:
        return []
    hasil = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == os.getpid():
            continue
        try:
            fds = os.listdir(f"/proc/{pid}/fd")
        except OSError:
            continue          # proses milik user lain / sudah selesai
        for fd in fds:
            try:
                if os.readlink(f"/proc/{pid}/fd/{fd}") == target:
                    with open(f"/proc/{pid}/cmdline", "rb") as fc:
                        cmd = fc.read().replace(b"\0", b" ").decode(errors="replace").strip()
                    hasil.append((int(pid), cmd[:80]))
                    break
            except OSError:
                continue
    return hasil


def buka_port(nama, baud):
    port = PortHandler(nama)
    try:
        terbuka = port.openPort()
    except Exception as e:  # pyserial melempar exception bila port tidak ada / tanpa izin
        terbuka = False
        print(f"[GAGAL] {e}")
    if not terbuka:
        print(f"[GAGAL] Tidak bisa membuka {nama}.")
        print("        Cek: U2D2 tercolok? nama port benar (ls /dev/ttyUSB*)? "
              "user masuk grup dialout? op3_manager masih jalan?")
        sys.exit(1)
    if not port.setBaudRate(baud):
        print(f"[GAGAL] Tidak bisa mengatur baud {baud} pada {nama}.")
        port.closePort()
        sys.exit(1)
    print(f"[OK] Port {nama} terbuka, baud {baud}.")
    return port


def cek_latency(nama_port):
    """FTDI default 16 ms membuat Sync Read lambat; ROBOTIS menyarankan 1 ms."""
    berkas = f"/sys/bus/usb-serial/devices/{os.path.basename(nama_port)}/latency_timer"
    try:
        with open(berkas) as fl:
            nilai = int(fl.read().strip())
    except (OSError, ValueError):
        return
    if nilai > 1:
        print(f"[PERINGATAN] latency_timer {os.path.basename(nama_port)} = {nilai} ms, laju baca bisa "
              f"tidak tercapai. Perbaiki: echo 1 | sudo tee {berkas}")
    else:
        print(f"[OK] latency_timer {nilai} ms.")


def nyalakan_daya(port, paket):
    """Tulis dynamixel_power = 1 ke ID 200, seperti op3_manager saat start."""
    hasil, err = paket.write1ByteTxRx(port, ID_OPENCR, ADDR_DXL_POWER, 1)
    if hasil != COMM_SUCCESS:
        print(f"[PERINGATAN] Gagal menyalakan daya servo lewat ID {ID_OPENCR}: "
              f"{paket.getTxRxResult(hasil)}")
        return
    print(f"[OK] Daya servo dinyalakan (ID {ID_OPENCR} alamat {ADDR_DXL_POWER} = 1). Torsi tetap mati.")
    time.sleep(1.0)   # beri waktu servo menyala sebelum di-ping


def cek_servo(port, paket, ids):
    """Ping tiap ID; kembalikan daftar ID yang menjawab."""
    hidup = []
    for i in ids:
        model, hasil, err = paket.ping(port, i)
        if hasil == COMM_SUCCESS:
            hidup.append(i)
            if err != 0:
                # Bit alert (hardware error) tetap menjawab, arusnya tetap bisa dibaca.
                print(f"[PERINGATAN] ID {i:2d} ({NAMA_SENDI.get(i, '?')}) menjawab dengan status error: "
                      f"{paket.getRxPacketError(err)}")
        else:
            print(f"[PERINGATAN] ID {i:2d} ({NAMA_SENDI.get(i, '?')}) tidak menjawab ping: "
                  f"{paket.getTxRxResult(hasil)}")
    print(f"[OK] {len(hidup)} dari {len(ids)} servo menjawab.")
    return hidup


def main():
    ap = argparse.ArgumentParser(description="Baca Present Current servo XM430 OP3 (Sync Read).")
    ap.add_argument("--port", default="/dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=2000000)
    ap.add_argument("--ids", default="1-20", help="contoh: 1-20 atau 1-6,19,20")
    ap.add_argument("--hz", type=float, default=50.0, help="laju baca (default 50 Hz)")
    ap.add_argument("--durasi", type=float, default=0.0, help="detik; 0 = sampai Ctrl+C")
    ap.add_argument("--csv", default="", help="nama berkas CSV (default otomatis)")
    ap.add_argument("--tampil", type=float, default=0.5, help="selang cetak ke terminal, detik")
    ap.add_argument("--nyalakan-daya", action="store_true",
                    help="nyalakan daya servo lewat OpenCR/sub-controller (ID 200 alamat 24) sebelum membaca")
    args = ap.parse_args()

    try:
        ids = urai_ids(args.ids)
    except ValueError as e:
        print(f"[GAGAL] Argumen --ids tidak valid: {e}")
        sys.exit(1)
    if args.hz <= 0:
        print("[GAGAL] --hz harus lebih dari 0.")
        sys.exit(1)

    print("[INFO] Pastikan op3_manager TIDAK sedang jalan (port U2D2 hanya untuk satu program).")
    lain = pemakai_port(args.port)
    if lain:
        # Linux tidak mengunci port serial: dua program bisa membukanya bersamaan dan paket
        # keduanya bertabrakan di bus (gerakan robot bisa terganggu). Jadi tolak di sini.
        print(f"[GAGAL] {args.port} sedang dipakai proses lain:")
        for pid, cmd in lain:
            print(f"        PID {pid}: {cmd}")
        print("        Hentikan dulu proses itu. Untuk merekam arus saat robot bergerak, pakai "
              "rekam_arus_ros.py (lewat op3_manager).")
        sys.exit(1)
    port = buka_port(args.port, args.baud)
    paket = PacketHandler(PROTOCOL)
    cek_latency(args.port)

    try:
        if args.nyalakan_daya:
            nyalakan_daya(port, paket)
        hidup = cek_servo(port, paket, ids)
    except KeyboardInterrupt:
        print("\n[INFO] Dihentikan pengguna.")
        port.closePort()
        sys.exit(1)
    if not hidup:
        print("[GAGAL] Tidak ada servo yang menjawab. Kemungkinan daya servo mati: coba "
              "--nyalakan-daya. Cek juga kabel bus dan baud.")
        port.closePort()
        sys.exit(1)

    sync = GroupSyncRead(port, paket, ADDR_PRESENT_CURRENT, LEN_PRESENT_CURRENT)
    for i in hidup:
        if not sync.addParam(i):
            print(f"[GAGAL] addParam ID {i} ditolak.")
            port.closePort()
            sys.exit(1)

    nama_csv = args.csv or f"present_current_{datetime.now():%Y%m%d_%H%M%S}.csv"
    f = open(nama_csv, "w", newline="")
    tulis = csv.writer(f)
    kepala = ["t_s", "sukses"]
    for i in hidup:
        kepala += [f"id{i}_{NAMA_SENDI.get(i, 'x')}_raw", f"id{i}_{NAMA_SENDI.get(i, 'x')}_mA"]
    tulis.writerow(kepala)
    print(f"[OK] Mencatat ke {os.path.abspath(nama_csv)} pada {args.hz:g} Hz. Ctrl+C untuk berhenti.")

    periode = 1.0 / args.hz
    stat = {i: [float("inf"), float("-inf"), 0.0, 0] for i in hidup}  # min, maks, jumlah, n
    n_siklus = n_gagal = n_telat = 0
    t0 = time.monotonic()
    t_berikut = t0
    t_cetak = t0

    try:
        while True:
            sekarang = time.monotonic()
            if args.durasi > 0 and sekarang - t0 >= args.durasi:
                break

            hasil = sync.txRxPacket()
            t_rel = time.monotonic() - t0
            n_siklus += 1
            baris = [f"{t_rel:.4f}", int(hasil == COMM_SUCCESS)]
            nilai_ma = {}
            if hasil != COMM_SUCCESS:
                n_gagal += 1
            for i in hidup:
                if hasil == COMM_SUCCESS and sync.isAvailable(i, ADDR_PRESENT_CURRENT, LEN_PRESENT_CURRENT):
                    raw = sync.getData(i, ADDR_PRESENT_CURRENT, LEN_PRESENT_CURRENT)
                    ma = raw_ke_ma(raw)
                    nilai_ma[i] = ma
                    s = stat[i]
                    s[0] = min(s[0], ma); s[1] = max(s[1], ma); s[2] += ma; s[3] += 1
                    baris += [raw_ke_signed(raw), f"{ma:.2f}"]
                else:
                    baris += ["", ""]
            tulis.writerow(baris)

            if time.monotonic() - t_cetak >= args.tampil:
                t_cetak = time.monotonic()
                if nilai_ma:
                    isi = "  ".join(f"{i}:{nilai_ma[i]:7.1f}" for i in hidup if i in nilai_ma)
                    print(f"t={t_rel:7.2f}s  [mA]  {isi}")
                else:
                    print(f"t={t_rel:7.2f}s  [GAGAL baca] {paket.getTxRxResult(hasil)}")

            t_berikut += periode
            tunggu = t_berikut - time.monotonic()
            if tunggu > 0:
                time.sleep(tunggu)
            else:
                n_telat += 1
                t_berikut = time.monotonic()
    except KeyboardInterrupt:
        print("\n[INFO] Dihentikan pengguna.")
    finally:
        f.close()
        port.closePort()

    durasi = time.monotonic() - t0
    print("\n===== Ringkasan =====")
    print(f"Siklus: {n_siklus}, gagal Sync Read: {n_gagal} "
          f"({(100.0 * n_gagal / n_siklus) if n_siklus else 0:.2f}%), "
          f"laju nyata: {(n_siklus / durasi) if durasi > 0 else 0:.1f} Hz, siklus telat: {n_telat}")
    print(f"{'ID':>3} {'sendi':<12} {'min mA':>9} {'rata mA':>9} {'maks mA':>9} {'n':>7}")
    for i in hidup:
        mn, mx, jml, n = stat[i]
        if n:
            print(f"{i:>3} {NAMA_SENDI.get(i, '?'):<12} {mn:9.1f} {jml / n:9.1f} {mx:9.1f} {n:7d}")
        else:
            print(f"{i:>3} {NAMA_SENDI.get(i, '?'):<12} {'-':>9} {'-':>9} {'-':>9} {0:7d}")
    print(f"CSV: {os.path.abspath(nama_csv)}")


if __name__ == "__main__":
    main()

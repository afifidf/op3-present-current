#!/usr/bin/env python3
"""
Rekam arus 20 servo OP3 saat robot bergerak, lewat op3_manager (tanpa membuka U2D2).

op3_manager tetap satu-satunya master bus. Syaratnya `present_current` ditambahkan ke daftar
item baca servo di op3_manager/config/OP3.robot (lihat README). robotis_controller lalu
membaca register 126 dalam Bulk Read yang sama dan menerbitkannya di
/robotis/present_joint_states sebagai `effort`:

    effort = raw / torque_to_current_value_ratio        (XM430-W350.device: 149.795386991)
    arus mA = raw * 2.69 = effort * 149.795386991 * 2.69

Tanpa `present_current` di OP3.robot, `effort` tetap 0 untuk semua sendi; skrip ini memberi
peringatan bila begitu.

Pemakaian (di robot, setelah bringup op3_manager jalan):
    source /opt/ros/jazzy/setup.bash        # plus setup.bash workspace robot
    python3 rekam_arus_ros.py --durasi 60
    python3 rekam_arus_ros.py --csv jalan.csv --tampil 1
Hentikan dengan Ctrl+C; ringkasan min/rata-rata/maks tiap sendi dicetak.
"""

import argparse
import csv
import os
import sys
import time
from datetime import datetime

try:
    import rclpy
    from rclpy.qos import QoSProfile, ReliabilityPolicy
    from sensor_msgs.msg import JointState
except ImportError:
    print("[GAGAL] rclpy tidak ditemukan. Jalankan dulu: source /opt/ros/jazzy/setup.bash")
    sys.exit(1)

MA_PER_LSB = 2.69
TORQUE_TO_CURRENT = 149.795386991     # torque_to_current_value_ratio di XM430-W350.device
NAMA_SENDI = [
    "r_sho_pitch", "l_sho_pitch", "r_sho_roll", "l_sho_roll", "r_el", "l_el",
    "r_hip_yaw", "l_hip_yaw", "r_hip_roll", "l_hip_roll", "r_hip_pitch", "l_hip_pitch",
    "r_knee", "l_knee", "r_ank_pitch", "l_ank_pitch", "r_ank_roll", "l_ank_roll",
    "head_pan", "head_tilt",
]


def effort_ke_ma(effort):
    # Dibulatkan ke raw int16 dulu supaya sama persis dengan pembacaan langsung lewat U2D2.
    return round(effort * TORQUE_TO_CURRENT) * MA_PER_LSB


def main():
    ap = argparse.ArgumentParser(description="Rekam arus servo OP3 dari /robotis/present_joint_states.")
    ap.add_argument("--topik", default="/robotis/present_joint_states")
    ap.add_argument("--durasi", type=float, default=0.0, help="detik; 0 = sampai Ctrl+C")
    ap.add_argument("--csv", default="", help="nama berkas CSV (default otomatis)")
    ap.add_argument("--tampil", type=float, default=0.5, help="selang cetak ke terminal, detik")
    args = ap.parse_args()

    rclpy.init()
    node = rclpy.create_node("rekam_arus_servo")
    qos = QoSProfile(depth=50, reliability=ReliabilityPolicy.RELIABLE)

    nama_csv = args.csv or f"arus_ros_{datetime.now():%Y%m%d_%H%M%S}.csv"
    f = open(nama_csv, "w", newline="")
    tulis = csv.writer(f)
    tulis.writerow(["t_s", "stamp_s"] + [f"{j}_mA" for j in NAMA_SENDI])

    stat = {j: [float("inf"), float("-inf"), 0.0, 0] for j in NAMA_SENDI}
    st = {"n": 0, "semua_nol": 0, "t_cetak": 0.0, "terakhir": None}
    t0 = time.monotonic()

    def cb(msg):
        t = time.monotonic() - t0
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        if len(msg.effort) != len(msg.name):
            return
        nilai = {n: effort_ke_ma(e) for n, e in zip(msg.name, msg.effort)}
        st["n"] += 1
        if all(v == 0.0 for v in nilai.values()):
            st["semua_nol"] += 1
        baris = [f"{t:.4f}", f"{stamp:.6f}"]
        for j in NAMA_SENDI:
            if j in nilai:
                v = nilai[j]
                s = stat[j]
                s[0] = min(s[0], v); s[1] = max(s[1], v); s[2] += v; s[3] += 1
                baris.append(f"{v:.2f}")
            else:
                baris.append("")
        tulis.writerow(baris)
        st["terakhir"] = nilai

    node.create_subscription(JointState, args.topik, cb, qos)
    print(f"[OK] Mendengarkan {args.topik}, mencatat ke {os.path.abspath(nama_csv)}. Ctrl+C untuk berhenti.")

    peringatan_nol = False
    try:
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.05)
            sekarang = time.monotonic()
            if args.durasi > 0 and sekarang - t0 >= args.durasi:
                break
            if sekarang - st["t_cetak"] >= args.tampil:
                st["t_cetak"] = sekarang
                if st["terakhir"] is None:
                    if sekarang - t0 > 3.0:
                        print(f"[MENUNGGU] Belum ada pesan di {args.topik}. op3_manager sudah jalan? "
                              "ROS_DOMAIN_ID sama?")
                else:
                    isi = "  ".join(f"{k}:{st['terakhir'][j]:7.1f}"
                                    for k, j in enumerate(NAMA_SENDI, 1) if j in st["terakhir"])
                    print(f"t={sekarang - t0:7.2f}s  [mA]  {isi}")
            if not peringatan_nol and st["n"] >= 50 and st["semua_nol"] == st["n"]:
                peringatan_nol = True
                print("[PERINGATAN] Semua arus 0 di setiap pesan. Kemungkinan present_current belum "
                      "ada di OP3.robot (lihat README), atau torsi servo mati.")
    except KeyboardInterrupt:
        print("\n[INFO] Dihentikan pengguna.")
    finally:
        f.close()
        node.destroy_node()
        rclpy.try_shutdown()

    durasi = time.monotonic() - t0
    print("\n===== Ringkasan =====")
    print(f"Pesan: {st['n']}, laju rata-rata: {(st['n'] / durasi) if durasi > 0 else 0:.1f} Hz, "
          f"pesan semua-nol: {st['semua_nol']}")
    print(f"{'ID':>3} {'sendi':<12} {'min mA':>9} {'rata mA':>9} {'maks mA':>9} {'n':>7}")
    for k, j in enumerate(NAMA_SENDI, 1):
        mn, mx, jml, n = stat[j]
        if n:
            print(f"{k:>3} {j:<12} {mn:9.1f} {jml / n:9.1f} {mx:9.1f} {n:7d}")
        else:
            print(f"{k:>3} {j:<12} {'-':>9} {'-':>9} {'-':>9} {0:7d}")
    print(f"CSV: {os.path.abspath(nama_csv)}")


if __name__ == "__main__":
    main()

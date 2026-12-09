# op3-present-current

Skrip ini membaca arus dari register *Present Current* pada 20 servo XM430-W350 di ROBOTIS OP3 melalui U2D2. Pembacaan menggunakan Sync Read pada Dynamixel Protocol 2.0. Register ini berada di alamat 126 dan berisi bilangan bulat bertanda berukuran 2 byte dengan skala 2,69 mA per LSB.

Skrip menampilkan hasil pembacaan secara langsung di terminal dan mencatat waktu, nilai mentah, serta arus dalam mA untuk setiap servo ke berkas CSV. Saat berhenti, skrip menampilkan arus minimum, rata-rata, dan maksimum tiap servo.

## Persyaratan

- Gunakan Python 3 dengan `dynamixel_sdk`. Pada robot dengan ROS 2 Jazzy, paket ini sudah disertakan dalam ROS. Jalankan `source /opt/ros/jazzy/setup.bash`. Jika menggunakan Python tanpa ROS, buat lingkungan virtual dengan `python3 -m venv v && v/bin/pip install dynamixel-sdk` karena Ubuntu 24.04 memblokir pemasangan langsung dengan `pip install`.
- Hubungkan U2D2 ke bus servo.
- Pastikan `op3_manager` **sudah berhenti**. Hanya satu program yang boleh menggunakan port U2D2 pada satu waktu.
- Pastikan daya servo menyala. Saat mulai berjalan, `op3_manager` biasanya menyalakan daya servo melalui OpenCR (ID 200, alamat 24). Jika `op3_manager` belum dijalankan sejak OpenCR dinyalakan, tambahkan `--nyalakan-daya`. Torsi servo tetap nonaktif.
- Atur pewaktu latensi FTDI ke nilai yang disarankan, yaitu 1 ms, dengan perintah `echo 1 | sudo tee /sys/bus/usb-serial/devices/ttyUSB0/latency_timer`. Skrip memberi peringatan jika nilainya lebih tinggi.

## Penggunaan

```bash
python3 baca_present_current.py                      # /dev/ttyUSB0, 2 Mbps, ID 1–20, 50 Hz
python3 baca_present_current.py --hz 100 --durasi 30
python3 baca_present_current.py --ids 1-6,19,20 --csv lengan.csv
python3 baca_present_current.py --nyalakan-daya       # nyalakan daya servo terlebih dahulu
```

| Opsi | Nilai bawaan | Keterangan |
|---|---|---|
| `--port` | `/dev/ttyUSB0` | Port serial U2D2 |
| `--baud` | `2000000` | Laju baud bus |
| `--ids` | `1-20` | ID servo, misalnya `1-6,19,20` |
| `--hz` | `50` | Frekuensi pembacaan dalam Hz |
| `--durasi` | `0` | Durasi dalam detik. Nilai 0 berarti pembacaan berlangsung sampai Ctrl+C ditekan |
| `--csv` | Otomatis (`present_current_<time>.csv`) | Berkas keluaran |
| `--tampil` | `0.5` | Selang waktu antartampilan di terminal, dalam detik |
| `--nyalakan-daya` | Nonaktif | Menulis nilai 1 ke alamat 24 pada ID 200 untuk menyalakan daya servo sebelum pembacaan |

Nama sendi mengikuti `op3_manager/config/OP3.robot`, mulai dari `r_sho_pitch` (ID 1) hingga `head_tilt` (ID 20).

## Merekam arus saat robot bergerak

`baca_present_current.py` membuka port U2D2 secara langsung, sehingga skrip ini hanya dapat berjalan saat `op3_manager` berhenti. Dalam kondisi ini, torsi servo nonaktif dan sendi robot bebas bergerak. Skrip menolak berjalan jika proses lain sudah menggunakan port tersebut. Linux tidak mengunci port serial, sehingga dua program yang mengakses bus yang sama dapat mengirim perintah yang saling bertabrakan dan mengganggu gerakan robot.

Untuk merekam arus saat robot berdiri atau berjalan, gunakan `op3_manager` sebagai satu-satunya pengendali bus.

1. Tambahkan `present_current` ke daftar parameter Bulk Read untuk 20 servo di `op3_manager/config/OP3.robot`, lalu kompilasi ulang dan jalankan kembali `op3_manager`. Ikuti langkah di bagian [Memasang patch OP3.robot](#memasang-patch-op3robot).

   Setelah itu, `robotis_controller` membaca register 126 dalam operasi Bulk Read yang sama. XM430 menggunakan pengalamatan tidak langsung, sehingga pembacaan ini menambah 2 byte per servo. Pengendali memublikasikan hasilnya pada topik `/robotis/present_joint_states` dalam kolom `effort`. Nilainya adalah nilai mentah dibagi 149.795386991, sesuai dengan `torque_to_current_value_ratio` di `XM430-W350.device`.

2. Jalankan skrip pencatat ROS saat sistem kendali robot sedang berjalan.

   ```bash
   source /opt/ros/jazzy/setup.bash
   python3 rekam_arus_ros.py --durasi 60 --csv jalan.csv
   ```

   Skrip mengonversi `effort` kembali ke mA dengan rumus `round(effort * 149.795386991) * 2.69`, mencatat hasil beserta cap waktu pesan ke berkas CSV, lalu menampilkan arus minimum, rata-rata, dan maksimum tiap servo. Jika semua nilai tetap 0, skrip memperingatkan bahwa `present_current` mungkin belum tercantum di `OP3.robot`.

### Memasang patch OP3.robot

Jalankan perintah berikut di NUC robot. Ganti `~/RobotisSoccer2Yaw` dengan lokasi ruang kerja ROS 2 pada robot.

1. Salin repositori ini ke NUC.

   ```bash
   git clone https://github.com/afifidf/op3-present-current.git ~/op3-present-current
   ```

2. Masuk ke direktori ROBOTIS-OP3 di ruang kerja, lalu buat salinan cadangan berkas asli.

   ```bash
   cd ~/RobotisSoccer2Yaw/src/ROBOTIS-OP3
   cp op3_manager/config/OP3.robot op3_manager/config/OP3.robot.bak
   ```

3. Uji apakah patch dapat diterapkan tanpa mengubah berkas.

   ```bash
   patch -p1 --dry-run < ~/op3-present-current/robot/OP3.robot.present_current.patch
   ```

   Lanjutkan ke pemasangan patch jika muncul `checking file op3_manager/config/OP3.robot` tanpa pesan `FAILED`.

4. Terapkan patch dan pastikan ada 20 baris yang memuat `present_current`.

   ```bash
   patch -p1 < ~/op3-present-current/robot/OP3.robot.present_current.patch
   grep -c present_current op3_manager/config/OP3.robot      # hasilnya harus 20
   ```

   Jika pengujian pada langkah 3 gagal karena berkas `OP3.robot` pada robot berbeda dari berkas acuan patch, tambahkan `present_current` dengan perintah `sed` berikut, lalu ulangi pemeriksaan dengan `grep`.

   ```bash
   sed -i -E '/^dynamixel .*XM430-W350/ s/position_d_gain\s*$/position_d_gain, present_current/' \
       op3_manager/config/OP3.robot
   ```

5. Kompilasi ulang `op3_manager`. Langkah ini diperlukan karena berkas peluncuran membaca salinan `OP3.robot` di `install/share`. Perubahan di `src` baru digunakan setelah kompilasi ulang.

   ```bash
   cd ~/RobotisSoccer2Yaw
   colcon build --packages-select op3_manager
   source install/setup.bash
   ```

6. Sangga robot, jalankan sistem kendali seperti biasa, lalu periksa apakah data arus sudah diterima.

   ```bash
   ros2 topic echo /robotis/present_joint_states --once --field effort
   ```

   Jika setidaknya satu nilai berbeda dari 0, patch sudah aktif.

Untuk membatalkan perubahan, jalankan perintah berikut dari direktori ROBOTIS-OP3, lalu ulangi kompilasi pada langkah 5.

```bash
cp op3_manager/config/OP3.robot.bak op3_manager/config/OP3.robot
```

Sebelum menjalankan gerakan berjalan, periksa siklus kendali setelah perubahan ini. Perhatikan apakah `op3_manager` memberi peringatan bahwa siklus terlalu lama. Pada 2 Mbps, tambahan 40 byte per siklus diperkirakan memerlukan sekitar 0,2 ms. Waktu tambahan ini belum diukur pada robot.

Jika servo mengembalikan status kesalahan, misalnya peringatan perangkat keras, skrip tetap membaca data servo dan menampilkan peringatan.

## Hasil pengujian simulasi

- `test/fake_bus.py` menyimulasikan bus Protocol 2.0 (20 servo XM430 dan perangkat dengan ID 200) melalui terminal semu (PTY). Dengan ROS 2 Jazzy dan `dynamixel_sdk` versi 4.0.3, Sync Read berhasil pada seluruh 20 servo di 50 Hz dan pada sebagian servo di 100 Hz tanpa kegagalan pembacaan. Skrip mengonversi nilai bertanda dengan benar. Saat daya mati, port tidak ditemukan, atau port sedang digunakan, skrip berhenti dan menampilkan pesan yang menjelaskan penyebabnya.
- `test/fake_joint_states.py` memublikasikan pesan pada topik `/robotis/present_joint_states` dengan frekuensi 125 Hz. Nilai `effort` dikodekan dengan cara yang sama seperti pada `robotis_controller`. Skrip `rekam_arus_ros.py` berhasil memperoleh kembali nilai arus dalam mA secara tepat dan memberi peringatan jika semua nilai `effort` bernilai 0 atau jika tidak ada pesan yang diterima.

Kedua skrip belum diuji pada robot fisik.

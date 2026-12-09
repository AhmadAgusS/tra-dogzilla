# DOGZILLA Agrotour

Robot pemandu kebun Kelompok 1 TRA UNEJ mengikuti rute, menerima permintaan tanaman, lalu membacakan narasi di tujuan. Tahap ini menyimulasikan perjalanan dengan ROS 2 Humble dan Python 3.10, tanpa robot. Koordinat contoh belum berasal dari survei kebun.

## Struktur

- `src/robot_master/` memuat mesin keadaan (FSM), pembaca data, pengendali, adaptor ROS, server navigasi tiruan, dan tes.
- `src/robot_bringup/` memuat konfigurasi, data contoh, dan peluncur.
- `src/robot_navigation/config/` memuat parameter Nav2, Collision Monitor, dan SLAM Toolbox.
- `src/robot_voice/` dan `src/robot_perception/` menampung kerangka tahap berikutnya.
- `docker/` memuat image Humble multi-arsitektur untuk simulasi di laptop Linux dan CI. Image ini belum dipakai di Pi 5 lab karena ruang disk yang tersisa sekitar 1,2 GB. `.github/workflows/` memuat CI.
- [Arsitektur](docs/architecture.md) menjelaskan alur. [Kontrak ROS](docs/ros2_contract.md) merinci topik, aksi, parameter dan data.

## Menjalankan di Windows (run.ps1)

Buka Docker Desktop, lalu jalankan dari PowerShell di folder proyek. Bangun ulang image setelah mengubah kode agar tes memakai versi terbaru.

```powershell
.\run.ps1 build
.\run.ps1 test
```

| Perintah | Fungsi |
|---|---|
| `run` (bawaan) | Menjalankan simulasi. Argumen launch dapat diteruskan, misalnya `.\run.ps1 run use_fake_nav2:=true`. |
| `build` | Membangun image dari kode saat ini. |
| `test` | Menjalankan tes dan menampilkan hasil terperinci. |
| `lint` | Memeriksa gaya kode dan docstring Python. |
| `shell` | Membuka Bash di dalam image. |

Jika PowerShell memblokir skrip, jalankan `powershell -ExecutionPolicy Bypass -File .\run.ps1 test` untuk satu proses. Jika ingin mengatur kebijakan akun secara permanen, tersedia pilihan `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Menjalankan simulasi

Dari root proyek pada host Linux dengan Docker, buka terminal pertama.

```sh
docker build -f docker/Dockerfile -t dogzilla-agrotour:humble .
docker run --rm -it --network host --ipc host dogzilla-agrotour:humble
```

Di terminal kedua, dengarkan konfirmasi dan narasi sebelum mengirim permintaan.

```sh
docker run --rm -it --network host --ipc host dogzilla-agrotour:humble \
  ros2 topic echo /robot/tts_feedback
```

Di terminal ketiga, kirim satu permintaan setelah server navigasi tiruan siap.

```sh
docker run --rm -it --network host --ipc host dogzilla-agrotour:humble \
  ros2 topic pub --once /target_plant std_msgs/msg/String "{data: cabai_rawit}"
```

Konfirmasi menyebut cabai rawit. Sesudah aksi berhasil, narasi memuat teks contoh `BELUM DIISI`. Untuk simulasi berhenti di tengah perjalanan, kirim `berhenti` pada topik yang sama. Tur dimulai setelah master menemukan server navigasi. Jika suatu titik tur gagal, master mencoba titik yang sama setiap `tour_retry_s` detik (bawaan 5.0).

## Robot lab

Container `yahboomtechnology/ros-humble:3.8` pada robot memakai `ROS_DOMAIN_ID=12`. Agar node di laptop dapat melihat topik robot, gunakan domain yang sama, misalnya dengan menambahkan `-e ROS_DOMAIN_ID=12` pada `docker run`. Koneksi laptop ke robot belum diuji.

Container robot belum memuat Nav2 (termasuk `nav2_msgs`) dan SLAM Toolbox. Karena `master_fsm_node` membutuhkan `nav2_msgs`, node itu belum bisa dijalankan di sana. Laptop menjalankan master, SLAM Toolbox, Nav2 dan Collision Monitor. Robot menjalankan driver gerak dan LiDAR. Ikuti [panduan koneksi dan navigasi laptop](docs/laptop_robot.md) sebelum mengirim tujuan.

## Tes logika murni

Dari root proyek pada shell Linux dengan Python 3.10 dan pytest terpasang:

```sh
PYTHONPATH=src/robot_master python -m pytest src/robot_master/test -q
```

## Tahapan

| Tahap | Lingkup | Status |
|---|---|---|
| 1 | Fondasi paket, Docker dan CI | Sedang dikerjakan |
| 2 | Master FSM dan simulasi navigasi | Sedang dikerjakan |
| 3 | Suara, intent dan sintesis ucapan | Direncanakan |
| 4 | Persepsi warna opsional | Direncanakan |
| 5 | Pemetaan, navigasi dan keselamatan gerak | Sedang disiapkan |
| 6 | Integrasi dan evaluasi lapangan | Direncanakan |

## Kredit

Kebutuhan tur dan kontrak ROS berasal dari proposal Kelompok 1. Platform robot menggunakan [Yahboom DOGZILLA](https://github.com/YahboomTechnology/DOGZILLA). Kode referensi Kelompok 2, `dogzilla-auto.py`, memuat deteksi warna, geometri scan dan pola keamanan yang direncanakan untuk tahap 4 dan 5. Kode tersebut belum disalin.

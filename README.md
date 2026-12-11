# DOGZILLA Agrotour

Robot pemandu kebun Kelompok 1 TRA UNEJ mengikuti rute, menerima permintaan tanaman, lalu membacakan narasi di tujuan. Tahap ini menyimulasikan perjalanan dengan ROS 2 Humble dan Python 3.10, tanpa robot. Koordinat contoh belum berasal dari survei kebun.

## Struktur

- `src/robot_master/` memuat mesin keadaan (FSM), pembaca data, pengendali, adaptor ROS, server navigasi tiruan, dan tes.
- `src/robot_bridge/` memuat watchdog perintah dan odometri perkiraan di robot.
- `src/robot_bringup/` memuat konfigurasi, data contoh, dan peluncur.
- `src/robot_navigation/config/` memuat parameter Nav2, Collision Monitor, dan SLAM Toolbox.
- `src/robot_voice/` memuat ASR lokal/online berbasis VAD dan pemetaan alias ke `/target_plant`; `src/robot_perception/` menampung kerangka tahap berikutnya.
- `docker/` memuat image Humble multi-arsitektur untuk simulasi di laptop Linux dan CI. Image ini belum dipakai di Pi 5 lab karena ruang disk yang tersisa sekitar 1,2 GB. `.github/workflows/` memuat CI.
- [Arsitektur](docs/architecture.md) menjelaskan alur. [Kontrak ROS](docs/ros2_contract.md) merinci topik, aksi, parameter dan data.
- [Panduan voice command](docs/robot_voice.md) menjelaskan demo Docker dari root, perintah uji, TTS Windows, dan batasan input mikrofon.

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

Di terminal simulasi lain, jalankan `.\run.ps1 listen` untuk mendengarkan ucapan, lalu `.\run.ps1 say cabai_rawit` atau `.\run.ps1 say berhenti` untuk menerbitkan satu permintaan.

Untuk demo lewat PowerShell dari root, jalankan `.\run.ps1 run`, lalu `.\run.ps1 listen` di terminal kedua agar respons master dibacakan oleh Windows. Uji perintah dengan `.\run.ps1 say cabai_rawit`. Input mikrofon belum diteruskan ke container Docker Desktop Windows; lihat [panduan voice](docs/robot_voice.md).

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

Untuk demonstrasi lokal dengan LiDAR, jalankan `ros2 launch robot_bridge robot_bridge.launch.py checkpoint_enabled:=true` di robot setelah mengikuti [prosedur checkpoint A–G](docs/laptop_robot.md#checkpoint-lokal). Mode ini mulai terkunci dan memakai guard yang sama. Hentikan Nav2 dan penerbit gerak lain lebih dahulu. Mode bridge biasa tetap menjadi bawaan.

Robot nyata menggunakan ROS 2 Humble di Ubuntu WSL2 pada laptop. Container Yahboom di robot menjalankan LiDAR, driver gerak, watchdog 0,5 detik, dan odometri dari perintah. Laptop menormalkan scan, menyediakan TF LiDAR, dan menjalankan SLAM Toolbox, Nav2, Collision Monitor serta master opsional. Sebelum mengirim tujuan, ikuti [panduan instalasi dan uji kaki terangkat](docs/laptop_robot.md).

## Tes logika murni
Dari root proyek pada shell Linux dengan Python 3.10 dan pytest terpasang:

```sh
PYTHONPATH=src/robot_master python -m pytest src/robot_master/test -q
```


## Link Video Testing Robot
```sh
https://drive.google.com/drive/folders/1SWpNyWl5vt3wNwlOXv2XZL14ayYT2nws?usp=sharing
```

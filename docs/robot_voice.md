# Voice command DOGZILLA dari Docker

Panduan demo dari root repo menggunakan Docker untuk ROS 2, mikrofon laptop sebagai input, dan speaker laptop untuk output suara. Tidak perlu menjalankan node ROS secara manual.

## Cara kerja demo

1. `run.ps1 run` menjalankan master dan fake Nav2 di Docker.
2. `run.ps1 voice` menangkap ucapan di Windows host (Docker Desktop tidak meneruskan mikrofon langsung), mengenali ucapan dengan ASR, memerlukan wake phrase, lalu mengirim kunci tanaman ke ROS di Docker.
3. Master memproses tanaman dan menerbitkan respons teks, contohnya “Baik, mari ikuti saya menuju tanaman cabai rawit.”
4. `run.ps1 listen` membaca respons topic itu dan mengucapkannya lewat speaker Windows.

Suara keluar menggunakan TTS Windows, bukan speaker fisik robot. Gunakan Windows PowerShell 5.1 untuk perintah `listen` yang memakai `System.Speech`.

## Jalankan voice di Docker Linux (Raspberry Pi)

Di Raspberry Pi yang menjalankan Docker Engine, ROS tetap berjalan di container; tidak perlu memasang atau men-source ROS di host. Image perlu dibangun ulang setelah perubahan kode atau dependency:

```bash
docker build -f docker/Dockerfile -t dogzilla-agrotour:humble .
```

Teruskan perangkat audio host ke container dan aktifkan voice node:

```bash
docker run --rm -it --network host --ipc host \
  --device /dev/snd \
  -v dogzilla-whisper-cache:/root/.cache/huggingface \
  dogzilla-agrotour:humble \
  ros2 launch robot_bringup full_system.launch.py \
  voice_enabled:=true use_fake_nav2:=true
```

Image memasang PyAudio, WebRTC VAD, dan faster-whisper. Model ASR lokal memakai `tiny` agar lebih sesuai untuk Raspberry Pi; unduhan model pertama kali memerlukan jaringan dan cache disimpan pada volume Docker. Build berikutnya memakai cache Docker; jangan menambahkan `--no-cache` untuk perubahan kode biasa. Selama `package.xml` tidak berubah, pembaruan source hanya membangun ulang workspace. Pastikan `/dev/snd` tersedia di host. `use_fake_nav2:=true` hanya untuk simulasi; gunakan `false` hanya jika satu server Nav2 nyata sudah berjalan dan dapat ditemukan pada network ROS yang sama. Jangan jalankan fake Nav2 bersamaan dengan server lain yang juga menyediakan `/navigate_to_pose`.

## Persiapan

Pastikan Docker Desktop aktif dan buka PowerShell di root repo. Pasang Python 3 yang tersedia sebagai perintah `python`, lalu dependency host untuk mikrofon, VAD, dan ASR:

```powershell
python -m pip install pyaudio webrtcvad faster-whisper
```

Lalu build image (atau build ulang setelah kode berubah):

```powershell
.\run.ps1 build
```

ASR lokal memakai model `tiny` secara default pada host bridge. Unduhan model pertama kali memerlukan jaringan. Pastikan Docker Desktop mengizinkan komunikasi ROS antar-container melalui network host; `run.ps1` memakai `--network host` seperti perintah simulasi yang sudah ada.

## Jalankan demo — 3 terminal

Semua terminal harus berada di folder root repo.

### Terminal 1: sistem ROS di Docker

```powershell
.\run.ps1 run
```

Biarkan tetap berjalan. Sistem memakai database contoh berisi alias seperti `cabe`, `cabe rawit`, dan `tomat`, serta fake Nav2 untuk simulasi.

### Terminal 2: respons suara melalui speaker laptop

```powershell
.\run.ps1 listen
```

Terminal ini menunggu teks dari `/robot/tts_feedback`, menampilkannya, lalu membacakannya. Biarkan aktif selama demo.

### Terminal 3: listener mikrofon dan ASR

```powershell
.\run.ps1 voice
```

Pastikan mikrofon tidak mute dan izinkan akses mikrofon untuk Windows Terminal/PowerShell. Listener akan menampilkan hasil transkripsi dan target yang dikirim.

## Contoh ucapan

Ucapkan dengan jelas dalam satu kalimat:

> **“Hi Dogzilla, tunjukkan saya tanaman cabe.”**

Contoh lainnya:

- “Hai Dogzilla, antar saya ke cabe rawit.”
- “Hey Dogzilla, saya mau lihat tomat.”
- “Hi Dogzilla, berhenti.”

Wake phrase yang dikenali: `hi dogzilla`, `hai dogzilla`, `hey dogzilla`, termasuk bentuk transkripsi terpisah seperti `hi dog zilla`. Setelah ucapan, beri jeda supaya VAD menutup rekaman (default sekitar 900 ms hening). Listener menunggu ucapan hingga 8 detik dan membatasi satu rekaman sampai 15 detik.

Untuk tanaman cabai, log voice kira-kira:

```text
Terdengar: Hi Dogzilla, tunjukkan saya tanaman cabe
Permintaan terkirim: cabai_rawit
```

Terminal `listen` menampilkan dan membacakan respons master, kira-kira:

```text
Robot: Baik, mari ikuti saya menuju tanaman cabai rawit.
```

Master/fake Nav2 kemudian menyelesaikan simulasi navigasi. Sesampainya di tujuan, master mengeluarkan narasi tanaman sebagai teks yang juga dibacakan. Data contoh berisi sejumlah `BELUM DIISI`; isi database dengan data kebun sebelum demo presentasi.

## Tes tanpa mikrofon

Untuk memastikan TTS output berfungsi sebelum mencoba microphone, jalankan sistem dan `listen`, lalu buka PowerShell lain:

```powershell
.\run.ps1 say cabai_rawit
```

Perintah tambahan:

```powershell
.\run.ps1 say tomat
.\run.ps1 say berhenti
```

`say` menguji topic/master/TTS, bukan ASR. Perintah voice nyata tetap menggunakan bentuk kalimat dengan wake phrase melalui `run.ps1 voice`.

## Pilih perangkat mikrofon atau ASR online

Daftar perangkat input host:

```powershell
python -c "import pyaudio; p=pyaudio.PyAudio(); [print(i, p.get_device_info_by_index(i)['name']) for i in range(p.get_device_count())]"
```

Pilih indeks tertentu dengan:

```powershell
.\run.ps1 voice --mic-index 1
```

Backend lokal adalah default. Untuk memakai endpoint transkripsi online yang kompatibel OpenAI:

```powershell
$env:OPENAI_API_KEY = '<API-key>'
.\run.ps1 voice --backend online --online-url 'https://<provider>/v1/audio/transcriptions' --online-model '<model>'
```

Jangan simpan API key di file repo. Gunakan endpoint dan model dari provider yang dipilih. Backend online mengirim rekaman suara ke provider tersebut.

## Troubleshooting

| Masalah | Solusi awal |
|---|---|
| Docker image belum ada | Jalankan `.\run.ps1 build`. |
| `python` atau modul ASR tidak ditemukan | Pastikan Python tersedia sebagai `python`, lalu pasang paket dengan `python -m pip install pyaudio webrtcvad faster-whisper`. |
| Mikrofon gagal dibuka | Periksa izin mikrofon Windows, mute, indeks dengan daftar perangkat, dan apakah aplikasi lain sedang mengunci mikrofon. |
| Transkrip tidak memiliki wake phrase | Bicara dekat mikrofon dan artikulasikan “Hi Dogzilla”; transcript harus memuat salah satu variasi wake phrase yang didukung. |
| Nama tanaman tidak dikenali | Periksa aliases pada database yang dipakai. Database default ada di `src/robot_bringup/config/plants_db.example.json`. |
| Suara respons tidak terdengar | Pastikan `run.ps1 listen` berjalan di Windows PowerShell 5.1, speaker tidak mute, dan voice Windows tersedia. |
| Gagal mengirim target ke Docker/ROS | Pastikan terminal `run.ps1 run` masih hidup dan Docker Desktop host networking/discovery ROS berfungsi. |
| Narasi berisi `BELUM DIISI` | Itu placeholder di database contoh, bukan hasil ASR/TTS. Isi data tanaman untuk demo. |

Untuk memakai **speaker robot fisik**, perlu hardware audio output dan driver TTS yang berjalan di robot. Panduan ini hanya membunyikan output dari speaker laptop Windows.

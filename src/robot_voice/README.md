# robot_voice

Paket voice untuk menerima perintah tanaman melalui mikrofon. Alurnya mengikuti pola Yahboom: rekam ucapan berbasis VAD, ubah audio menjadi teks (ASR lokal atau online), validasi wake phrase, cocokkan intent, lalu teruskan maksud ke `/target_plant`. Alias tanaman diambil dari JSON yang sama dengan `master_fsm_node`; “Hi Dogzilla, tunjukkan saya tanaman cabe” diterbitkan sebagai kunci kanonis `cabai_rawit`. Kata berhenti diterbitkan sebagai `berhenti`.

Untuk demo root/Docker Desktop Windows, jalankan `run.ps1 voice`: capture mikrofon dan ASR berjalan di host Windows, kemudian perintah diterbitkan ke ROS di Docker lewat Docker CLI. Jalankan `run.ps1 listen` di terminal lain agar respons `/robot/tts_feedback` dibacakan oleh TTS Windows. Ini solusi host bridge karena Docker Desktop tidak menyediakan passthrough mikrofon yang dipakai node ROS.

Di Docker Engine pada Linux/Raspberry Pi, voice dapat berjalan sebagai `voice_node` di container dengan `voice_enabled:=true` dan meneruskan `/dev/snd`. Dockerfile memasang PyAudio, WebRTC VAD, dan faster-whisper untuk jalur lokal. Lihat `docs/robot_voice.md` untuk perintah lengkap.

## Cara kerja

- `asr.py` merekam mono PCM WAV pada 16 kHz dengan WebRTC VAD, menyimpan pre-roll 300 ms agar awal kata tidak terpotong, dan berhenti setelah 900 ms hening. Waktu tunggu awal (8 detik) dan panjang ucapan maksimum (15 detik) dibatasi.
- ASR lokal menggunakan `faster-whisper` dengan model CPU int8. ASR online menggunakan endpoint transkripsi kompatibel OpenAI (multipart WAV), dengan kunci API dibaca dari environment, tidak dari file konfigurasi.
- `intent.py` mencocokkan alias dalam kalimat, memilih alias terpanjang, dan mengirim hanya kunci tanaman yang diketahui. Ucapan kosong/tidak dikenal tidak diteruskan ke FSM.
- `voice_node.py` menjalankan satu worker audio, tidak menghalangi executor ROS, dan membersihkan thread saat node berhenti.
- `host_voice.py` adalah bridge mikrofon host yang dipakai command `run.ps1 voice`; ia memakai pipeline ASR/intent yang sama lalu mengirim target ke container.

## Konfigurasi dan menjalankan

Untuk alur utama Docker dari root repo, pasang Python 3 di Windows dan dependency host (PowerShell):

```powershell
py -m pip install pyaudio webrtcvad faster-whisper
.\run.ps1 build
.\run.ps1 run
```

Buka terminal PowerShell kedua untuk output suara dan ketiga untuk input mikrofon:

```powershell
.\run.ps1 listen
.\run.ps1 voice
```

Voice listener meminta kalimat berisi wake phrase `hi dogzilla`, `hai dogzilla`, atau `hey dogzilla` (termasuk transkripsi terpisah “dog zilla”), lalu nama tanaman. Contoh: “Hi Dogzilla, tunjukkan saya tanaman cabe.” Pemilihan backend host bawaan lokal memakai `tiny` agar lebih ringan. ASR dan intent dapat diuji di host terpisah dari node voice ROS.

Konfigurasi node ROS berada di `config/voice.yaml`. Pemilihan backend mengikuti parameter Yahboom `use_oline_asr`: `false` menggunakan mode lokal, sedangkan `true` menggunakan online. `asr_backend` opsional (`local` atau `online`) dapat dipakai untuk override. Host bridge menerima `--backend`, `--model`, dan argumen online melalui `run.ps1 voice --help` (argumen tersebut diteruskan ke Python).

- **Lokal (bawaan):** host bridge dan node ROS memakai model `tiny`. Model diunduh pada mesin tempat proses ASR berjalan.
- **Online:** atur `use_oline_asr: true`, `online_asr_url` ke endpoint transkripsi, dan ekspor variabel API yang dirujuk `online_api_key_env` (bawaan `OPENAI_API_KEY`).

Jika perangkat mikrofon bukan perangkat default, atur `mic_index` ke indeks PyAudio yang sesuai. Daftar perangkat dapat diperiksa dengan:

```sh
python3 -c "import pyaudio; p=pyaudio.PyAudio(); [print(i, p.get_device_info_by_index(i)['name']) for i in range(p.get_device_count())]"
```

## Parameter utama

| Parameter | Bawaan | Kegunaan |
|---|---:|---|
| `target_topic` | `/target_plant` | Topik String yang dikonsumsi master |
| `mic_index` | `-1` | `-1` memakai mikrofon default |
| `sample_rate` / `frame_ms` | `16000` / `30` | Format frame VAD; rate 8/16/32/48 kHz, frame 10/20/30 ms |
| `silence_frames` | `30` | Jumlah frame hening sebelum ucapan ditutup |
| `start_timeout_s` / `max_recording_s` | `8.0` / `15.0` | Mencegah rekaman menggantung |
| `language` | `id` | Petunjuk bahasa ASR; string kosong untuk deteksi otomatis |
| `use_oline_asr` | `false` | Memilih ASR online saat true, sesuai Yahboom |
| `stop_keywords` | `berhenti`, `stop` | Kata penghentian tur |

Master sudah mengeluarkan teks konfirmasi melalui `/robot/tts_feedback`; `run.ps1 listen` mengubah teks itu menjadi suara di speaker Windows. Belum ada output audio langsung dari speaker fisik robot.

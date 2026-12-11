# robot_voice

Node ROS 2 untuk menerima perintah tanaman melalui mikrofon. Alurnya mengikuti pola Yahboom: rekam ucapan berbasis VAD, ubah audio menjadi teks (ASR lokal atau online), validasi hasil, lalu teruskan maksud ke `/target_plant`. Alias tanaman diambil dari JSON yang sama dengan `master_fsm_node`; teks seperti “tolong antar saya ke cabe rawit” diterbitkan sebagai kunci kanonis `cabai_rawit`. Kata berhenti diterbitkan sebagai `berhenti`.

## Cara kerja

- `asr.py` merekam mono PCM WAV pada 16 kHz dengan WebRTC VAD, menyimpan pre-roll 300 ms agar awal kata tidak terpotong, dan berhenti setelah 900 ms hening. Waktu tunggu awal (8 detik) dan panjang ucapan maksimum (15 detik) dibatasi.
- ASR lokal menggunakan `faster-whisper` dengan model CPU int8. ASR online menggunakan endpoint transkripsi kompatibel OpenAI (multipart WAV), dengan kunci API dibaca dari environment, tidak dari file konfigurasi.
- `intent.py` mencocokkan alias dalam kalimat, memilih alias terpanjang, dan mengirim hanya kunci tanaman yang diketahui. Ucapan kosong/tidak dikenal tidak diteruskan ke FSM.
- `voice_node.py` menjalankan satu worker audio, tidak menghalangi executor ROS, dan membersihkan thread saat node berhenti.

## Konfigurasi dan menjalankan

Full system tidak menyalakan mikrofon secara default. Pasang `python3-pyaudio`, paket Python `webrtcvad`, dan (untuk mode lokal) `faster-whisper` di mesin yang memiliki mikrofon, build workspace, lalu jalankan:

```sh
ros2 launch robot_bringup full_system.launch.py voice_enabled:=true
```

Konfigurasi berada di `config/voice.yaml`. Pemilihan backend mengikuti parameter Yahboom `use_oline_asr`: `false` menggunakan mode lokal, sedangkan `true` menggunakan online. `asr_backend` opsional (`local` atau `online`) dapat dipakai untuk override.

- **Lokal (bawaan):** pasang `faster-whisper` dan siapkan model pada mesin robot. Model `small` mungkin memerlukan memori; gunakan `tiny` untuk perangkat terbatas.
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

Perangkat yang hanya memiliki konektivitas internet sebaiknya memakai backend online; backend lokal tidak mengirim audio keluar perangkat. `/robot/tts_feedback` tetap menjadi jalur TTS keluaran yang terpisah dan belum diterapkan oleh package ini.

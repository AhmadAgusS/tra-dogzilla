# Menjalankan DOGZILLA dan mendengar respons

Panduan ini menggunakan alur proyek saat ini: perintah dijalankan dari **root repo** lewat `run.ps1`, sedangkan ROS 2 berjalan di Docker. Tidak perlu menjalankan node ROS satu per satu.

> `run.ps1 listen` membacakan respons master melalui speaker Windows. Mikrofon untuk `robot_voice` berbeda: Docker Desktop di Windows tidak meneruskan mikrofon host ke container pada setup repo saat ini. Jadi panduan ini mencakup suara keluar (robot berbicara), tetapi input suara lewat mikrofon belum siap pada mode Docker Desktop Windows.

## 1. Build image

Buka PowerShell di folder root repo, pastikan Docker Desktop sedang berjalan, lalu build:

```powershell
.\run.ps1 build
```

Build ulang setelah mengubah kode. Perintah ini memasang source dan dependency ROS ke image proyek.

## 2. Jalankan sistem dari root

Buka **PowerShell pertama** di root repo:

```powershell
.\run.ps1 run
```

Ini menjalankan master dan fake Nav2 di container Docker interaktif. Biarkan terminal ini tetap berjalan. Data tanaman bawaan adalah contoh di `src/robot_bringup/config/plants_db.example.json`.

Argumen launch bisa diteruskan langsung dari root, misalnya:

```powershell
.\run.ps1 run plants_db:=/ws/src/robot_bringup/config/plants_db.example.json
```

`voice_enabled:=true` memang tersedia untuk node mikrofon berbasis ROS, tetapi **jangan aktifkan di Docker Desktop Windows**: container tidak mendapat perangkat mikrofon pada konfigurasi saat ini. Menambahkan flag itu tidak membuat mikrofon host otomatis tersedia.

## 3. Nyalakan pembaca suara

Buka **PowerShell kedua**, juga dari root repo:

```powershell
.\run.ps1 listen
```

Perintah ini membaca `/robot/tts_feedback` dari container dan mengucapkan teksnya lewat voice/TTS Windows yang terpasang. Biarkan tetap berjalan selama demo. Pilihan suara dan pelafalan mengikuti voice yang tersedia di pengaturan Windows; untuk pelafalan Indonesia yang lebih baik, pasang/pilih voice Bahasa Indonesia di Windows bila tersedia.

## 4. Kirim permintaan uji

Untuk menguji alur master dan mendengar respons tanpa mikrofon, buka **PowerShell ketiga**:

```powershell
.\run.ps1 say cabai_rawit
```

Atau:

```powershell
.\run.ps1 say tomat
```

`say` menerbitkan kunci permintaan ke `/target_plant`. Master memprosesnya, menerbitkan konfirmasi/narasi ke `/robot/tts_feedback`, dan terminal `listen` membacakannya lewat speaker. Kamu juga dapat mengirim kata berhenti:

```powershell
.\run.ps1 say berhenti
```

Contoh ucapan yang nantinya cocok untuk input mikrofon: “Tolong antar saya ke cabe rawit”, “Bawa saya ke tomat”, dan “Berhenti”. Untuk tes saat ini, ketik kunci kanonis (`cabai_rawit`, `tomat`, `berhenti`) sebagai argumen `say`.

## 5. Output yang diharapkan

Di terminal pertama, master mencatat perubahan keadaan dan proses navigasi tiruan. Di terminal kedua akan muncul teks seperti:

```text
Robot: Baik, mari ikuti saya menuju tanaman cabai rawit.
```

Speaker Windows membacakan teks tersebut. Isi narasi tanaman mengikuti database yang dipakai. Database contoh masih berisi beberapa nilai `BELUM DIISI`, jadi ganti dengan data kebun sebenarnya sebelum demo.

Kalau hanya ingin melihat teks tanpa membacakannya, gunakan:

```powershell
.\run.ps1 shell
```

Lalu di shell container:

```bash
ros2 topic echo /robot/tts_feedback
```

## 6. Troubleshooting singkat

| Masalah | Coba ini |
|---|---|
| Docker belum siap atau image tidak ada | Buka Docker Desktop; jalankan `.\run.ps1 build` dahulu. |
| Tidak terdengar suara | Pastikan `.\run.ps1 listen` berjalan di terminal kedua, volume Windows tidak mute, dan ada voice di Windows Settings → Accessibility → Narrator / Speech (nama menu dapat berbeda menurut versi Windows). |
| `listen` mengatakan Windows Speech tidak tersedia | Jalankan dari Windows PowerShell dan pastikan komponen speech/TTS Windows terpasang. |
| `listen` diam setelah `say` | Pastikan terminal pertama masih hidup dan master siap; coba ulang `.\run.ps1 say cabai_rawit`. Periksa juga koneksi Docker networking yang dipakai proyek. |
| Respons dibaca tetapi Bahasa Indonesia kurang jelas | Pilih atau pasang voice Windows berbahasa Indonesia; kualitas bergantung pada voice lokal Windows. |
| Ingin berbicara ke robot melalui mikrofon | Belum didukung oleh alur Docker Desktop Windows saat ini. `robot_voice` sudah memiliki ASR/VAD, tetapi memerlukan akses mikrofon di lingkungan tempat node berjalan. |

## 7. Tentang input mikrofon dan ASR

`robot_voice` menyediakan pipeline VAD dan ASR lokal/online, tetapi perintah `run.ps1` menjalankan node di Docker Desktop Windows yang saat ini tidak diberi akses perangkat mikrofon host. Karena itu, input ucapan sungguhan tidak dapat diuji hanya dengan `voice_enabled:=true` pada setup ini. Perintah `.\run.ps1 say ...` adalah jalur uji teks untuk memastikan master bekerja, sedangkan `.\run.ps1 listen` memberi respons suara dari Windows.

Untuk input mikrofon melalui Docker, perlu langkah integrasi tersendiri—misalnya audio host diteruskan sebagai stream ke container atau menjalankan capture di host—serta instalasi/configuration dependency ASR dan akses jaringan ROS. Panduan ini tidak mengklaim jalur itu sudah berfungsi.

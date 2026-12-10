# Runbook checkpoint rintangan

Runbook ini menyatukan langkah build, pemasangan, persiapan, uji A–G, dan shutdown untuk mode checkpoint di commit `b521e60`. Penjelasan latar ada di [Checkpoint lokal](laptop_robot.md#checkpoint-lokal). Hasil runtime diberi tanggal dan label: `observed` (dilihat saat sesi robot), `user-report` (dilaporkan pengguna), `unknown` (belum diuji).

## 1. Ringkasan dan batas

Checkpoint berjalan sepenuhnya di robot. Node `obstacle_checkpoint` membaca jarak minimum valid pada sektor depan `/scan` mentah, lalu menerbitkan perintah ke `/cmd_vel_guard_input`. Watchdog `cmd_vel_guard` meneruskannya ke `/cmd_vel_driver`. Mode ini tidak memakai peta, koordinat, odometri, Nav2, atau laptop saat berjalan. Ini **bukan** navigasi waypoint dan bukan pengaman perangkat keras. Bagian samping dan belakang robot tidak dipantau, sehingga badan dapat mengenai benda saat berputar.

| Jarak depan `d` | State | Perintah ke guard |
|---|---|---|
| `d ≤ 0,20 m` (tepat 0,20 termasuk) | `LOCKED` | semua nol |
| `0,20 < d ≤ 0,35 m` (tepat 0,35 termasuk) | `TURN_RIGHT` (hanya bila sebelumnya `FORWARD`) | `linear.x` 0, `angular.z` −0,10 rad/s |
| `d > 0,35 m` | `FORWARD` (setelah resume atau setelah tiga scan aman dari `TURN_RIGHT`) | `linear.x` 0,10 m/s, `angular.z` 0 |

Saat `LOCKED`, scan di zona putar atau zona aman tidak membuka kunci. Satu-satunya jalan keluar dari `LOCKED` adalah layanan resume.

```mermaid
stateDiagram-v2
    [*] --> LOCKED: startup
    LOCKED --> FORWARD: resume (3 scan aman berurutan)
    FORWARD --> TURN_RIGHT: 0,20 < d ≤ 0,35
    TURN_RIGHT --> FORWARD: 3 scan berurutan d > 0,35
    FORWARD --> LOCKED: d ≤ 0,20, scan basi/tidak valid
    TURN_RIGHT --> LOCKED: d ≤ 0,20, scan basi/tidak valid, putar > max_turn_s
```

Scan basi berarti tidak ada scan baru selama `scan_timeout_s`. Scan tidak valid mencakup sektor tanpa jarak valid, metadata rusak, dan stempel waktu nol atau mundur.

Parameter bawaan ada di `src/robot_bridge/config/obstacle_checkpoint.yaml`:

| Parameter | Bawaan | Arti |
|---|---|---|
| `stop_distance_m` | 0.20 | Batas kunci (m), inklusif |
| `turn_distance_m` | 0.35 | Batas zona putar (m), inklusif |
| `forward_speed_mps` | 0.10 | Kecepatan maju; valid `0 < v ≤ 0,15` |
| `turn_speed_radps` | -0.10 | Kecepatan putar; valid `−0,5 ≤ w < 0` (negatif = kanan) |
| `front_center_deg` | 45.0 | Pusat sektor depan pada frame scan (derajat) |
| `front_width_deg` | 30.0 | Lebar total sektor (derajat) |
| `scan_timeout_s` | 0.5 | Umur scan maksimum sebelum mengunci (s) |
| `max_turn_s` | 5.0 | Batas lama putar sebelum mengunci (s) |
| `clear_confirm_scans` | 3 | Jumlah scan aman berurutan untuk resume atau kembali maju |
| `publish_rate_hz` | 20.0 | Laju terbit perintah dan state; harus > 2 |

Jangan mengubah source atau YAML di workspace. Untuk mengubah nilai, salin YAML ke luar folder paket (misalnya `/root/checkpoint_trial.yaml`), ubah salinan, lalu jalankan launch dengan `checkpoint_params_file:=/root/checkpoint_trial.yaml` (path absolut). Nilai di luar rentang valid membuat node gagal start.

## 2. Peta terminal

| Tempat | Prompt contoh | Perintah di sini |
|---|---|---|
| PowerShell laptop, root repo | `PS D:\...\dogzilla-agrotour>` | `.\run.ps1 build/test/lint`, `ssh`, `scp` |
| Host Pi | `pi@raspberrypi` | `docker start/cp/exec`, `ps`, `fuser`, `kill` |
| Container `awesome_margulis` | `root@raspberrypi` | `colcon`, `ros2` |

- `ros2 launch` **tidak** dijalankan di PowerShell laptop.
- `fuser` tidak ada di container; jalankan di host Pi.
- Container terminal 1 = LiDAR, terminal 2 = launch checkpoint, terminal 3 = pemantauan dan resume. Buka setiap terminal container dari host Pi dengan `docker exec -it awesome_margulis bash`.

## 3. Build, test, lint di laptop

Dari root repo di PowerShell:

```powershell
.\run.ps1 build
.\run.ps1 test
.\run.ps1 lint
```

Jika skrip diblokir, pakai `powershell -ExecutionPolicy Bypass -File .\run.ps1 test` (ganti `test` dengan `build` atau `lint`).

Lulus berarti build sukses, test tanpa failure/error (exit 0), dan lint bersih (exit 0). Acuan 2026-12-10 (`user-report`): 189 tes tanpa gagal atau skip, lint 44 file bersih. Jumlah dapat berubah bila tes bertambah. **Jangan lanjut ke robot bila salah satu gagal.**

## 4. Pasang `robot_bridge` ke container

IP `10.143.3.232` adalah alamat Pi pada sesi 2026-12-10 dan **dapat berubah**; periksa ulang sebelum dipakai. Ganti `<tag>` dengan penanda unik, misalnya `20261210a`. Hentikan langkah bila pemeriksaan `test` gagal (exit bukan 0).

1. PowerShell laptop: pastikan tujuan belum ada, lalu salin.

   ```powershell
   ssh pi@10.143.3.232 "test ! -e /tmp/robot_bridge_<tag>"
   scp -r .\src\robot_bridge pi@10.143.3.232:/tmp/robot_bridge_<tag>
   ```

2. Host Pi: pakai container `awesome_margulis` yang sudah berisi workspace vendor. `~/run_humble.sh` membuat container **baru** tanpa paket ini, jadi jangan dipakai untuk checkpoint.

   ```sh
   docker start awesome_margulis
   docker exec awesome_margulis test ! -e /tmp/robot_bridge_<tag>
   docker cp /tmp/robot_bridge_<tag> awesome_margulis:/tmp/robot_bridge_<tag>
   docker exec -it awesome_margulis bash
   ```

3. Container: periksa salinan baru, workspace lama, dan nama backup, lalu pindahkan. Backup disimpan di `/root`, di luar `src`, agar colcon tidak melihat dua paket bernama sama.

   ```sh
   NEW=/tmp/robot_bridge_<tag>
   OLD=/root/yahboomcar_ws/src/robot_bridge
   BACKUP=/root/robot_bridge_backup_$(date +%Y%m%d_%H%M)
   test -f "$NEW/config/obstacle_checkpoint.yaml" && echo baru-ok
   test -f "$NEW/robot_bridge/obstacle_checkpoint.py" && echo baru-ok
   test -d "$OLD" && echo lama-ada
   test ! -e "$BACKUP" && echo backup-bebas
   mv "$OLD" "$BACKUP"
   mv "$NEW" "$OLD"
   echo "$BACKUP"
   ```

   Lanjut ke `mv` hanya bila keempat pesan muncul. Catat path backup yang dicetak. Pada pemasangan pertama (`lama-ada` tidak muncul), lewati `mv "$OLD" "$BACKUP"`.

4. Build di container:

   ```sh
   cd /root/yahboomcar_ws
   source /opt/ros/humble/setup.bash
   colcon build --base-paths src/robot_bridge --packages-select robot_bridge
   source install/setup.bash
   ```

5. Verifikasi:

   ```sh
   ros2 pkg executables robot_bridge
   ls install/robot_bridge/share/robot_bridge/config/
   ```

   Harus tampil `robot_bridge cmd_vel_guard`, `robot_bridge command_odometry`, `robot_bridge obstacle_checkpoint`, dan file `obstacle_checkpoint.yaml`.

6. Pemulihan bila versi baru bermasalah (tanpa menghapus apa pun):

   ```sh
   BACKUP=/root/robot_bridge_backup_<YYYYMMDD_HHMM>
   FAILED=/root/robot_bridge_failed_$(date +%Y%m%d_%H%M)
   OLD=/root/yahboomcar_ws/src/robot_bridge
   test -d "$BACKUP" && test ! -e "$FAILED" && mv "$OLD" "$FAILED" && mv "$BACKUP" "$OLD"
   cd /root/yahboomcar_ws
   source /opt/ros/humble/setup.bash
   colcon build --base-paths src/robot_bridge --packages-select robot_bridge
   source install/setup.bash
   ```

   Folder backup dan folder gagal tetap tersimpan sampai pengguna memutuskan membersihkannya.

## 5. Persiapan sebelum gerak

1. Kaki robot terangkat penuh pada penyangga stabil, area kosong, dan operator siap memutus daya.
2. Host Pi (bukan container): cari proses yang memegang port serial driver.

   ```sh
   ps -ef | grep -E '[a]pp_dogzilla.py|[o]led_dogzilla.py'
   sudo fuser -v /dev/ttyAMA0
   ```

   Hentikan PID proses `python3` anak, bukan `lxterminal` atau `sh` induknya:

   ```sh
   sudo kill -TERM <pid> <pid>
   ```

   Ulangi kedua pemeriksaan sampai hasilnya kosong. PID **berubah setiap boot**; angka 1869 dan 2299 dari 2026-12-10 hanya ilustrasi. Jangan menghentikan proses pada `/dev/ttyAMA1` (LiDAR).
3. Setiap terminal container baru wajib menjalankan:

   ```sh
   source /opt/ros/humble/setup.bash
   source /root/yahboomcar_ws/install/setup.bash
   export ROS_DOMAIN_ID=12
   ```

4. Opsional: `ros2 topic list` untuk memastikan tidak ada topik asing di domain 12 (jaringan kampus dipakai bersama).
5. Terminal 1 (LiDAR):

   ```sh
   ros2 launch oradar_lidar ms200_scan.launch.py
   ```

   Peringatan `Old-style arguments are deprecated` dari `static_transform_publisher` boleh diabaikan. Checkpoint membaca sudut langsung di frame scan, jadi launch vendor cukup untuk mode ini. Di terminal 3 jalankan `ros2 topic hz /scan`; nilai harus sekitar 10 Hz (`observed` 9,99 Hz pada 2026-12-10, port `/dev/ttyAMA1`). Akhiri dengan Ctrl+C.

## 6. Menjalankan checkpoint

Pastikan `laptop_nav`, Nav2, Collision Monitor, launch bridge lama, dan semua penerbit CLI gerak sudah mati.

Terminal 2:

```sh
ros2 launch robot_bridge robot_bridge.launch.py checkpoint_enabled:=true
```

Log yang diharapkan: empat proses start (`obstacle_checkpoint`, `cmd_vel_guard`, `base`, `command_odometry`) dan baris `Checkpoint LOCKED`. Untuk parameter uji, tambahkan `checkpoint_params_file:=<path-absolut-yaml>`.

Terminal 3, sebelum resume:

```sh
ros2 topic info /cmd_vel_guard_input
ros2 topic info /cmd_vel_driver
ros2 topic echo /checkpoint/state --once
ros2 topic echo /cmd_vel_driver --once
timeout 3 ros2 topic echo /checkpoint/front_distance --once
```

Kedua `topic info` harus menunjukkan `Publisher count: 1` (berturut-turut `obstacle_checkpoint` dan `cmd_vel_guard`; cek dengan `--verbose` bila ragu). State harus `LOCKED` dan semua komponen `/cmd_vel_driver` nol. `/checkpoint/front_distance` hanya terbit bila ada jarak valid; bila `timeout` habis tanpa pesan, sektor depan kosong atau LiDAR mati.

Resume:

```sh
ros2 service call /checkpoint/resume std_srvs/srv/Trigger '{}'
ros2 topic echo /checkpoint/state --once
```

- Panggil **sekali**, hanya saat jarak depan stabil > 0,35 m.
- `success=false` (`Resume requires LOCKED and consecutive fresh clear scans`) berarti state bukan `LOCKED` atau belum ada tiga scan aman segar berurutan.
- `success=true` (`Checkpoint resumed`) **tidak menjamin** robot tetap `FORWARD`. Scan berikutnya ≤ 0,20 m, atau scan basi, langsung mengunci lagi. Selalu cek state sesudah resume.
- Jangan memanggil resume berulang untuk memaksa jalan.

Perilaku di sekitar 35 cm: halangan yang berada di dekat 0,35 m membuat state berganti `FORWARD`/`TURN_RIGHT` (`observed` 2026-12-10). Ini sesuai desain: satu scan ≤ 0,35 m langsung memicu putar, sedangkan kembali maju memerlukan tiga scan > 0,35 m berurutan. Derau LiDAR di sekitar batas memicu siklus ini. Untuk demonstrasi, letakkan halangan jelas di dalam atau di luar zona.

## 7. Uji A–G dengan kaki terangkat

| Uji | Cara | Hasil wajib | Status 2026-12-10 |
|---|---|---|---|
| A | Start node tanpa resume. | `LOCKED`, keluaran nol, satu penerbit `/cmd_vel_guard_input`. | Lulus (`observed`, jarak depan 1,61 m) |
| B | Jarak depan > 0,35 m, panggil resume sekali. | `success=True`, `FORWARD`, `linear.x 0.1`, kaki maju. | Lulus (`observed`, 1,31 m) |
| C | Saat `FORWARD`, tempatkan kotak pada 0,20 < d ≤ 0,35 m. | `TURN_RIGHT`, `linear.x` 0, `angular.z` −0,10, kaki memutar badan ke **kanan**. | **Belum diverifikasi** (`unknown`) |
| D | Dekatkan kotak ke d ≤ 0,20 m. | `LOCKED`, masukan guard dan keluaran driver nol. | Lulus (`observed`) |
| E | Jauhkan kotak ke > 0,35 m. | Tetap `LOCKED` dan nol sampai resume. | Lulus (`observed`) |
| F | Setelah aman, resume sekali. | `FORWARD` lagi. | Lulus (`observed`) |
| G | Saat `FORWARD`, Ctrl+C di terminal 1 (LiDAR). | `LOCKED` dan nol dalam `scan_timeout_s` + satu periode publish (≈ 0,55 s); menyalakan LiDAR lagi tetap butuh resume. | **Belum diuji** (`unknown`) |

Uji C, terminal 3 (jalankan tiap `echo` di terminal terpisah bila perlu):

```sh
ros2 topic echo /checkpoint/state
ros2 topic echo /cmd_vel_driver
```

Nilai arah dengan melihat robot dari atas: putar kanan = **searah jarum jam**. Driver vendor menaikkan perintah putar kecil ke magnitudo minimum vendor, jadi laju fisik dapat lebih cepat dari 0,10 rad/s; catat yang terlihat. Bila arah putar salah, hentikan uji dan catat hasilnya. Mengubah tanda `turn_speed_radps` menjadi positif lewat salinan YAML **tidak bisa**: validasi node menolak nilai ≥ 0 dan node gagal start. Perbaikan arah memerlukan brief baru.

Uji G, terminal 3:

```sh
ros2 topic echo /checkpoint/state
ros2 topic echo /cmd_vel_driver
```

Rekam layar atau video agar jeda dari Ctrl+C LiDAR sampai `LOCKED` dan nol dapat diukur. Respons kaki dinilai terpisah dari keluaran topik.

Verifikasi sektor (dengan state `LOCKED`): letakkan kotak bergantian di depan, kiri, dan kanan robot pada jarak terukur, lalu amati `ros2 topic echo /checkpoint/front_distance`. Hanya kotak depan yang boleh mengubah nilai. Status 2026-12-10: kotak depan terbaca, kiri dan kanan belum diuji (`observed` parsial). Bila meleset, ubah `front_center_deg` di salinan YAML dan jalankan ulang dengan `checkpoint_params_file:=<path-absolut-yaml>`.

## 8. Gerbang uji lantai

- Uji lantai hanya setelah A–G **semuanya** lulus, termasuk C dan G, dan sektor kiri/kanan terverifikasi. Per 2026-12-10 gerbang ini **belum terbuka**.
- Area kosong dari orang dan benda lain, kecepatan bawaan, operator memegang pemutus daya.
- Saat memindahkan robot, putus daya gerak dulu, angkat dari badan, dan jangan memegang kaki atau sendi.
- Checkpoint adalah pengaman perangkat lunak. Kegagalan Pi, container, serial, atau daya dapat membuat perintah terakhir bertahan, dan driver vendor tidak punya watchdog sendiri. Jangan menyebutnya pengaman perangkat keras.

## 9. Shutdown dan pemulihan

1. Ctrl+C di terminal 2. Node checkpoint dan guard mencoba mengirim nol sebelum keluar.
2. Pastikan kaki diam. Bila tidak, putus daya.
3. Ctrl+C di terminal 1 (LiDAR).
4. `exit` dari setiap terminal container.

`app_dogzilla.py` dan `oled_dogzilla.py` kembali otomatis setelah reboot; tidak perlu dijalankan manual kecuali dibutuhkan.

| Gejala | Penyebab | Tindakan |
|---|---|---|
| Resume `success=true`, state langsung `LOCKED` | Scan berikutnya ≤ 0,20 m atau basi | Jauhkan halangan, tunggu stabil, resume sekali |
| Resume `success=false` | Scan belum segar/aman tiga kali, atau state bukan `LOCKED` | Cek `front_distance` dan state |
| `waiting for service to become available` | Node checkpoint belum jalan, terminal belum di-source, atau `ROS_DOMAIN_ID` berbeda | Cek terminal 2, ulangi tiga baris persiapan terminal |
| `front_distance` tidak muncul | LiDAR mati atau sektor tanpa jarak valid | Cek terminal 1 dan `ros2 topic hz /scan` |
| `fuser: command not found` | Sedang di container | Keluar ke host Pi |
| Executable `obstacle_checkpoint` tidak ada | `install/setup.bash` belum di-source atau build container gagal | Source ulang; bila tetap, ulangi bagian 4 langkah 4–5 |
| Node gagal start dengan `ValueError` | Nilai salinan YAML di luar rentang valid | Kembalikan ke nilai di tabel parameter |
| `Publisher count` > 1 pada `/cmd_vel_guard_input` | Ada penerbit lain (Nav2, Collision Monitor, CLI) | Hentikan demonstrasi, matikan penerbit lain |

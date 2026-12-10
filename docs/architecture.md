# Arsitektur tur

Diagram menunjukkan node simulasi dan antarmuka yang direncanakan.

```mermaid
flowchart LR
    subgraph Laptop
        voice[voice_node · tahap 3] -->|/target_plant| master[master_fsm_node]
        master -->|/robot/tts_feedback| tts[tts_node · tahap 3]
        master -->|/navigate_to_pose| fake[fake_nav2_server · simulasi]
        master -->|/navigate_to_pose| nav[Nav2]
        slam[SLAM Toolbox · mapping] -->|/map| nav
        nav -->|cmd_vel_nav| smooth[velocity_smoother]
        smooth -->|cmd_vel_smoothed| monitor[collision_monitor]
        normalized[scan_normalizer]
    end
    subgraph Robot
        lidar[oradar_lidar]
        driver[yahboom_base]
        guard[cmd_vel_guard]
        odom[command_odometry]
    end
    lidar -->|/scan| normalized
    normalized -->|/scan_normalized| slam
    normalized -->|/scan_normalized| nav
    normalized -->|/scan_normalized| monitor
    monitor -->|/cmd_vel_guard_input via DDS| guard
    guard -->|/cmd_vel_driver| driver
    guard -->|/cmd_vel_driver| odom
    odom -->|/odom| nav
```

SLAM atau AMCL menerbitkan TF `map → odom`. Di robot, `command_odometry` memperkirakan `odom → base_link` dari perintah. Laptop menerbitkan satu TF statis `base_link → laser_frame`.

## Mesin keadaan

Mode checkpoint memakai jalur lokal `/scan → obstacle_checkpoint → /cmd_vel_guard_input → cmd_vel_guard → /cmd_vel_driver → yahboom_base`. Launch tetap menyediakan odometri, tetapi keputusan checkpoint hanya memakai LiDAR dan jam lokal. Saat mode ini aktif, matikan jalur navigasi laptop. Checkpoint mengunci gerak saat jarak depan terlalu dekat, data scan hilang, atau waktu putar habis. Hanya layanan resume yang dapat membuka kunci.

```mermaid
stateDiagram-v2
    [*] --> GUIDED_TOUR
    GUIDED_TOUR --> VOICE_INTERRUPT : SPEECH_DETECTED
    VOICE_INTERRUPT --> NAVIGATE_TO_TARGET : TARGET_FOUND
    VOICE_INTERRUPT --> FALLBACK : TARGET_UNKNOWN
    VOICE_INTERRUPT --> FALLBACK : STOP
    NAVIGATE_TO_TARGET --> EXPLAIN_TARGET : NAV_SUCCEEDED
    NAVIGATE_TO_TARGET --> FALLBACK : NAV_FAILED
    NAVIGATE_TO_TARGET --> FALLBACK : STOP
    EXPLAIN_TARGET --> GUIDED_TOUR : NARRATION_DONE
    EXPLAIN_TARGET --> VOICE_INTERRUPT : SPEECH_DETECTED
    FALLBACK --> GUIDED_TOUR : RESET
    FALLBACK --> VOICE_INTERRUPT : SPEECH_DETECTED
```

`fsm.py` memilih transisi, `plants_db.py` memvalidasi data dan `controller.py` mengatur tujuan, ucapan, serta tenggat berdasarkan waktu dari pemanggil. Port navigasi memberi setiap tujuan token unik agar hasil lama setelah pembatalan dapat diabaikan. Ketiga modul dapat dipakai tanpa ROS.

`master_fsm_node.py` menghubungkan port dengan aksi dan topik ROS. Hasil aksi diproses pada tick berikutnya. Master memulai tur setelah menemukan server navigasi. Jika tujuan tur gagal, master mencoba titik yang sama setiap `tour_retry_s` detik atau saat FSM masuk kembali ke `GUIDED_TOUR`. Peluncur memakai server tiruan secara default. Untuk memakai server eksternal yang sudah siap, gunakan `use_fake_nav2:=false`.

| Tahap | Lingkup | Status |
|---|---|---|
| 1 | Fondasi paket, Docker dan CI | Sedang dikerjakan |
| 2 | Master FSM dan simulasi navigasi | Sedang dikerjakan |
| 3 | Suara, intent dan sintesis ucapan | Direncanakan |
| 4 | Persepsi warna opsional | Direncanakan |
| 5 | Pemetaan, navigasi dan keselamatan gerak | Sedang disiapkan |
| 6 | Integrasi dan evaluasi lapangan | Direncanakan |

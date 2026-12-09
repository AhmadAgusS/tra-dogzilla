# Kontrak ROS 2

| Antarmuka | Jenis | Tipe | Pengirim → penerima |
|---|---|---|---|
| `/target_plant` | Topik | `std_msgs/msg/String` | voice_node → master_fsm_node |
| `/robot/tts_feedback` | Topik | `std_msgs/msg/String` | master_fsm_node → tts_node |
| `/scan` | Topik | `sensor_msgs/msg/LaserScan` | lidar_driver → slam_toolbox, nav2 |
| `/navigate_to_pose` | Aksi | `nav2_msgs/action/NavigateToPose` | master_fsm_node → nav2_bt_navigator |
| `/cmd_vel` | Topik | `geometry_msgs/msg/Twist` | nav2 controller → dogzilla_driver |

Pada robot lab, paket `oradar_lidar` menerbitkan `/scan` untuk LiDAR MS200 melalui `ms200_scan.launch.py`. Node `base` dari paket `yahboom_base` diduga menerima `/cmd_vel`. Jalur perintah gerak ini belum diuji. Nama pada tabel mengikuti kontrak proposal.

`/target_plant` membawa kunci tanaman seperti `tomat` dan `cabai_rawit`, atau kata berhenti. Master menerbitkan teks konfirmasi, respons kegagalan dan narasi ke `/robot/tts_feedback`. Pada simulasi, server tiruan melayani aksi navigasi.

Di laptop, controller Nav2 dan manuver pemulihan mengirim `cmd_vel_nav` ke `velocity_smoother`. Keluarannya, `cmd_vel_smoothed`, masuk ke `collision_monitor` untuk diperiksa terhadap `/scan`. Dalam peluncuran navigasi normal, hanya `collision_monitor` yang menerbitkan `/cmd_vel` ke driver robot.

## Parameter master_fsm_node

| Parameter | Nilai bawaan | Fungsi |
|---|---|---|
| `plants_db_path` | `""` | Path JSON wajib, diisi argumen launch |
| `navigate_action_name` | `/navigate_to_pose` | Nama aksi navigasi |
| `target_topic` | `/target_plant` | Topik permintaan |
| `tts_topic` | `/robot/tts_feedback` | Topik teks untuk dibacakan |
| `tick_hz` | `10.0` | Frekuensi pemeriksaan (Hz) |
| `stop_keywords` | `["berhenti","stop"]` | Kata untuk membatalkan |
| `nav_timeout_s` | `120.0` | Batas waktu tujuan (detik) |
| `fallback_reset_s` | `3.0` | Jeda sesudah gagal (detik) |
| `stop_hold_s` | `10.0` | Jeda sesudah berhenti (detik) |
| `post_narration_wait_s` | `5.0` | Jeda sesudah narasi (detik) |
| `tts_words_per_second` | `2.5` | Perkiraan kecepatan bicara (kata/detik) |
| `tour_loop` | `true` | Ulangi rute saat selesai |
| `tour_retry_s` | `5.0` | Jeda sebelum mencoba ulang titik tur yang gagal (detik) |
| `confirm_template` | `Baik, mari ikuti saya menuju tanaman {display_name}.` | Teks konfirmasi tujuan |
| `unknown_text` | `Maaf, saya belum mengerti. Silakan ulangi pertanyaannya.` | Respons untuk kunci asing |
| `stop_text` | `Baik, saya berhenti.` | Konfirmasi berhenti |
| `nav_failed_text` | `Maaf, saya belum bisa menuju tanaman tersebut.` | Respons kegagalan navigasi |
| `narration_template` | `{display_name}. Nama ilmiah: {scientific_name}. Syarat tumbuh: {growing_requirements}. Masa panen: {harvest_period}. Manfaat: {benefits}.` | Naskah di tujuan |

Parameter angka bertipe `double`. Tulis nilai pengganti dalam bentuk desimal, misalnya `-p nav_timeout_s:=60.0`.

## Skema data tanaman

Lihat [contoh lengkap](../src/robot_bringup/config/plants_db.example.json). `schema_version` adalah integer 1. `description` opsional. `frame_id` adalah teks tak kosong, umumnya `map`. Objek `plants` berisi setidaknya satu kunci yang cocok dengan `^[a-z][a-z0-9_]*$`.

| Lokasi | Isi |
|---|---|
| `plants.<key>` | `display_name`, `pose`, `narration`, serta `aliases` opsional berupa daftar teks untuk modul intent tahap 3 |
| `pose` | Angka hingga `x`, `y` (meter), dan `yaw` (radian) dalam frame peta |
| `narration` tanaman | Teks `scientific_name`, `growing_requirements`, `harvest_period`, dan `benefits` |
| `tour_route` | Daftar opsional, boleh kosong. Setiap titik memuat `name`, `pose`, dan `narration` berupa teks |

Pose tanaman adalah titik berhenti sekitar 40–50 cm di depan tanaman dengan yaw menghadap tanaman. Koordinat dan narasi contoh harus diganti dengan data survei serta naskah tim. Master menormalkan spasi dan tanda hubung pada kunci. Pencocokan alias menjadi tugas modul intent.

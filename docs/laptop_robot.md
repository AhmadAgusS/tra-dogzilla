# Navigasi laptop dan robot

| Perangkat | Proses | Data |
|---|---|---|
| Laptop, Ubuntu 22.04 di WSL2 | SLAM Toolbox saat pemetaan, AMCL saat navigasi, Nav2, Collision Monitor, master opsional | Menormalkan scan, menerbitkan TF LiDAR dan masukan watchdog |
| Pi 5, container Yahboom ros-humble:3.8 | oradar_lidar, robot_bridge dan yahboom_base | Scan mentah, watchdog lokal, driver dan odometri perintah |

## Menyiapkan laptop

Pasang distro Ubuntu 22.04 di WSL2. Pada Windows 11, gabungkan pengaturan berikut ke bagian `[wsl2]` di `%UserProfile%\.wslconfig`. Simpan pekerjaan WSL, jalankan `wsl --shutdown`, lalu buka Ubuntu kembali. Mode mirrored mendukung multicast dan akses LAN. Periksa aturan masuk UDP pada firewall Hyper-V untuk WSL bila paket dari robot tidak sampai. Batasi izin ke jaringan robot. [Jaringan WSL dan firewall Hyper-V](https://learn.microsoft.com/en-us/windows/wsl/networking#mirrored-mode-networking)

```ini
[wsl2]
networkingMode=mirrored
```

Image Docker tetap dipakai untuk simulasi dan CI. Docker Desktop menjalankan container dalam VM utilitas tersendiri sehingga penemuan node melalui multicast di Wi-Fi belum tentu menjangkau robot.

Di Ubuntu laptop, ikuti instalasi ROS 2 Humble melalui apt, termasuk alat pengembangan untuk rosdep dan colcon. Inisialisasi rosdep sekali bila distro baru. Dari root repo jalankan perintah berikut. [Instalasi Humble di Ubuntu](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html)

```sh
source /opt/ros/humble/setup.bash
rosdep update
rosdep install --from-paths src --ignore-src -y
colcon build
source install/setup.bash
export ROS_DOMAIN_ID=12
```

Ulangi kedua perintah `source` dan ekspor domain di setiap terminal baru. Di robot, periksa `echo "$ROS_DOMAIN_ID"` dan `echo "$RMW_IMPLEMENTATION"`. Gunakan implementasi middleware ROS (RMW) yang sama pada kedua sisi. Jika variabel RMW kosong, bawaan instalasi Humble standar adalah `rmw_fastrtps_cpp`. Verifikasi pilihan aktif dengan `ros2 doctor --report` pada image vendor. Untuk Fast DDS, jalankan `export RMW_IMPLEMENTATION=rmw_fastrtps_cpp` di laptop sebelum menyalakan node.

## Menyiapkan robot dengan kaki terangkat

Sediakan penyangga stabil, ruang bebas dan operator di samping pemutus daya. Semua langkah di bawah dijalankan pengguna. Hasil uji robot untuk konfigurasi ini belum tersedia.

1. Salin hanya folder `src/robot_bridge` dari repo ke folder sumber yang dapat dibaca di container Yahboom. Di shell container, isi variabel berikut dengan path yang benar. Gunakan workspace vendor yang sudah berisi paket `yahboom_base`. Salin paket sekali ke tujuan kosong agar salinan lama tidak tertimpa tanpa diperiksa.

   ```sh
   BRIDGE_SRC='/path/salinan/robot_bridge'
   VENDOR_WS=/root/yahboomcar_ws
   cd "$VENDOR_WS" && test -d src && test ! -e src/robot_bridge && cp -R "$BRIDGE_SRC" src/
   source /opt/ros/humble/setup.bash
   source install/setup.bash
   ros2 pkg executables yahboom_base
   colcon build --base-paths src/robot_bridge --packages-select robot_bridge
   source install/setup.bash
   ros2 pkg executables robot_bridge
   ```

   Pastikan daftar berisi `yahboom_base base`, `robot_bridge cmd_vel_guard` dan `robot_bridge command_odometry`. Di setiap terminal robot berikutnya, muat kembali ROS Humble dan overlay workspace yang sama. Laptop memakai Docker untuk simulasi saja. Vendor driver hanya diperlukan di robot.
2. Di **host Pi**, identifikasi proses yang memegang port dengan `ps -ef | grep '[a]pp_dogzilla.py'` dan `fuser -v /dev/ttyAMA0`. Hentikan proses aplikasi lewat terminal pemiliknya atau kirim `kill -TERM <PID>` setelah mencocokkan PID. Pastikan port bebas sebelum menjalankan driver. Pertahankan setelan autostart host.
3. Jalankan LiDAR terpisah dari bridge. Launch vendor pada robot lab juga menerbitkan TF sensor tanpa rotasi. Untuk memakai parameter asli sambil menghindari dua TF, **sebelum laptop dijalankan**, hidupkan sekali `ros2 launch oradar_lidar ms200_scan.launch.py`. Di terminal lain, jalankan perintah berikut. Ambil nama node sensor dari daftar penerbit `/scan`, dan nama executable dari proses sensor yang sedang berjalan. Ganti kedua placeholder. Simpan parameter di terminal ini.

   ```sh
   ros2 topic info /scan --verbose
   ros2 pkg executables oradar_lidar
   ps -eo args | grep '[l]ib/oradar_lidar/'
   SENSOR_NODE='<nama-node-penerbit-scan>'
   SENSOR_EXEC='<executable-sensor-aktif>'
   PARAMS="$(mktemp)"
   ros2 param dump "/${SENSOR_NODE#/}" > "$PARAMS"
   cat "$PARAMS"
   ```

   Pastikan hasil dump memuat parameter sensor, termasuk port `/dev/ttyAMA1`. Hentikan **seluruh** launch vendor dengan Ctrl+C di terminal pertama. Setelah port bebas, jalankan hanya executable sensor dengan parameter tadi di terminal tempat variabel disimpan:

   ```sh
   ros2 run oradar_lidar "$SENSOR_EXEC" --ros-args -r "__node:=${SENSOR_NODE#/}" --params-file "$PARAMS"
   ```

   Di terminal lain, periksa `ros2 topic echo /scan --once --field header`. Frame harus `laser_frame`. Periksa `ros2 topic info /tf_static --verbose` sebelum laptop aktif: penerbit TF sensor lama harus sudah berhenti. Jangan menjalankan launch LiDAR vendor bersamaan dengan sensor mandiri.
4. Terminal robot kedua: `ros2 launch robot_bridge robot_bridge.launch.py`. Launch ini menghidupkan watchdog dengan respawn, odometri, dan driver dengan remap. `ros2 run yahboom_base base` hanya untuk diagnosis terpisah dengan kaki terangkat, jaringan perintah senyap, dan driver operasi dihentikan. Akhiri diagnosis sebelum memakai bridge. Dua proses driver tidak boleh memakai serial bersamaan.
5. Di WSL2, mulai laptop dalam mode pemetaan, master mati dan tanpa tujuan navigasi:

   ```sh
   ros2 launch robot_bringup laptop_nav.launch.py mode:=mapping use_master:=false
   ```

### Gerbang sebelum gerak

Laptop dan robot harus berada di jaringan yang sama. Hotspot robot adalah salah satu pilihan. Ganti placeholder alamat dengan alamat setempat. Berhenti pada langkah pertama yang gagal.

| Langkah | Pemeriksaan | Hasil yang diperlukan |
|---|---|---|
| Jaringan | `ping <IP_ROBOT>` dari Windows dan `ping -c 4 <IP_ROBOT>` dari WSL. Jalankan `ros2 multicast receive` dan `ros2 multicast send` dari sisi berlainan, lalu tukar. | Balasan di kedua sisi. Jika gagal, periksa rute, firewall dan discovery. |
| Jam | Bandingkan `date +%s.%N` hampir serentak di kedua sisi, catat jeda pembacaan. | Selisih **<0,5 detik**. Jika lebih, sinkronkan jam dan ulangi. |
| Scan | Di laptop jalankan `ros2 topic hz /scan_normalized` dan `ros2 topic echo /scan_normalized --field ranges --full-length --flow-style`. Hitung setiap daftar yang diamati, misalnya dengan perintah di bawah. | Sekitar 10 Hz, **tepat 450** nilai setiap pesan. Jika gagal periksa aliran mentah, metadata, dan log normalizer. |
| TF | Di terminal terpisah jalankan `ros2 run tf2_ros tf2_echo map odom`, `ros2 run tf2_ros tf2_echo odom base_link` dan `ros2 run tf2_ros tf2_echo base_link laser_frame`. Periksa node penerbit dengan `ros2 topic info /tf_static --verbose`. | Seluruh rantai tersedia. Untuk pasangan base dan laser hanya satu penerbit, yaitu laptop. Periksa juga `ros2 topic hz /odom`. |
| Perintah | `ros2 topic info /cmd_vel_guard_input --verbose` dan `ros2 topic info /cmd_vel_driver --verbose`. Dengarkan keluaran dengan `ros2 topic echo /cmd_vel_driver`. | Operasi normal: tepat satu penerbit di setiap topik, berturut-turut Collision Monitor dan guard. Driver hanya berlangganan keluaran guard. Saat diam, semua komponen keluarannya nol. |

Untuk menghitung panjang setiap daftar range selama pengamatan, gunakan Python 3 dan PyYAML di laptop. Akhiri dengan Ctrl+C.

```sh
ros2 topic echo /scan_normalized --full-length |
  python3 -u -c 'import sys,yaml
for doc in yaml.safe_load_all(sys.stdin):
    if doc is not None: print(len(doc["ranges"]), flush=True)'
```

Normalisasi mempertahankan header dan durasi. Bin kosong berisi tak hingga. Scan tanpa satu pun jarak valid atau metadata yang rusak dibuang. Pantau laju keluaran dan batas umur scan pada Collision Monitor saat menguji sensor.

### Uji C: penghentian lokal

Tetap gunakan penyangga, master mati, dan orang yang siap memutus daya. Selesaikan gerbang di atas. Hentikan launch navigasi laptop sehingga Collision Monitor melepaskan topik uji. Pastikan jumlah penerbit `/cmd_vel_guard_input` menjadi nol sebelum mulai. Di robot, biarkan bridge dan driver aktif. Amati gerak kaki serta `/cmd_vel_driver` dari terminal lokal robot. Siapkan pengukuran waktu, misalnya rekaman yang menunjukkan saat input terputus dan kaki berhenti.

1. Pada **setiap percobaan**, angkat kaki robot sepenuhnya dari lantai. Dengan operator siap memutus daya, terbitkan perintah maju 0,10 m/s dari laptop selama beberapa detik. Nilai ini di atas ambang stop driver 0,05 dan di bawah batas guard 0,15 m/s. Pastikan CLI uji satu-satunya penerbit masukan guard.
2. Sebelum memutus masukan, amati **kaki bergerak stabil sekurangnya 1 detik** dan `linear.x` pada `/cmd_vel_driver` menunjukkan **0,10 m/s**. Jika salah satu syarat tidak terpenuhi, hentikan percobaan dan catat hasilnya **tidak sah**.
3. Pada percobaan pertama, hentikan CLI dengan Ctrl+C **tanpa mengirim nol**. Percobaan lulus hanya jika kaki berhenti dalam **≤0,7 detik** sejak masukan diputus dan semua komponen `/cmd_vel_driver` berubah menjadi nol. Catat waktu kedua kejadian. Jika kaki terus bergerak, operator segera memutus daya.
4. Ulangi langkah 1 dan 2. Kali ini putus Wi-Fi laptop saat CLI masih mengirim. Amati dari robot dan gunakan kriteria lulus yang sama. Matikan CLI **sebelum** menyambung Wi-Fi kembali. Kedua percobaan harus lulus sebelum melanjutkan.

```sh
ros2 topic pub --rate 10 /cmd_vel_guard_input geometry_msgs/msg/Twist '{linear: {x: 0.10}}'
```

Untuk meminta henti dari terminal, hentikan sumber gerak dan kirim beberapa nol. Penghentian fisik tetap utama karena perintah terminal memerlukan koneksi.

```sh
ros2 topic pub --rate 20 --times 5 /cmd_vel_guard_input geometry_msgs/msg/Twist '{}'
```

Guard menerbitkan pada 20 Hz dan menganggap masukan kedaluwarsa setelah 0,5 detik sejak penerimaan lokal terakhir. Respawn membuat proses baru mulai dengan nol. Saat guard mati, ada jeda sebelum proses pengganti dapat mengirim nol. Shutdown normal mencoba mengirim nol tiga kali. Pi mati, container terhenti mendadak, SIGKILL, gangguan serial, atau driver yang sudah berhenti dapat membuat setpoint terakhir bertahan. Ini pengaman perangkat lunak; hasil uji C harus diukur, bukan diasumsikan.

Untuk kalibrasi ambang sudut, jalankan ulang bridge dengan `ros2 launch robot_bridge robot_bridge.launch.py angular_deadband:=0.05`. Setelah pembatasan kecepatan, guard menolkan `angular.z` bila magnitudonya kurang dari ambang tersebut. Tepat pada ambang, perintah putar diteruskan. Pengaturan ini hanya meredam perintah putar sangat kecil.

Driver mengalikan perintah sudut dengan 40. Pada batas guard 0,5 rad/s, hasilnya paling besar 20, sedangkan DOGZILLALib menaikkan magnitudo perintah putar nonnol yang diterimanya menjadi minimal 30 satuan vendor. Ukur laju putar fisik sebelum menilai proporsionalitas atau keselamatan putaran.

### Uji D3: orientasi LiDAR dengan robot berdiri

Setelah C lulus, tempatkan robot berdiri diam. Jalankan kembali mode mapping tanpa master atau tujuan. Amati scan pada frame `base_link` (misalnya tampilan LaserScan di RViz laptop). Catat pantulan kaki sendiri dan apakah masuk zona henti. Letakkan sasaran bergantian tepat di depan dan di kiri robot: sasaran depan harus tampak pada +X dan sasaran kiri pada +Y. Hentikan bila salah satunya meleset. Jangan mengaktifkan gerak Nav2 sebelum keduanya benar.

Tinggi awal 0,18 m berasal dari pengamatan. Offset x/y nol belum diukur dan yaw −0,7853981634 rad masih hipotesis. Ukur pose sensor. Jika perlu hentikan launch dan jalankan kembali dengan `lidar_x:=...`, `lidar_y:=...`, `lidar_z:=...`, `lidar_roll:=...`, `lidar_pitch:=...` dan `lidar_yaw:=...` (meter/radian). Ulangi D3 dan cek hanya satu TF sensor.

### Bila multicast terhalang

Untuk Fast DDS, salin [profil unicast](fastdds_unicast.example.xml) ke luar repo. Ganti isi elemen `address` dengan alamat robot, lalu ekspor `FASTRTPS_DEFAULT_PROFILES_FILE` ke path absolut salinan itu di setiap terminal laptop. Robot mungkin memerlukan profil serupa dengan alamat `<IP_LAPTOP>`. Terapkan sebelum menjalankan ulang node dan daemon CLI (`ros2 daemon stop`). Ulangi pemeriksaan topik dan aliran scan. Profil ini mengarahkan discovery DDS ke peer, sedangkan perintah `ros2 multicast` tetap menguji multicast. [Initial peers pada Fast DDS 2.6](https://fast-dds.docs.eprosima.com/en/v2.6.10/fastdds/discovery/simple.html#initial-peers)

## Checkpoint lokal

Urutan kerja langkah demi langkah dan status uji terbaru ada di [runbook checkpoint rintangan](obstacle_checkpoint_runbook.md).

Gunakan mode ini untuk demonstrasi penghindaran rintangan di robot. Mode ini dapat berjalan tanpa laptop, peta, koordinat, odometri, atau Nav2. Keputusan berdasarkan jarak minimum valid dalam sektor depan LiDAR mentah. Bagian samping dan belakang robot dapat mengenai benda saat badan berputar meski sektor depan kosong.

1. Setelah review, di Windows jalankan `.\run.ps1 build`, `.\run.ps1 test` dan `.\run.ps1 lint`. Salin versi terbaru paket `robot_bridge` (termasuk `config/`) ke workspace container. Dari `/root/yahboomcar_ws`, jalankan `colcon build --base-paths src/robot_bridge --packages-select robot_bridge`, lalu `source install/setup.bash` di setiap terminal robot.
2. Angkat kaki robot sepenuhnya pada penyangga stabil. Siapkan operator di pemutus daya. Di host Pi, identifikasi lalu hentikan **app_dogzilla.py dan oled_dogzilla.py** lewat terminal proses atau `kill -TERM <PID>` setelah mencocokkan PID. Pastikan `fuser -v /dev/ttyAMA0` menunjukkan port bebas. Hentikan launch bridge lama, laptop_nav, Nav2, Collision Monitor dan semua penerbit CLI gerak.
3. Mulai LiDAR sesuai prosedur sensor di atas. Periksa `ros2 topic hz /scan` (sekitar 10 Hz) dan `ros2 topic echo /scan --once --field header`. Jam pada header harus sesuai jam ROS robot. Checkpoint mengabaikan TF laptop dan membaca sudut pada frame scan secara langsung.
4. Jalankan `ros2 launch robot_bridge robot_bridge.launch.py checkpoint_enabled:=true`. Sebelum resume, periksa penerbit dan penerima dengan perintah di bawah. Harus ada **tepat satu** penerbit pada masukan guard, yaitu `obstacle_checkpoint`, serta hanya `cmd_vel_guard` pada keluaran driver. Jika berbeda, hentikan demonstrasi. Flag ini tidak mematikan penerbit lain secara otomatis.

```sh
ros2 topic info /cmd_vel_guard_input --verbose
ros2 topic info /cmd_vel_driver --verbose
ros2 topic echo /checkpoint/state
ros2 topic echo /checkpoint/front_distance
ros2 topic echo /cmd_vel_guard_input
ros2 topic echo /cmd_vel_driver
```

Jalankan tiap `echo` di terminal terpisah. Dengan robot masih terkunci, letakkan kotak di depan pada jarak terukur dan periksa bahwa jarak sektor mengikuti kotak. Pusat sektor awal +45° dengan lebar total 30° masih perlu diverifikasi terhadap arah badan. Periksa juga sisi kiri. Bila pusat meleset, gunakan salinan `config/obstacle_checkpoint.yaml`, ubah `front_center_deg`, dan jalankan kembali dengan `checkpoint_params_file:=<path-absolut-yaml>`. Lakukan semua uji A–G dengan kaki terangkat.

| Uji | Tindakan operator | Hasil wajib |
|---|---|---|
| A | Nyalakan node tanpa memanggil resume. | LOCKED, semua komponen gerak nol meski sektor lapang. |
| B | Pastikan jarak depan >0,35 m selama tiga scan berurutan, lalu panggil layanan di bawah. | Respons sukses, FORWARD, x=0,10 m/s dan yaw nol. |
| C | Tempatkan kotak pada 0,20 < d ≤0,35 m. | TURN_RIGHT, x/y nol dan yaw −0,10 rad/s. Periksa gerak kaki mendukung putaran fisik ke kanan. Bila arah salah atau meragukan, matikan gerak dan periksa orientasi serta konfigurasi driver sebelum uji lantai. |
| D | Dekatkan kotak ke d ≤0,20 m. | LOCKED, masukan guard dan keluaran driver nol. |
| E | Jauhkan kotak kembali ke >0,35 m. | Tetap LOCKED dan nol. |
| F | Setelah tiga scan aman yang berurutan, panggil resume lagi. | FORWARD kembali. Resume dengan scan lama, tidak valid atau terlalu dekat harus ditolak. |
| G | Saat FORWARD, hentikan penerbit LiDAR. | LOCKED dan perintah nol paling lambat 0,55 detik sejak scan terakhir (timeout 0,5 detik + satu periode pada 20 Hz). Ukur keluaran driver dan respons kaki secara terpisah. Menghidupkan sensor kembali harus tetap memerlukan resume. |

```sh
ros2 service call /checkpoint/resume std_srvs/srv/Trigger '{}'
```

Putaran kembali ke maju setelah tiga scan lapang berurutan. Jika belum terkonfirmasi setelah putar melebihi 5 detik, node mengunci. Nilai NaN, tak hingga, sektor kosong, dan data tanpa jarak valid tidak dapat membuka kunci. `/checkpoint/front_distance` hanya diterbitkan saat tersedia; nilai terakhir di terminal bisa sudah lama. Gunakan state dan keluaran gerak untuk menilai stop.

Mulai uji lantai hanya setelah A–G lulus, sektor dan arah putar terverifikasi, serta area kosong dari orang dan benda lain. Tanda yaw negatif mengikuti konvensi putar kanan ROS. Besar perintah dapat dikalibrasi melalui `turn_speed_radps` pada YAML; arah fisik dan laju minimum DOGZILLALib tetap perlu diukur. Jika perlu memindahkan robot, putus daya gerak lebih dahulu, angkat dari badan dan hindari kaki atau sendi. Kegagalan Pi, container, serial atau daya dapat menghalangi stop perangkat lunak. Uji putus Wi-Fi dari 003b masih tertunda.

## Pemetaan dan navigasi

Setelah C, D3, dan gerbang lulus, gunakan launch pemetaan di atas untuk uji pelan di ruang kosong. Poligon monitor dan footprint masih harus dicocokkan dengan badan robot. Odometri mengintegrasikan **perintah**, sehingga slip, kaki terangkat atau gerak yang tidak terlaksana menyebabkan galat. Kalibrasi `linear_x_scale`, `linear_y_scale` dan `angular_scale` dengan membandingkan estimasi terhadap jarak dan sudut nyata. Terapkan nilai hasil ukur saat meluncurkan ulang bridge dengan argumen `linear_x_scale:=... linear_y_scale:=... angular_scale:=...`. Galat posisi <30 cm belum terbukti.

Di terminal kedua, simpan peta dengan `ros2 run nav2_map_server map_saver_cli -f <path>`. Ganti placeholder dengan nama dasar yang dapat ditulis. Periksa YAML dan gambar peta, lalu hentikan launch pemetaan sebelum menjalankan:

```sh
ros2 launch robot_bringup laptop_nav.launch.py mode:=navigation map:=<path>.yaml
```

Tetapkan pose awal AMCL pada peta dan ulangi pemeriksaan TF. Aktifkan master hanya dengan koordinat survei pada peta yang sama, melalui `use_master:=true plants_db:=<path-data-survei>`. Master dapat langsung mengirim tujuan pertama ketika server siap.

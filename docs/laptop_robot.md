# Navigasi laptop dan robot

| Perangkat | Proses | Data |
|---|---|---|
| Laptop, Ubuntu 22.04 di WSL2 | SLAM Toolbox saat pemetaan, AMCL saat navigasi, Nav2, Collision Monitor, master opsional | Menerima scan dan transformasi, mengirim perintah gerak |
| Pi 5, container Yahboom ros-humble:3.8 | oradar_lidar dan yahboom_base | Menerbitkan scan, menerima perintah gerak. Odometri dan nama frame menunggu pemeriksaan 003b |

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

## Robot lab

Perintah berikut untuk dua terminal di container Yahboom yang sudah ada. Urutan ini belum diuji pada robot lab. Seluruh instalasi dan build dilakukan di laptop.

```sh
ros2 launch oradar_lidar ms200_scan.launch.py
```

```sh
ros2 launch yahboom_base yahboom_base.launch.py
```

## Memeriksa koneksi sebelum bergerak

Ganti placeholder alamat dengan alamat setempat. Berhenti pada langkah pertama yang gagal.

| Langkah | Pemeriksaan | Hasil yang diharapkan | Bila gagal |
|---|---|---|---|
| 1 | Hubungkan laptop ke hotspot robot secara manual. | Windows terhubung dan mendapat alamat jaringan. | Periksa sambungan Wi-Fi sebelum membuka ROS. |
| 2 | Windows: `ping <IP_ROBOT>`. WSL: `ping -c 4 <IP_ROBOT>`. | Keduanya menerima balasan. | Jika hanya WSL gagal, periksa mode jaringan dan firewall. Jika keduanya gagal, periksa alamat, rute, dan izin ICMP. |
| 3 | Jalankan `ros2 multicast receive` di robot, lalu `ros2 multicast send` di laptop. Tukar peran. | Pesan diterima dalam kedua arah. | Discovery multicast mungkin terhalang hotspot atau firewall. Periksa aturan atau coba unicast di bawah. |
| 4 | Nyalakan LiDAR. Di laptop jalankan `ros2 topic list` lalu `ros2 topic hz /scan`. | Topik terlihat dan sampel berulang dengan laju terukur. | Bandingkan dengan hasil di robot. Periksa driver, domain, RMW dan kecocokan QoS pembaca dengan penerbit. |
| 5 | Jalankan `date +%s.%N` hampir bersamaan pada kedua sisi. Catat selisih dan jeda pembacaan. | Jam selaras terhadap toleransi TF yang dipakai. | Sinkronkan jam sebelum menafsirkan galat transformasi. |
| 6 | Nyalakan driver. Di laptop jalankan `ros2 run tf2_ros tf2_echo odom base_link`. Periksa juga `/odom` dan transformasi dari base ke frame pada header `/scan`. | Transformasi terkini tersedia dan scan dapat ditempatkan terhadap robot. | Tunda gerak. Catat frame sebenarnya, penerbit odometri dan posisi sensor untuk 003b. |

### Bila multicast terhalang

Untuk Fast DDS, salin [profil unicast](fastdds_unicast.example.xml) ke luar repo. Ganti isi elemen `address` dengan alamat robot, lalu ekspor `FASTRTPS_DEFAULT_PROFILES_FILE` ke path absolut salinan itu di setiap terminal laptop. Robot mungkin memerlukan profil serupa dengan alamat `<IP_LAPTOP>`. Terapkan sebelum menjalankan ulang node dan daemon CLI (`ros2 daemon stop`). Ulangi pemeriksaan topik dan aliran scan. Profil ini mengarahkan discovery DDS ke peer, sedangkan perintah `ros2 multicast` tetap menguji multicast. [Initial peers pada Fast DDS 2.6](https://fast-dds.docs.eprosima.com/en/v2.6.10/fastdds/discovery/simple.html#initial-peers)

## Pemetaan dan navigasi

Mulai pemetaan dengan master mati. Periksa `ros2 topic info /cmd_vel --verbose`: selama operasi normal hanya Collision Monitor yang menerbitkan ke driver. Sebelum gerak pertama, siapkan penghentian fisik di robot dan gunakan ruang kosong. Batasi gerak uji ke 0,15 m/s dan 0,5 rad/s. Poligon monitor masih contoh Humble, posisi LiDAR dan ukuran robot belum diukur.

```sh
ros2 launch robot_bringup laptop_nav.launch.py mode:=mapping
```

Setelah peta terisi, di terminal kedua simpan peta dengan `ros2 run nav2_map_server map_saver_cli -f <path>`. Ganti `<path>` dengan nama dasar dan folder yang dapat ditulis. Periksa file YAML serta gambar petanya. Hentikan launch pemetaan sebelum membuka mode navigasi.

```sh
ros2 launch robot_bringup laptop_nav.launch.py mode:=navigation map:=<path>.yaml
```

Tetapkan pose awal AMCL pada peta, lalu periksa transformasi `map` ke `base_link` sebelum mengirim tujuan. Aktifkan master hanya setelah data tanaman berisi koordinat hasil survei pada peta ini. Tambahkan `use_master:=true plants_db:=<path-data-survei>` saat meluncurkan ulang navigasi. Master dapat langsung mengirim tujuan pertama setelah server siap.

Untuk meminta berhenti, batalkan tujuan aktif dan kirim perintah nol:

```sh
ros2 topic pub --once /cmd_vel geometry_msgs/msg/Twist "{}"
```

Perintah sekali kirim dapat tertimpa perintah berikutnya dan memerlukan koneksi. Orang di dekat robot harus siap menghentikannya secara fisik. Respons driver saat Wi-Fi putus belum diketahui. Lakukan uji 003b di area kosong sebelum menggunakan robot dekat tanaman atau orang.

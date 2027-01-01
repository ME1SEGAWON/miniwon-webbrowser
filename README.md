# Miniwon Browser

Fork Windows x64 dari [Madify 1.3.1](https://github.com/madriztra/Madify-Source/tree/e4d202065916a1b9bc454db65fa1f6861e101509). Ini proyek independen. Kode asli berlisensi MIT. Lihat [LICENSE](LICENSE) dan [THIRD-PARTY.md](THIRD-PARTY.md) untuk atribusi dan lisensi filter.

## Build lokal di PC Windows 11 x64

Unduh **Code → Download ZIP**, ekstrak seluruh ZIP ke folder baru, lalu klik dua kali **MULAI.cmd**. Skrip memeriksa komponen yang dibutuhkan dan meminta persetujuan sebelum memasang alat yang belum ada melalui WinGet atau Rustup. Siapkan ruang beberapa GB. Jika Visual Studio sudah ada tanpa komponen C++, buka Visual Studio Installer dan pilih Modify → Desktop development with C++ serta Windows SDK. Jalankan lagi setelah instalasi selesai.

Setelah berhasil, folder `dist` terbuka. Jalankan `Miniwon.exe`. Gunakan aplikasi tanpa hak administrator. Bila gagal, periksa `build.log`. Hash EXE hasil build lokal bisa berbeda dari runner GitHub karena perbedaan lingkungan kompilasi.

## Menggunakan aplikasi dari GitHub Actions bila build tersedia

Buka [Actions](https://github.com/ME1SEGAWON/miniwon-webbrowser/actions/workflows/windows.yml), pilih build sukses yang sesuai dengan commit yang ditinjau, lalu unduh artefak **Miniwon-Windows-x64**. Ekstrak ke folder baru dan baca [BACA-DULU.txt](BACA-DULU.txt). Sebelum membuka aplikasi, cocokkan hasil perintah PowerShell ini dengan SHA-256 pada ringkasan build.

```powershell
Get-FileHash .\Miniwon.exe -Algorithm SHA256
```

Tidak perlu instalasi atau hak administrator. Profil di luar folder EXE, di `%LOCALAPPDATA%\MiniwonBrowser`. Sesi normal tetap disimpan di PC. WebView2 Evergreen diperlukan.

## Migrasi lokal dari Brave

Gunakan Python 3.11+ dengan Tk dan SQLite. Tidak ada paket pip tambahan. Lihat [langkah lengkap dan batas impor](BACA-DULU.txt). Coba profil uji lebih dulu.

1. Untuk menyimpan tab, tekan **Ctrl+Shift+D** pada setiap jendela Brave dan beri nama folder **Miniwon Tabs**. Jika perlu, ekspor kata sandi sendiri melalui pengelola kata sandi Brave. Simpan CSV secara lokal di luar proyek. Isinya terbaca tanpa enkripsi.
2. Tutup Brave. Klik **MIGRASI-BRAVE.cmd** atau gunakan **Pengaturan → Akun dan data → Pindah dari Brave** di jendela biasa. Pilih profil, kategori dan, jika diperlukan, file CSV yang sesuai.
3. Tekan **Periksa dan lanjutkan**, baca ringkasan dan konfirmasi. Pilih hasilnya melalui menu **Profil** di Miniwon. Ulangi untuk profil lain. Impor selalu membuat profil baru.
4. Untuk memeriksa kontak dan kata sandi, buka **Brankas lokal**, pilih profil serta jenis data, lalu **Buka daftar**. Hapus CSV dan salinan setelah verifikasi. Jangan bagikan folder profil atau CSV.

| Kategori | Hasil impor |
| --- | --- |
| Bookmark | Sampai 50.000 bookmark HTTP(S) beserta jalur folder yang berisi tautan. Duplikat URL dalam folder yang sama digabung. |
| Riwayat | Sampai 50.000 kunjungan. Jika tabel kunjungan tidak tersedia, impor waktu kunjungan terakhir per URL. |
| Unduhan | Sampai 2.000 catatan unduhan selesai. File tetap di lokasi asal. |
| Tab | Sampai 300 URL dari folder Miniwon Tabs. Tab beranda aktif saat profil pertama dibuka. Status formulir, grup, pin dan posisi gulir tidak ikut. |
| Pengaturan | Bahasa dan mesin pencari yang dikenali, bilah bookmark, pemulihan tab dan beberapa preferensi. Pilihan keamanan Miniwon tetap berlaku. |
| Ekstensi | Sampai 500 ID sebagai tautan di folder bookmark Ekstensi Brave. Buka satu tautan, pilih **Tinjau** pada bilah alamat lalu **Pasang** jika penerbit dan izin sesuai. Hanya sebagian ekstensi Manifest V3 tanpa akses situs yang didukung. Tanpa salinan kode atau konfigurasi dari Brave. |
| Kontak | Nama, alamat, email dan nomor telepon dari tabel alamat yang dikenali. Salin satu kolom secara manual. |
| Kata sandi | Sampai 10.000 entri dari CSV pilihan pengguna. Brankas lokal dengan tampilan sementara, tanpa pengisian otomatis. |

Alat impor membaca file lokal yang dipilih tanpa koneksi jaringan. Jika database masih aktif, kategori terkait bisa dilewati. Beberapa URL, termasuk yang memuat parameter autentikasi umum, disaring. URL lain masih bisa memuat informasi pribadi. Laporan jumlah dan peringatan disimpan di migrasi.json di profil tujuan.

Kata sandi dan kontak disimpan menggunakan Windows DPAPI. Proses lain dengan akses ke akun Windows yang sama bisa memiliki akses. Bookmark, riwayat, tab, pengaturan, nama berkas dan daftar ekstensi disimpan sebagai JSON biasa. Untuk menghapus brankas, baca BACA-DULU.txt.

Cookie, token, sesi login, passkey, kartu pembayaran, penyimpanan situs, data internal ekstensi, Wallet, Rewards dan Brave Sync tidak disalin. Masuk lagi lewat situs resmi. Pertahankan Brave sampai hasil diverifikasi.

## Keamanan dan pembaruan

Akun aplikasi, sinkronisasi Drive, updater, pengisian otomatis serta penyimpanan kata sandi otomatis WebView2 dinonaktifkan. Sertifikat server yang bermasalah ditolak. Profil baru memakai Quad9 DoH, pemblokir iklan dan dialog simpan unduhan. Terjemahan opsional memproses teks melalui Google. Meninjau ekstensi menghubungi Google. Pemasangan memerlukan tindakan pengguna dan pembaruan ekstensi dilakukan manual.

Aplikasi belum ditandatangani. Jangan menonaktifkan proteksi Windows. Build sukses tidak menjamin keamanan aplikasi. Tetap perbarui WebView2 dan tinjau patch upstream secara berkala.

## Build dari source

Gunakan Windows x64 dengan Rust stable MSVC, Visual Studio Build Tools untuk C++ dan Windows SDK. Jalankan `Build-Windows.cmd`. Perintah tersebut menjalankan tes dan kompilasi dengan Cargo.lock, lalu menulis hasil ke `dist`. Koneksi internet diperlukan saat mengambil dependency pertama kali. Nama crate internal tetap `madify`.

## Pemeriksaan manual setelah build

Gunakan profil uji tanpa akun penting. Periksa tampilan awal, pemuatan situs HTTPS, penolakan sertifikat tidak sah, dialog unduhan, impor bookmark HTML dan penghapusan data situs. Tutup dan buka lagi untuk memeriksa persistensi profil. Konfirmasi tidak ada permintaan OAuth, sinkronisasi atau updater Madify saat idle. Jangan memakai data pengguna sungguhan untuk pengujian.


## Tes migrasi

Jalankan `python -B -m unittest -v test_migrasi` dari folder proyek. Pengujian menggunakan data sintetis di folder sementara. Dua pengujian khusus Windows memeriksa DPAPI dan pembuatan jendela Tk. GitHub Actions juga menjalankan pengujian Rust sebelum kompilasi rilis.

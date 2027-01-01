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

## Perubahan pada versi ini

- Menghapus login aplikasi melalui Google, server perantara OAuth, dan sinkronisasi Drive. Login di situs tetap mengikuti kebijakan masing-masing situs.
- Menghapus pencarian profil browser lain serta impor cookie, riwayat, dan password. Impor bookmark melalui pilihan file pengguna tetap tersedia.
- Mematikan penyimpanan otomatis password dan pengisian formulir umum. Menolak sertifikat server bermasalah tanpa tombol pengecualian.
- Menonaktifkan pemasangan ekstensi eksternal melalui UI serta pemuatan daftar ekstensi pengguna. Pemblokir bawaan tetap tersedia. Pembaruan aplikasi manual, tanpa pemasang Madify.
- Profil baru menggunakan Quad9 DoH, pemblokir iklan, dan dialog simpan unduhan. Penyedia DNS dapat diubah. Terjemahan opsional memproses teks melalui Google. Profil lokal tidak berarti seluruh aktivitas offline.

Aplikasi belum ditandatangani. Jangan menonaktifkan proteksi Windows. Build sukses tidak menjamin keamanan aplikasi. Tetap perbarui WebView2 dan tinjau patch upstream secara berkala.

## Build dari source

Gunakan Windows x64 dengan Rust stable MSVC, Visual Studio Build Tools untuk C++ dan Windows SDK. Jalankan `Build-Windows.cmd`. Perintah tersebut menjalankan tes dan kompilasi dengan Cargo.lock, lalu menulis hasil ke `dist`. Koneksi internet diperlukan saat mengambil dependency pertama kali. Nama crate internal tetap `madify`.

## Pemeriksaan manual setelah build

Gunakan profil uji tanpa akun penting. Periksa tampilan awal, pemuatan situs HTTPS, penolakan sertifikat tidak sah, dialog unduhan, impor bookmark HTML dan penghapusan data situs. Tutup dan buka lagi untuk memeriksa persistensi profil. Konfirmasi tidak ada permintaan OAuth, sinkronisasi atau updater Madify saat idle. Jangan memakai data pengguna sungguhan untuk pengujian.

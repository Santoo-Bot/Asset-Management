# CLAUDE.md — Aset GA

Aplikasi Android **offline-first** "Aset GA" (Sistem Manajemen Aset & Inventaris) untuk tim General Affair.
Pengguna proyek berkomunikasi dalam **Bahasa Indonesia**; semua teks UI, pesan error, komentar kode, dan pesan commit memakai Bahasa Indonesia.

## Stack
- Kotlin 2.1, Jetpack Compose Material 3, MVVM + Clean Architecture ringan, Hilt, Room 2.7 (DB versi **14**), Navigation Compose (route `@Serializable`), Paging 3, WorkManager, CameraX + ML Kit, ZXing, Coil.
- minSdk 26, target/compileSdk 36, JDK 17. Package `id.perusahaan.asetga` (debug: suffix `.debug`).
- XLSX ditulis/dibaca sendiri (`domain/excel`, tanpa Apache POI).

## Struktur
```
app/src/main/java/id/perusahaan/asetga/
  data/local      Room: entity, dao, AppDatabase (+ object Migrations, DefaultData)
  data/repository implementasi repository (cek peran + audit log di sini)
  data/file       foto, label PDF/PNG, export/import, backup, opname & asuransi file
  domain/         model, repository (interface), validation, calc, excel, security, session
  ui/             theme (BCA Life, biru #0060AF), components, navigation, feature/<layar>
app/src/debug     data contoh (debug saja) · app/src/release  pengganti no-op
```
UI hanya bergantung pada interface `domain/repository`.

## Build & verifikasi
- Build lokal di lingkungan cloud biasanya **tidak bisa** (Google Maven diblokir). Verifikasi lewat GitHub Actions: setiap push ke `main` menjalankan `testDebugUnitTest` + `assembleDebug` dan menerbitkan Release `build-N` berisi `aset-ga-debug-N.apk`.
- Pantau: `gh run list --repo Santoo-Bot/Asset-Management --limit 1`, lalu `gh run view <id> --log-failed`. GraphQL `gh` bisa diblokir; pakai `gh api repos/...` (REST).
- Test: unit (domain) + Room via Robolectric (`app/src/test`). Tambah/ubah test setiap mengubah perilaku.

## Aturan wajib
1. **Jangan menambah menu/tombol yang tidak diminta.** Letakkan aksi baru di menu/dialog yang sudah ada bila memungkinkan.
2. **Tidak ada soft delete.** Hapus = permanen + audit log. Master data hanya bisa dihapus bila tidak dipakai (pesan menyebut pemakainya). Hapus aset, barang, pengguna, master: butuh centang Hapus di modulnya (templat: hanya Admin GA).
3. **Setiap perubahan skema Room = migrasi baru** di `Migrations` (jangan destructive). Migrasi harus **aman dijalankan ulang** (`addColumnIfMissing`, `CREATE ... IF NOT EXISTS`, `INSERT OR IGNORE`). Perbarui `MigrationTest`/`MigrationRerunTest`.
4. **Audit log atomik**: tulis perubahan data dan catatan audit dalam satu transaksi. Riwayat perubahan hanya mencatat field yang berubah (lama → baru).
5. **Hak akses per modul** (sejak 18/12/2026) diperiksa di UI **dan** repository: Android `SessionManager.denyUnless(AppModule, Access)` / `User.can(...)`, desktop `session.require(Module, Access)` / `session.can(...)`. 12 modul sesuai menu × Lihat/Tambah/Ubah/Hapus (`domain/model/Permissions.kt` = `desktop/asetga/core/permissions.py`). Peran Admin GA / Staf GA / Viewer = **templat** centang; kolom `users.permissions` (NULL = templat, mis. "ASSET=RCUD;STOCK=R"). Selalu harus ada ≥ 1 pengguna aktif dengan akses penuh modul Pengguna. Pemetaan: import = Tambah (perbarui = Ubah), export/label = Lihat, Write Off = Ubah aset, transaksi stok = Ubah stok, Backup: Tambah = buat backup, Ubah = restore, Hapus = hapus seluruh data; pengaturan residu & nama perusahaan = Ubah master data. Modul/tombol baru wajib memakai pemeriksaan ini.
6. Tindakan berbahaya (reset data, restore, hapus pengguna, PIN, matikan kunci) minta konfirmasi kata sandi (`ReauthViewModel`).
7. Kolom baru template import aset **ditambahkan di akhir**; urutan kolom yang ada tidak diubah (kecuali pengguna meminta urutan baru, seperti 30/11/2026). Import mencocokkan kolom lewat nama judul.
11. **Paritas Android ↔ desktop (permintaan pengguna 30/11/2026):** setiap perubahan fitur, aturan, data, template, atau teks di satu platform **otomatis dikerjakan juga di platform lainnya** dalam pekerjaan yang sama (commit Android + `desktop/`), lalu kirim APK dan zip desktop. Tampilan disesuaikan dengan pola masing-masing platform (HP vs laptop), tetapi fungsi dan aturannya sama. Bila perubahan memang hanya cocok untuk satu platform (mis. kamera HP, menu samping laptop), sebutkan ke pengguna. Daftar perbedaan yang masih ada: `konteks-proyek.md` bagian "Perbedaan Android vs desktop".
8. Galat di dalam bottom sheet/dialog ditampilkan dengan `ErrorBanner` (snackbar tertutup sheet).
9. Format Indonesia: Rupiah `Rp 1.250.000`, tanggal `dd/MM/yyyy` / "5 Jan 2025" (`util/Fmt`).
10. **Keystore rilis tidak pernah di-commit.** `app/signing/debug.keystore` sengaja ada di repo (pengecualian di `.gitignore`) agar APK debug bisa di-update tanpa uninstall.

## Konsep domain penting
- **Status aset = master data** (`asset_statuses`). 5 bawaan memakai id tetap: `DIGUNAKAN`, `TERSEDIA`, `DALAM_PERBAIKAN`, `PROPOSE_WRITE_OFF`, `WRITE_OFF`. `AssetStatus` adalah `data class(id)`; nama dari `AssetStatusNames` (diisi dari master saat app start).
  **Write Off** = status sistem: tidak bisa dihapus (nama boleh diubah); penyusutan berhenti; tidak ikut dashboard, opname, asuransi.
- Kondisi aset: `BAIK`, `RUSAK` (enum).
- Divisi → Departemen (departemen wajib punya divisi; aset mengikuti divisi departemennya).
- Kode aset otomatis `TAHUN-NNN` (mis. `2026-001`); sejak 30/11/2026 tanpa prefix kategori. Kolom `categories.codePrefix` tetap ada di skema (unik, wajib) tetapi tidak ditampilkan; kategori baru mengisinya dengan id kategori. Kode lama `PREFIX-TAHUN-NNN` tetap berlaku. Kode QR wajib (boleh sama dengan kode aset); scan cocok dengan kode aset atau kode QR.
- Kelengkapan aset: teks dipisah koma (`Accessories.normalize`). Vendor aset dari master Vendor.
- Stock opname: buat sesi → tambah aset (pilih / upload Excel) → cek fisik (scan / tandai, kondisi fisik + catatan) → selesai & laporan Excel. Sesi selesai tidak bisa diubah.
- Asuransi: tipe & perusahaan asuransi (master), polis, aset per polis (manual / scan / upload).
- Label QR: ukuran cetak **50 × 20 mm**, 1 label per halaman PDF; isi: QR, kode QR (1 baris, huruf menyesuaikan), kategori.
- Foto disimpan di `filesDir/photos` (path relatif di DB); foto yatim dibersihkan saat app dibuka.
- Backup terenkripsi (AES-256-GCM, PBKDF2) sesuai hak akses modul Backup; passphrase tidak disimpan di mana pun.

## Commit
Pesan commit dalam Bahasa Indonesia, ringkas, menjelaskan apa & kenapa. Jangan commit/push ke branch lain kecuali diminta.

## Aplikasi desktop (Windows) — folder `desktop/`
- Python 3.12 + PySide6 (Qt 6), dibungkus PyInstaller (satu folder, portable). Data di `<folder exe>/data` (`aset_ga.db` + `photos/`).
- **Database identik dengan Room Android**: tabel dibuat dari `desktop/asetga/resources/room_schema.json` (skema Room, dilampirkan di Release `build-N`), termasuk `room_master_table` & `user_version`. Format backup `.gabak`, hash kata sandi, nilai enum, tanggal (epochDay) sama dengan Android → backup bisa dipindah HP ↔ laptop.
- Bila skema Room berubah: salin JSON skema baru (`room-schema-N.json` di Release `build-N`), tambah langkah di `core/db.py` `MIGRATIONS` (database laptop lama & backup lama dimutakhirkan otomatis, sama dengan Migrations Android), sesuaikan `desktop/asetga/core`, jalankan `python desktop/tools/make_android_fixture.py` (memperbarui fixture `DesktopCompatTest`). CI Android memberi peringatan bila skema desktop tertinggal.
- `asetga/core` = logika tanpa Qt (aturan sama dengan repository Android: peran, audit atomik, hapus permanen, Write Off). `asetga/ui` = layar.
- Test: `cd desktop && python -m pytest -q tests`. CI `.github/workflows/desktop.yml` (windows-latest) → Release `desktop-N` berisi `AsetGA-desktop-N.zip`.

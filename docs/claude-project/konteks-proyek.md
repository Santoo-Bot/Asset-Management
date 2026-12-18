# Konteks proyek — Aset GA

> Unggah file ini (dan `CLAUDE.md` di root repo) sebagai **pengetahuan project** di Claude Project. Perbarui bila ada keputusan baru.

## 1. Ringkasan
- **Aplikasi:** Aset GA — Sistem Manajemen Aset & Inventaris untuk tim General Affair.
- **Platform:** Android (minSdk 26), offline-first, dan **aplikasi desktop Windows** (exe portable, lihat bagian 8). Data tersimpan di database lokal tiap perangkat; **belum ada server/sinkronisasi** dan belum ada versi web.
- **Repo:** GitHub `Santoo-Bot/Asset-Management`, branch `main`.
- **Distribusi saat ini:** APK debug dari GitHub Releases (`build-N`, `aset-ga-debug-N.apk`), dipasang lewat GitHub Mobile. APK debug bisa di-update tanpa uninstall karena kunci debug tetap. Desktop: Release `desktop-N` berisi `AsetGA-desktop-N.zip`. **Sejak 30/11/2026 file zip/APK dikirim langsung di chat** (pengguna tidak ingin mengunduh lewat GitHub).
- **Bahasa:** seluruh aplikasi dan komunikasi dalam Bahasa Indonesia. Tema warna BCA Life (biru #0060AF), terang/gelap.
- **Paritas (30/11/2026):** setiap perubahan di satu platform otomatis dikerjakan juga di platform lain (CLAUDE.md aturan 11). Perbedaan yang masih ada: bagian 9.

## 2. Peran & hak akses pengguna
**Sejak 18/12/2026 hak akses diatur per pengguna per modul** dengan checkbox Lihat / Tambah / Ubah / Hapus. Peran menjadi **templat** centang; bila centang diubah, label peran tampil "Kustom".

| Peran (templat) | Isi centang |
|---|---|
| Admin GA | Semua modul, semua akses |
| Staf GA | Lihat + Tambah + Ubah: Aset, Servis, Stok, Stock opname, Asuransi; Lihat + Tambah: Mutasi; Lihat: Dashboard, Label & Scan, Master data, Audit log. Tanpa Pengguna & Backup |
| Viewer | Lihat saja: semua modul kecuali Pengguna & Backup |

Modul (sesuai menu): Dashboard, Aset, Mutasi, Servis, Stok, Stock opname, Asuransi, Label & Scan, Master data, Pengguna, Audit log, Backup & restore. Akses yang tidak berlaku tidak diberi kotak (mis. Dashboard, Label & Scan, Audit log hanya Lihat; Mutasi Lihat/Tambah; Servis Lihat/Tambah/Ubah).
Pemetaan aksi khusus: import = Tambah (mode perbarui = Ubah), export & cetak label = Lihat, Write Off = Ubah aset, transaksi stok masuk/keluar = Ubah stok, Backup: Tambah = buat backup, Ubah = restore, Hapus = hapus seluruh data; pengaturan residu & nama perusahaan = Ubah master data.
Aturan: Tambah/Ubah/Hapus otomatis ikut mencentang Lihat; menu/tab tampil hanya bila modul boleh dilihat; minimal satu pengguna aktif harus punya akses penuh modul Pengguna; perubahan hak akses tidak meminta kata sandi (keputusan pengguna) tetapi tercatat di audit log (hanya modul yang berubah).

Login kata sandi + PIN/biometrik, kunci otomatis setelah 1 menit di latar belakang, pembatasan percobaan login (jeda bertahap). Tindakan berbahaya (reset data, restore, hapus pengguna, atur PIN, mematikan kunci) meminta kata sandi lagi.

## 3. Fitur
| Modul | Isi |
|---|---|
| Aset | Daftar dengan cari, filter (kategori, lokasi, divisi, departemen, kondisi, status), urutkan, **kotak centang per aset & Pilih semua**, hapus permanen. Form dengan foto di paling atas. Detail dengan foto 1:1 (**ketuk/klik → layar penuh, zoom, Unduh dengan nama file = kode aset**), nilai buku & penyusutan garis lurus, riwayat perubahan |
| Field aset | Kode Aset, Kode QR, Nama, Kategori, No. Seri, Tgl & Harga Perolehan, Lokasi, Divisi, Departemen, Kondisi (Baik/Rusak), Status (master), Garansi, Catatan, Pengguna/Detail Lokasi, **Kelengkapan** (dipisah koma), **Vendor** (master), Nomor PR/PO/GR, Pemohon Pembelian, Nomor & Tanggal Memo, Tindak Lanjut, Berita Acara Serah Terima |
| Kode aset | Otomatis **TAHUN-NNN** (mis. 2026-001) bila dikosongkan; **tanpa prefix kategori sejak 30/11/2026**. Kode lama (mis. IT-2024-001) tetap berlaku |
| Scan & label | Scan QR/barcode (kode aset atau kode QR). Label 50 × 20 mm: QR, kode QR (1 baris), kategori; PDF 1 label/halaman, PNG, cetak |
| Mutasi | Hanya Lokasi dan Pengguna/Detail Lokasi |
| Servis | Jenis, vendor, biaya, foto, jadwal berikutnya |
| Stok | Barang habis pakai, transaksi masuk/keluar, status Reorder |
| Stock opname | Buat sesi (nama, tanggal) → tambah aset (pilih dari daftar / upload Excel kode aset atau kode QR) → cek fisik (scan atau tandai Ditemukan/Tidak ditemukan + kondisi fisik + catatan) → Selesai & laporan Excel (ringkasan, hasil, tidak ditemukan, rusak, di luar daftar). Hasil opname tidak mengubah data aset |
| Asuransi | Master tipe asuransi & perusahaan asuransi; polis (periode, premi, nilai pertanggungan); aset per polis lewat pilih manual, scan, atau upload Excel; status polis Aktif/Segera berakhir/Berakhir |
| Dashboard & pengingat | Ringkasan aset, nilai buku, garansi, servis jatuh tempo, stok reorder; notifikasi harian |
| Import/Export | Template import aset dengan dropdown; mode tambah baru atau **perbarui aset yang ada** (dicocokkan lewat Kode Aset, sel kosong = nilai lama). Import membaca kolom lewat **nama judul** (bukan posisi). Export Excel/CSV |
| Backup | Backup terenkripsi (AES-256) database + foto, sesuai hak akses modul Backup & restore (Tambah = buat, Ubah = restore); passphrase tidak disimpan di mana pun |
| Master data | Kategori (nama, umur ekonomis, residu — **tanpa kode prefix**), Lokasi, Divisi, Departemen (di bawah Divisi), Vendor, Satuan, Tipe asuransi, Perusahaan asuransi, **Status aset** |
| Pengguna | Tambah/ubah/hapus pengguna, atur ulang kata sandi, **tabel checkbox hak akses per modul** (kotak semua per kolom, klik nama modul = semua akses modul itu), peran sebagai templat |
| Lainnya | Audit log, pengaturan, hapus seluruh data, laporan crash |

## 4. Urutan kolom template import aset
**Desktop (atas permintaan pengguna 30/11/2026):** Kode Aset*, Kode QR*, Nama Aset*, Kategori*, No. Seri, Tgl Perolehan*, Harga Perolehan*, Garansi s/d, Kelengkapan, Kondisi*, Catatan, Status*, Lokasi*, Pengguna / Detail Lokasi, Divisi, Departemen, Vendor, Nomor PR, Nomor PO, Nomor GR, Pemohon Pembelian, Nomor Memo, Tanggal Memo, Tindak Lanjut, Berita Acara Serah Terima.
**Android (belum diubah):** Kode Aset*, Kode QR*, Nama Aset*, Kategori*, No. Seri, Tgl Perolehan*, Harga Perolehan*, Lokasi*, Divisi, Departemen, Kondisi*, Status*, Garansi s/d, Catatan, Pengguna / Detail Lokasi, Nomor PR, Nomor PO, Nomor GR, Pemohon Pembelian, Nomor Memo, Tanggal Memo, Tindak Lanjut, Berita Acara Serah Terima, Kelengkapan, Vendor.
Karena import dicocokkan lewat nama judul kolom, template keduanya saling bisa diimpor. Kolom baru tetap ditambahkan di akhir kecuali pengguna meminta urutan lain.

## 5. Keputusan yang sudah disepakati
- Tidak ada soft delete di mana pun; aset yang dulu "terhapus" sudah dipulihkan menjadi aktif.
- Master data bisa dihapus (bukan dinonaktifkan) bila tidak dipakai. Tombol "Tampilkan nonaktif" dihapus.
- Aset Write Off tetap tampil di daftar aset (bertanda) dan ikut "Pilih semua".
- Riwayat mutasi/opname tidak menahan penghapusan lokasi/departemen.
- Pengguna tidak ingin menu/tombol tambahan yang tidak diminta.
- Kunci debug disimpan di repo atas permintaan pengguna; keystore rilis tidak boleh di-commit.
- **Desktop (27/11/2026):** dipakai satu orang di satu laptop; semua modul Android akan dipindah; data HP ↔ laptop dipindah **manual lewat file backup `.gabak`** (restore mengganti seluruh data, jadi hanya satu perangkat yang dipakai mengubah data pada satu waktu). Login desktop cukup kata sandi.
- **Tampilan desktop (27/11/2026):** gaya "modern lembut" disetujui lewat mockup (kanvas desain "Aset GA Desktop — Tampilan Baru"); hanya desktop yang dirombak (Android tetap). Tahap 3 memakai gaya yang sama.
- **Desktop (28/11/2026, permintaan pengguna):** ikon sama dengan Android; Dashboard analisis jadi halaman pertama; tabel aset dengan cari per kolom, kolom bisa digeser & diceklis, tanpa teks terpotong; **detail aset di halaman sendiri** (menggantikan panel samping); tombol Tambah aset berisi Manual / Import / Unduh template; Export .xlsx terpisah (aset yang tampil); import/export dipindah ke modul masing-masing (Stok, Servis); Backup & restore jadi menu sendiri; export hanya .xlsx (CSV tidak lagi ditawarkan di desktop).
- **Desktop (28–30/11/2026, permintaan pengguna):**
  - Menu samping tidak lagi berubah sendiri menurut ukuran jendela; ada tombol **Ciutkan/Lebarkan menu** (pilihan diingat). Aplikasi dibuka **layar penuh (maximized)**.
  - Detail aset dikelompokkan seperti Android: Informasi, Nilai & penyusutan, Pengadaan, Memo & serah terima, Garansi, Write off (satu kolom).
  - Tombol **Kolom** membuka panel melayang: seret tiap kolom untuk mengurutkan, sakelar tampil/sembunyi, langsung diterapkan.
  - Perombakan UI/UX tahap A–C: semua tabel memakai komponen yang sama (cari per kolom, urut, Kolom); **bilah aksi kontekstual** saat baris dipilih (menggantikan tombol yang selalu tampil); tampilan kosong bergambar; form aset per bagian dua kolom; login dua panel; transisi halus.
- **Kode prefix kategori dihapus (30/11/2026)** di Android & desktop. Skema database **tidak diubah**: kolom `categories.codePrefix` (unik, wajib) tetap ada tetapi disembunyikan; kategori baru mengisinya dengan id kategori. Tidak perlu migrasi, backup HP ↔ laptop tetap cocok, HP dan laptop tidak harus diperbarui bersamaan.
- **Paritas Android ↔ desktop (30/11/2026):** mulai sekarang setiap perubahan di satu platform otomatis dikerjakan juga di platform lain dalam pekerjaan yang sama, lalu APK dan zip desktop dikirim di chat. Tampilan menyesuaikan pola HP/laptop; fungsi dan aturan sama.
- **Integrasi HP ↔ laptop (30/11/2026, dibahas, belum diputuskan):** pilihan yang dibahas: tetap manual lewat `.gabak`, sinkron Wi-Fi lokal, folder bersama, atau server kantor. OneDrive hanya disarankan sebagai **jalur pemindah file backup `.gabak`**, bukan tempat database aktif.
- **Aset: kotak centang & foto (04/12/2026, permintaan pengguna; build-65 / desktop-32):** kotak centang di setiap aset + kotak **Pilih semua** (kosong / sebagian / semua). Android: baris "Pilih semua (N)" di atas daftar (ikon Pilih semua di bilah atas dihapus), memilih semua aset yang cocok dengan pencarian & filter; aset yang tidak lagi cocok dilepas dari pilihan saat filter berubah; tekan lama tetap bisa dipakai. Desktop: kolom kotak centang di kiri tabel, kotak Pilih semua di pojok kiri atas (mengikuti hasil cari per kolom); klik/Ctrl/Shift tetap bisa dipakai. Foto di detail aset bisa diketuk/diklik → layar penuh dengan **zoom** (cubit / gulir / ketuk dua kali, tombol − + Pas layar di desktop) dan tombol **Unduh**; nama file = **kode aset** (mis. `2026-001.jpg`, karakter terlarang diganti "-"; `util/FileNames.assetPhoto` = `core/photos.download_name`). Android menyimpan lewat jendela Simpan (bisa pilih Download/Drive); desktop menyarankan folder Downloads. Tidak ada perubahan skema database.
- **Layar masuk lebih sederhana (18/12/2026, permintaan pengguna; build-67 / desktop-35):** gaya "dua panel ringkas" dipilih lewat pertanyaan pilihan. Desktop: panel biru kiri hanya logo, "Aset GA", subjudul "Sistem Manajemen Aset & Inventaris" (daftar fitur dihapus); panel kanan isian tanpa kartu; ikon mata di isian kata sandi; jendela sempit (< 900 px) menyembunyikan panel biru dan menampilkan logo kecil. Android: panel biru ringkas di atas (logo, nama, subjudul) dengan sudut bawah membulat, judul "Masuk ke Aset GA"; layar kunci memakai panel yang sama. Petunjuk "Lupa kata sandi" dihapus dari login (pengguna hanya memilih mempertahankan subjudul). **Hak cipta "© <tahun berjalan> Susanto"** di layar login, buat Admin pertama, dan kunci (`util/Copyright.kt` = `core/about.py`).
- **Hak akses per modul (18/12/2026, permintaan pengguna; build-73 / desktop-37+):** lihat bagian 2. Keputusan lewat pertanyaan pilihan: peran = templat; modul sesuai menu; pemetaan aksi khusus usulan Claude; **tanpa** konfirmasi kata sandi saat mengubah hak akses. **Skema database naik ke 14** (kolom `users.permissions`, NULL = templat; migrasi `MIGRATION_13_14` Android = `core/db.py MIGRATIONS` desktop). Database laptop lama dan backup versi 13 dimutakhirkan otomatis; backup versi 14 tidak bisa dibuka aplikasi versi lama → **HP dan laptop harus diperbarui bersamaan**.
- **Layar masuk revisi (18/12/2026, permintaan pengguna; build-69 / desktop-36):** desktop panel kiri 60% / isian 40%; panel kiri berlatar **ilustrasi garis aset & inventaris** (rak kardus, monitor, laptop, kursi, papan cek, label QR + pola ikon samar, digambar QPainter di `_paint_illustration`); hak cipta di **pojok kiri bawah** panel biru, 11pt (jendela sempit: kiri bawah panel isian). Android: ikon aset & inventaris samar di panel biru; hak cipta rata kiri, `bodyMedium`.

## 6. Belum dikerjakan / rencana
1. **Build rilis**: buat keystore rilis, isi secret GitHub (`ASETGA_KEYSTORE_BASE64`, `ASETGA_KEYSTORE_PASSWORD`, `ASETGA_KEY_ALIAS`, `ASETGA_KEY_PASSWORD`), uji APK rilis, pindahkan data, uninstall APK debug. Distribusi internal (MDM kantor atau APK manual, repo private).
2. **Sinkronisasi server / versi web** (opsi: Supabase + web React/Next.js, atau server kantor). Perlu keputusan IT: lokasi data (cloud atau server kantor) dan metode login (akun terpisah atau SSO).
3. Opsional: enkripsi database lokal, kelengkapan ikut dicek saat opname, hasil opname memperbarui kondisi aset, laporan opname PDF/berita acara.
4. Perbedaan Android ↔ desktop sudah ditutup (bagian 9); perubahan berikutnya langsung dikerjakan di kedua platform.
5. Opsional: scan lewat webcam di desktop, sertifikat code signing agar tidak diblokir SmartScreen.

## 7. Cara kerja pengembangan
- Pengembangan dilakukan di Claude Code (sesi cloud) dengan repo di atas. Build lokal Android tidak tersedia; GitHub Actions menjalankan test dan build pada setiap push ke `main`, lalu menerbitkan Release `build-N`.
- Setiap perubahan skema database disertai migrasi yang aman dijalankan ulang dan test migrasi.

## 8. Aplikasi desktop Windows (folder `desktop/`)
- Python 3.12 + PySide6, dibungkus PyInstaller menjadi folder portable (`AsetGA.exe`); data di folder `data` di samping exe. Belum bertanda tangan → SmartScreen/Smart App Control bisa memblokir (cara mengatasi: Unblock zip sebelum ekstrak, More info → Run anyway). Simpan di folder di luar OneDrive (mis. `C:\AsetGA`).
- **Update tanpa backup ulang:** tutup aplikasi, ekstrak zip versi baru ke tempat yang sama dan pilih Replace; folder `data` tidak ada di zip sehingga tidak tertimpa.
- Database **identik dengan Room Android** (dibuat dari skema JSON hasil build Android, dilampirkan di Release `build-N`). Format backup, hash kata sandi, dan template Excel sama → backup HP bisa di-restore di laptop dan sebaliknya. Uji `DesktopCompatTest` di CI Android memastikan Room bisa membuka backup buatan desktop.
- Bila skema Room berubah, desktop harus ikut diperbarui (CI Android memberi peringatan). Database laptop atau backup dengan versi skema lebih lama dimutakhirkan otomatis (`core/db.py MIGRATIONS`); versi lebih baru ditolak dengan pesan yang jelas.
- **Tahap 1 (desktop-1):** login & peran, kunci otomatis 5 menit, aset, master data, import/export Excel, backup/restore, pengguna, audit log.
- **Tahap 2 (desktop-2):** mutasi & servis, menu Servis, menu Stok, label QR 50 × 20 mm (PDF/PNG/cetak), menu Scan (scanner USB/ketik), export servis & stok.
- **Tampilan baru (desktop-8):** tema modern lembut terang/gelap (`ui/theme.py`, `ui/icons.py`), chip status, toast.
- **Pembaruan 28/11 (desktop-13):** `ui/dashboard_page.py` + `core/dashboard.py` (grafik digambar sendiri di `ui/charts.py`), `ui/data_table.py`, `AssetDetailPage`, `ui/backup_page.py`.
- **Pembaruan 30/11 (desktop-14 s.d. 23):** `ui/data_table.py` berisi `DataTable`, `Table` (tabel umum, API lama tetap), `TablePanel` (kartu tabel seragam + bilah pilihan), `ColumnPopover` (panel Kolom), `paint_empty` (tampilan kosong), `sort_key` (urut tanggal/Rupiah). `widgets.GridForm` (form per bagian). Login dua panel di `ui/auth.py`. Animasi dimatikan lewat `ASETGA_NO_ANIM=1` (dipakai test & tangkapan layar).
- Menu desktop: Dashboard, Aset, Scan, Stok, Servis, Stock opname, Asuransi, Master data, Backup & restore, Pengguna (menu tampil sesuai centang Lihat), Audit log, Akun & pengaturan.
- **Pembaruan 30/11 (desktop-24 s.d. 28):** `core/settings.py`, `core/insurance.py` + `ui/insurance_page.py`, `core/opname.py` + `ui/opname_page.py` (aturan & file Excel sama dengan Android).
- **Pembaruan 04/12 (desktop-32):** `DataTable.enable_checkboxes()` (kolom kotak centang lewat header vertikal + kotak pojok "Pilih semua"; dipakai tabel Aset), `ui/photo_viewer.py` (`PhotoViewerDialog`, `download_photo`), `core/photos.download_name`.
- **Pembaruan 18/12 (desktop-34/35):** `ui/auth.py` dua panel ringkas (`_brand_panel`, `_Split` dengan `compact_logo`, `_centered` + label `copyright`), `_password()` dengan aksi ikon mata (`show_action`), ikon `mata`/`mata_tutup`, `core/about.py`.
- **Pembaruan 18/12 (desktop-37+):** `core/permissions.py` (Module, Access, Permissions, toggle/toggle_module/toggle_access), `Session.require(Module, Access)` / `can()`, `User.permissions` & `role_label`, `ui/users_page.py` `PermissionGrid`, `core/db.py` `MIGRATIONS` + `upgrade_schema` (juga dipakai restore backup lama).
- CI: `.github/workflows/desktop.yml` (runner Windows): test inti + uji asap UI (galat pytest muncul sebagai anotasi publik di check-run), tangkapan layar semua halaman dengan data contoh (`tampilan-N.zip` di Release, berisi `GALAT.txt` bila gagal), build exe, uji jalan exe, Release `desktop-N`. Perubahan yang hanya di `desktop/` tidak membangun ulang APK.

## 9. Perbedaan Android vs desktop (per 30/11/2026, setelah penyamaan)
Daftar ini dikurangi setiap kali perbedaan ditutup.

**Sudah disamakan 30/11/2026:** urutan template import (Android = desktop); Pengaturan nama perusahaan & residu default di desktop (menu Akun & pengaturan); Asuransi di desktop (menu Asuransi, tab Asuransi di detail aset, panel Polis segera berakhir); Stock opname di desktop (menu Stock opname); dashboard Android dengan filter lokasi & divisi + Akumulasi penyusutan.

**Sengaja berbeda (disetujui pengguna 30/11/2026):**
- Pengingat notifikasi & hapus seluruh data: hanya di Android (dashboard desktop sudah menampilkan daftar yang perlu ditindaklanjuti).
- Export CSV: hanya Android (desktop .xlsx saja).
- Cari per kolom & atur kolom: hanya desktop (Android memakai filter).
- Dashboard desktop punya grafik tambahan (status, nilai buku per kategori, lokasi, divisi, tahun perolehan, umur aset).

**Khas platform:** kamera scan (HP) vs scanner USB (laptop); PIN/biometrik (HP) vs kunci otomatis 5 menit (laptop); menu samping ciut/lebar, layar penuh (laptop); layar masuk dua panel ringkas (laptop) vs panel biru ringkas di atas (HP); backup ke Google Drive lewat jendela simpan (HP); zoom foto dengan cubit/ketuk dua kali (HP) vs gulir mouse, klik dua kali, tombol − + Pas layar (laptop).

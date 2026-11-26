# Dokumentasi GUI Desktop, Threading, Integrasi & Case Explorer — Anggota 5

**Cakupan Fitur:** F07 (Case Explorer, Jejak Analisis, Ekspor) & Integrasi Antarmuka F01–F06  
**Berkas Terkait:** `main.py`, `src/main_window.py`, `src/workers.py`, `src/case_explorer.py`, `tests/test_gui.py`

---

## 1. Perancangan Antarmuka GUI Desktop (`src/main_window.py` & `main.py`)

Aplikasi desktop dibangun menggunakan **PySide6** (`QtWidgets`) dan dijalankan langsung melalui entry point `main.py` tanpa perlu menyunting source code maupun membuka Jupyter Notebook:

```bash
python main.py
```

Antarmuka dibagi menjadi:
1. **Top Bar Status & Aksi Cepat:** Menampilkan nama berkas XES aktif, jumlah case/event, indikator progres (`QProgressBar` indeterminate saat proses berjalan), status proses, serta tombol global `Buka File XES...`, `Jalankan Semua Analisis`, `Reset Hasil`, dan `About`.
2. **Sidebar Navigasi (7 Halaman):**
   - `1. Dataset & Status` (F01): Memilih file `.xes` lewat dialog, menampilkan status impor, jumlah case & event, validasi atribut wajib (`Case ID`, `concept:name`, `time:timestamp`), deteksi atribut opsional (`lifecycle:transition`, `org:resource`), pesan error jelas bila berkas rusak, serta jejak log aktivitas aplikasi.
   - `2. Overview Log` (F02): Menampilkan total case, total event, rentang waktu, rata-rata cycle time, kontrol satuan (`hari` / `jam`) dan ketelitian desimal (`1`, `2`, `4`, `6`), tabel frekuensi aktivitas, serta tabel daftar kasus & durasi yang dapat dicari dan dibuka langsung di Case Explorer.
   - `3. Exercise 11.7 (A–E)` (F03): Menampilkan ringkasan 5 sub-soal beserta pemisahan tegas antara filter *contains* (11.7 C & D, non-eksklusif) dan filter *endpoint* (11.7 E), tabel `per_case` yang dapat dicari, tombol `Jalankan / Re-run` & `Reset 11.7`, serta tombol `Buka Rincian Case`.
   - `4. Exercise 11.15 & 11.18` (F04 & F05): Menampilkan kartu metrik 11.15 & 11.18, penjelasan eksplisit aturan `lifecycle:transition == complete` dan penolakan resource kosong/None/NaN, tab daftar case dan tabel bukti event, tombol `Re-run` & `Reset`, serta tombol `Buka Rincian Case`.
   - `5. Exercise 11.22` (F06): Menampilkan jumlah case lolos, **denominator** (= total case unik non-kosong), persentase, total pasangan pembukti, daftar case, tabel pasangan `cancelled` → `accepted` (`pair_id` & `role`), serta tombol `Buka Timeline Case`.
   - `6. Case Explorer` (F07): Komponen khusus (`CaseExplorerWidget`) untuk menelusuri case dan bukti event.
   - `7. Ekspor CSV` (F07): Memilih folder tujuan ekspor, melihat pratinjau `bpic17_summary.csv`, dan memanggil `export_results()` untuk menghasilkan `bpic17_summary.csv` serta `bpic17_case_evidence.csv`.
3. **Dialog `About`:** Menampilkan versi Python, PM4Py, pandas, PySide6, dan sistem operasi agar hasil eksperimen dapat direproduksi.

---

## 2. Background Threading (`src/workers.py`)

Agar antarmuka tidak membeku (*freeze*) saat membaca dataset BPIC17 (~31.509 case / ~1,2 juta event) atau saat mengekspor CSV, seluruh operasi berat dijalankan pada `QThread` terpisah:

- **`LoadXesWorker`**: Menjalankan `load_xes()` (PM4Py) dilanjutkan `generate_overview()` dan penyusunan tabel durasi per case (`build_overview_case_rows()`) di background thread.
- **`AnalysisWorker`**: Menjalankan modul analisis (`run_all_117`, `run_all_115_118`, `analyze_1122`) sesuai scope (`"all"`, `"11.7"`, `"11.15_11.18"`, atau `"11.22"`).
- **`ExportWorker`**: Menjalankan `export_results()` ke berkas CSV di thread terpisah.

Setiap worker memancarkan sinyal `status_changed(str)`, `succeeded(object)`, dan `failed(str)` sehingga GUI selalu menampilkan progres dan menangani error secara aman tanpa crash.

---

## 3. Prinsip Integrasi Modul (Tanpa Duplikasi Logika)

File GUI tidak menulis ulang logika process mining maupun pembacaan XES. Seluruh perhitungan dipanggil langsung dari modul backend Anggota 1–4:
- Anggota 1: `src.data_loader.load_xes`, `src.data_loader.get_trace_case_id`, `src.overview.generate_overview`, `src.overview.get_case_trace`, `src.overview.calculate_case_duration`, `src.overview.get_event_timestamp`, `src.overview.format_timestamp`
- Anggota 2: `src.analysis_117.run_all_117`
- Anggota 3: `src.analysis_115_118.run_all_115_118`
- Anggota 4: `src.analysis_1122.analyze_1122`, `src.exporter.export_results`, `src.exporter.build_summary_rows`

Saat pengguna memuat berkas XES baru, method `_clear_all_state_for_new_file()` secara otomatis membersihkan seluruh hasil analisis lama dan mengosongkan tampilan sebelum worker memuat berkas baru. Tombol **Reset Hasil** maupun reset per kelompok latihan membersihkan hasil analisis tanpa membongkar dataset aktif sehingga pengguna dapat melakukan *re-run* langsung.

---

## 4. Case Explorer (`src/case_explorer.py`)

`CaseExplorerWidget` menyediakan:
- Dropdown **Sumber Analisis** (`Semua Case (Overview)`, `11.7A`–`11.7E`, `11.15`, `11.18`, `11.22`) beserta ringkasan aturan (`rule_description`) dan denominator aktif.
- Kotak pencarian **Case ID** secara real-time.
- Tabel rincian trace dengan kolom: `No.`, `Bukti`, `Timestamp`, `Aktivitas (concept:name)`, `Lifecycle`, `Resource`, dan `Keterangan Bukti`.
- Penandaan visual (latar kuning lembut + label `BUKTI`) pada event yang menjadi bukti analisis, termasuk tag `BUKTI #pair_id (cancelled/accepted)` untuk Exercise 11.22 dan checkbox **"Hanya tampilkan event bukti"**.
- Keselarasan urutan event: untuk `11.7*`, `11.15`, dan `11.18` menggunakan *stable sort* `(time:timestamp, indeks asli)` sehingga posisi 1-based cocok tepat dengan `event_index` pada `evidence`; untuk `11.22` dan `Overview` mempertahankan urutan trace asli XES.

---

## 5. Petunjuk Instalasi & Menjalankan Aplikasi (Untuk Anggota Lain / Komputer Baru)

Berikut langkah lengkap bagi anggota tim lain setelah PR Anggota 5 di-merge ke `main`:

### A. Tarik Kode Terbaru & Siapkan Environment

**1. Update branch `main` lokal** (atau `git clone <URL_REPO>` jika belum pernah clone):
```bash
git checkout main
git pull origin main
```

**2. Buat & aktifkan virtual environment, lalu install dependensi:**

- **Windows (PowerShell):**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  ```
- **macOS / Linux:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  ```

*(Catatan: Sesuai `README.md`, pastikan versi Python mendukung wheel `cvxopt` siap pakai, misalnya Python 3.12 atau 3.14.)*

### B. Siapkan Dataset BPIC17 (Lokal Saja)
1. Unduh `BPI Challenge 2017.xes` dari 4TU.ResearchData (tautan ada di `README.md`).
2. Letakkan di folder `data/BPI Challenge 2017.xes` (folder `data/*.xes` diabaikan oleh `.gitignore`).

### C. Jalankan Aplikasi Desktop & Pengujian
- **Menjalankan aplikasi GUI:**
  ```bash
  python main.py
  ```
- **Menjalankan seluruh unit & integration test (63 test):**
  ```bash
  pytest -v
  ```

### D. Alur Penggunaan di Dalam Aplikasi
1. Pada halaman **1. Dataset & Status**, klik **Pilih & Muat File XES...** dan pilih file `.xes` (misalnya `data/BPI Challenge 2017.xes`).
2. Tunggu proses impor & overview selesai (indikator progres akan berhenti dan status menjadi `Siap`).
3. Buka halaman **2. Overview Log** untuk melihat statistik dasar, frekuensi aktivitas, dan daftar durasi per case (dapat mengatur satuan hari/jam dan ketelitian desimal).
4. Klik **Jalankan Semua Analisis** di bilah atas (atau jalankan per halaman di halaman 3, 4, atau 5).
5. Pada halaman **3–5**, pilih baris Case ID lalu klik **Buka Rincian Case** (atau klik ganda baris tersebut) untuk melompat ke **6. Case Explorer** dengan event bukti langsung tersorot.
6. Buka **7. Ekspor CSV**, pilih folder tujuan, lalu klik **Ekspor CSV (Ringkasan & Case Evidence)** untuk menyimpan `bpic17_summary.csv` dan `bpic17_case_evidence.csv`.

---

## 6. Rekap Kontribusi Anggota

| Anggota | Tanggung Jawab Utama | Modul / Luaran |
| :--- | :--- | :--- |
| **Anggota 1** | Admin GitHub, Kontrak Data, Import XES & Overview (F01–F02) | `.gitignore`, `requirements.txt`, `src/contracts.py`, `src/data_loader.py`, `src/overview.py`, `tests/test_loader.py` |
| **Anggota 2** | Exercise 11.7 A–E & Cycle Time (F03) | `src/analysis_117.py`, `tests/test_117.py`, `docs/aturan_117.md` |
| **Anggota 3** | Exercise 11.15 & 11.18 (F04–F05) | `src/analysis_115_118.py`, `tests/test_115_118.py`, `docs/aturan_115_118.md` |
| **Anggota 4** | Exercise 11.22 (F06), Ekspor CSV, QA & Dokumentasi | `src/analysis_1122.py`, `src/exporter.py`, `tests/test_1122.py`, `tests/test_exporter.py`, `tests/test_integration.py`, `README.md`, `docs/aturan_1122.md`, `docs/csv_export.md`, `docs/pengujian.md` |
| **Anggota 5** | GUI Desktop, Threading, Integrasi & Case Explorer (F07) | `main.py`, `src/main_window.py`, `src/workers.py`, `src/case_explorer.py`, `tests/test_gui.py`, `docs/gui.md` |

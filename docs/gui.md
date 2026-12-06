# Dokumentasi Arsitektur GUI Desktop, Threading, & Integrasi (Tahap 1 & Tahap 2)

**Berkas Terkait:** `main.py`, `src/main_window.py`, `src/workers.py`, `src/process_map.py`, `src/case_explorer.py`, `src/petri_net_visualizer.py`, `tests/test_gui.py`

---

## 1. Desain Ruang Kerja *General-Purpose* (8 Menu Sidebar)

Aplikasi desktop dibangun menggunakan **PySide6** (`QtWidgets`) dengan pola ruang kerja *process mining* **general-purpose** bergaya **Fluxicon Disco** (tanpa tab bernomor *Exercise*), dan dijalankan langsung dari root repositori:

```powershell
python main.py
```

### Struktur Antarmuka Utama
1. **Top Bar Global:** Menampilkan nama dataset aktif, rasio *case* aktif terhadap total *case*, jumlah *event* dan aktivitas, badge status mode (`FULL LOG`, `SUBSET`, atau `FILTER AKTIF`), *progress bar* saat proses latar belakang berjalan, serta tombol cepat **`Buka File XES...`**, **`Reset Filter`**, dan **`About`** (menampilkan versi Python, PM4Py, pandas, PySide6, OS, dan status executable Graphviz `dot`).
2. **Sidebar Navigasi Kiri (8 Menu Terintegrasi F01–F12):**
   - **`1. Dataset & Konfigurasi` (F08):** Memilih berkas `.xes` maupun `.xes.gz` (dekompresi GZIP otomatis), memvalidasi atribut wajib (`Case ID`, `concept:name`, `time:timestamp`), mendeteksi atribut pelaksana (`org:resource` atau `org:group` seperti pada Sepsis Log) dan `lifecycle:transition`, menampilkan jumlah *case*, *event*, dan **aktivitas unik**, mengatur mode **Full Log vs Subset deterministik berbasis case** beserta label eksplisitnya, serta menampilkan jejak log proses aplikasi.
   - **`2. Process Map`:** Visualisasi *Directly-Follows Graph* (DFG) interaktif dengan mode **Frequency** dan **Performance (Durasi)**, slider abstraksi **Activities (%)** & **Paths (%)**, *zoom/pan*, tabel transisi pendamping, dan ekspor PNG/SVG.
   - **`3. Statistics`:** Ringkasan KPI (*Active Cases / Denominator*, *Total Events*, *Variants*, *Mean & Median Case Duration* dalam satuan hari/jam dengan presisi desimal yang dapat diatur), serta tab distribusi **Activities**, **Resources / Groups**, **Lifecycle**, dan **Case Durations**.
   - **`4. Cases & Variants`:** Panel daftar *Variants* dan `CaseExplorerWidget` untuk menelusuri urutan *event* per *case*, pencarian *Case ID* *real-time*, serta penandaan sorotan kuning (`BUKTI`) untuk *event* yang memenuhi aturan filter aktif.
   - **`5. Filter Log`:** Enam mode filter *case-level* umum (*Attribute*, *Endpoints*, *Follower / Rework & Same Resource*, *Performance*, *Timeframe*, *Variation*) yang menjaga keutuhan *trace* (tidak memotong *event* tengah), mendukung rantai filter bertumpuk, dan penyimpanan *Snapshot* hasil analisis.
   - **`6. Ekspor Data`:** Pratinjau dan ekspor hasil analisis/snapshot ke berkas CSV UTF-8-SIG (`<prefix>_summary.csv` dan `<prefix>_case_evidence.csv`) dengan prefiks nama berkas otomatis mengikuti dataset aktif.
   - **`7. Process Discovery & Petri Net` (F09 & F10):** Menjalankan **Alpha Miner (default)** dan **Inductive Miner (`noise_threshold = 0.0`)** pada `event_log` aktif yang sama, menampilkan metadata eksperimen (algoritma, parameter, jumlah *case/event*, status *Full Log/Subset*, versi PM4Py, waktu *discovery* murni), berpindah antarmodel lewat dropdown tanpa *discovery* ulang, memeriksa rincian *Initial & Final Marking* (`[start:1]`, `[source:1]`, dst.), *zoom*, *fit-to-view*, *drag/pan* mouse, serta ekspor diagram ke **PNG** atau **SVG**.
   - **`8. Soundness & Kualitas Model` (F11 & F12):** Mengevaluasi satu atau semua model Petri net hasil *discovery* pada `event_log` yang sama (`Soundness`, `Fitness`, `Precision`, `Generalization`, `Simplicity`), menampilkan 5 kartu KPI, tabel perbandingan model, panel diagnostik *soundness* & alasan `N/A` (tanpa pernah mengganti kegagalan menjadi `0`), serta tombol **`Ekspor Evaluasi (CSV)`**.

---

## 2. Background Threading (`QThread`)

Seluruh operasi pemrosesan data dan PM4Py dijalankan di *background thread* agar antarmuka desktop tetap responsif:

| Kelas Worker | Lokasi | Tugas |
| :--- | :--- | :--- |
| `LoadXesWorker` | `src/workers.py` | Membaca berkas `.xes`/`.xes.gz`, menjalankan `prepare_event_log()`, statistik overview, variants, dan statistik DFG. |
| `PrepareLogWorker` | `src/workers.py` | Menerapkan ulang konfigurasi Full Log / Subset deterministik tanpa mengimpor ulang berkas XES dari disk. |
| `DiscoFilterWorker` | `src/workers.py` | Mengeksekusi rantai `FilterRule` *case-level* dan menyegarkan seluruh statistik pada log tersaring. |
| `ExportWorker` | `src/workers.py` | Menulis berkas CSV ringkasan dan *case evidence* di latar belakang. |
| `AlphaMinerWorker` | `src/workers.py` | Menjalankan `run_alpha_miner()` dan mengirimkan kontrak `DiscoveryResult`. |
| `InductiveMinerWorker` | `src/inductive_miner.py` | Menjalankan `run_inductive_miner(noise_threshold=0.0)` dan mengirimkan kontrak `DiscoveryResult`. |
| `ModelEvaluationWorker` | `src/workers.py` | Menjalankan `evaluate_discovery_result()` / `evaluate_all_models()` untuk F11 & F12 di latar belakang. |

Setiap worker menggunakan pola sinyal seragam (`status_changed`, `succeeded`, `failed`) dan terhubung ke pengaman state di `MainWindow`: apabila pengguna mengganti berkas XES, mengubah pengaturan subset, menerapkan filter, atau terjadi kegagalan proses, hasil lama otomatis dibersihkan sehingga **tidak pernah ditampilkan seolah-olah hasil baru**.

# Process Mining Desktop Workbench (`bpic17-desktop`)

Aplikasi desktop **Process Mining *General-Purpose*** berbasis **Python**, **PM4Py**, dan **PySide6** bergaya ruang kerja **Fluxicon Disco**.

Proyek ini mencakup dua tahap pengembangan terintegrasi dalam satu aplikasi desktop:
- **Tahap 1 & Revisi *General-Purpose*:** Impor berkas `.xes` / `.xes.gz` secara umum, *Process Map* (DFG), statistik durasi & distribusi atribut, *Cases & Variants Explorer*, serta 6 mode *Case-Level Filter* fleksibel tanpa tab bernomor soal buku—tetap mampu menjawab seluruh latihan Bab 11 *Fundamentals of Business Process Management* (FBPM: Exercise **11.7 A–E**, **11.15**, **11.18**, dan **11.22**) pada dataset **BPI Challenge 2017**.
- **Tahap 2 — Process Discovery & Evaluasi Kualitas Model (F08–F12):** Studi kasus **Exercise 11.10 FBPM (*Sepsis Cases — Event Log*)** menggunakan **Alpha Miner (default)** dan **Inductive Miner (`noise_threshold = 0.0`)**, visualisasi diagram Petri net interaktif (*zoom*, *fit-to-view*, *drag/pan*, inspeksi *initial/final marking*, ekspor PNG/SVG), serta evaluasi **Soundness** dan empat dimensi kualitas model (**Fitness**, **Precision**, **Generalization**, **Simplicity**).

---

## Daftar Isi

1. [Daftar Dependency & Kebutuhan Sistem](#1-daftar-dependency--kebutuhan-sistem)
2. [Instalasi & Penyiapan Dataset](#2-instalasi--penyiapan-dataset)
3. [Petunjuk Menjalankan Aplikasi (GUI & CLI)](#3-petunjuk-menjalankan-aplikasi-gui--cli)
4. [Konfigurasi Eksperimen & Hasil Metrik per Model (Sepsis Log)](#4-konfigurasi-eksperimen--hasil-metrik-per-model-sepsis-log)
5. [Ringkasan Revisi Tahap 1 & Pemetaan Soal BPIC17](#5-ringkasan-revisi-tahap-1--pemetaan-soal-bpic17)
6. [Struktur Proyek & Indeks Dokumentasi Teknis](#6-struktur-proyek--indeks-dokumentasi-teknis)
7. [Pengujian Otomatis (`pytest`)](#7-pengujian-otomatis-pytest)

---

## 1. Daftar Dependency & Kebutuhan Sistem

Seluruh dependensi paket Python tercantum lengkap pada [`requirements.txt`](requirements.txt):

| Komponen | Versi Teruji | Peran dalam Aplikasi |
| :--- | :--- | :--- |
| **Python** | `3.12+` (diuji pada `3.13.6` & `3.14.8`) | Bahasa pemrograman utama |
| **PM4Py** | `2.7.23.15` | Impor XES, *Process Discovery* (Alpha & Inductive Miner), *Soundness*, & evaluasi TBR |
| **PySide6** | `6.12.0` | Antarmuka grafis desktop (*QtWidgets*, *QtSvgWidgets*, `QThread`) |
| **pandas** | `3.1.1` | Pengolahan tabel ringkasan dan penulisan ekspor CSV (`UTF-8-SIG`) |
| **graphviz** *(Python)* | `0.21` | Antarmuka pembangkitan graf DFG & Petri Net |
| **cvxopt** / **scipy** | `1.3.3` / `1.18.1` | Solver matematis internal yang dibutuhkan PM4Py |
| **pytest** | `9.2.0` | Pengujian unit dan integrasi otomatis (102 kasus uji) |

### Kebutuhan Sistem Tambahan: Executable Graphviz (`dot`)
Untuk merender diagram *Process Map* (DFG) dan **Petri Net** ke format SVG/PNG, pastikan program sistem **Graphviz (`dot`)** telah terpasang:
- **Windows (PowerShell):**
  ```powershell
  winget install --id Graphviz.Graphviz -e
  ```
  *(Aplikasi sudah dilengkapi fitur auto-detect otomatis untuk lokasi instalasi standar `C:\Program Files\Graphviz\bin\dot.exe` meskipun belum masuk ke `PATH` sistem).*
- **macOS:** `brew install graphviz`
- **Ubuntu / Debian:** `sudo apt-get install graphviz`

---

## 2. Instalasi & Penyiapan Dataset

### A. Instalasi Lingkungan Virtual
```powershell
# 1. Clone repositori
git clone https://github.com/saskiaparamitha/bpic17-desktop.git
cd bpic17-desktop

# 2. Buat virtual environment
python -m venv .venv

# 3a. Aktifkan di Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# 3b. Aktifkan di macOS / Linux
source .venv/bin/activate

# 4. Pasang seluruh dependency Python
pip install -r requirements.txt
```

### B. Penyiapan Berkas Dataset (`data/`)
Berkas `.xes` berukuran besar diabaikan oleh `.gitignore` (`data/*.xes`) sehingga perlu diunduh ke folder `data/` lokal (atau dipilih dari folder mana saja melalui dialog *file picker* di GUI). Aplikasi mendukung berkas **`.xes` biasa** maupun **`.xes.gz` terkompresi GZIP** secara otomatis:

1. **Dataset Wajib Tahap 2 — *Sepsis Cases — Event Log* (Exercise 11.10 FBPM):**
   - Sumber resmi 4TU.ResearchData: <https://data.4tu.nl/articles/dataset/Sepsis_Cases_-_Event_Log/12707639> (tautan buku: <http://tinyurl.com/SepsisLog>)
   - Simpan sebagai `data/Sepsis Cases - Event Log.xes` (atau `.xes.gz`).
2. **Dataset Tahap 1 — *BPI Challenge 2017* (Exercise 11.7, 11.15, 11.18, 11.22 FBPM):**
   - Sumber resmi 4TU.ResearchData: <https://doi.org/10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b>
   - Simpan sebagai `data/BPI Challenge 2017.xes`.

---

## 3. Petunjuk Menjalankan Aplikasi (GUI & CLI)

### A. Menjalankan Aplikasi Desktop Terintegrasi (Utama)
Dari folder root repositori, jalankan:

```powershell
# Jika virtual environment sudah aktif:
python main.py

# Atau panggil langsung interpreter .venv di Windows:
.\.venv\Scripts\python.exe main.py
```

### B. Panduan Alur Penggunaan 8 Menu di GUI Desktop
1. **`1. Dataset & Konfigurasi` (F08):**
   - Klik **`Pilih & Muat File XES...`** (atau **`Buka File XES...`** di bilah atas) lalu pilih berkas `.xes` / `.xes.gz` (mis. `Sepsis Cases - Event Log.xes`).
   - Periksa ringkasan jumlah **Cases** (`1.050`), **Events** (`15.214`), **Aktivitas Unik** (`16`), serta pemetaan atribut inti (`Case ID`, `Activity`, `Timestamp`, `Lifecycle`, dan `org:group` / `org:resource`).
   - Tersedia pula opsi **Subset deterministik berbasis case** (dengan label eksplisit) bila diperlukan eksperimen pengganti, serta tombol **`About`** di kanan atas untuk memeriksa versi Python, PM4Py, dan Graphviz.
2. **`2. Process Map`:**
   - Melihat peta proses *Directly-Follows Graph* pada mode *Frequency* atau *Performance*, mengatur persentase *Activities* & *Paths*, *zoom/pan*, dan ekspor peta ke PNG/SVG.
3. **`3. Statistics`:**
   - Memeriksa kartu KPI (*Cases*, *Events*, *Variants*, *Mean & Median Cycle Time* dalam hari/jam) serta tabel distribusi aktivitas, *resource/group*, *lifecycle*, dan durasi per *case*.
4. **`4. Cases & Variants`:**
   - Menelusuri daftar *variant* proses, mencari *Case ID*, dan memeriksa rincian urutan *event* beserta sorotan kuning (`BUKTI`) saat filter aktif.
5. **`5. Filter Log`:**
   - Menyaring log secara *case-level* (menjaga *trace* tetap utuh) menggunakan 6 mode filter umum (*Attribute/Contains*, *Endpoints*, *Follower & Rework / Same Resource*, *Performance*, *Timeframe*, *Variation*) serta menyimpan *Snapshot* hasil analisis.
6. **`6. Ekspor Data`:**
   - Mengekspor ringkasan dan *case evidence* ke berkas CSV UTF-8-SIG (`<nama_dataset>_summary.csv` & `<nama_dataset>_case_evidence.csv`).
7. **`7. Process Discovery & Petri Net` (F09 & F10):**
   - Klik **`Jalankan Alpha Miner (Default)`** dan **`Jalankan Inductive Miner (noise=0.0)`** untuk menemukan model Petri net dari `event_log` aktif yang sama.
   - Gunakan dropdown **`Model Ditampilkan:`** untuk berpindah tampilan antara model Alpha Miner dan Inductive Miner tanpa *discovery* ulang.
   - Periksa metadata eksperimen (parameter, jumlah *case/event*, versi PM4Py, waktu *discovery* murni), rincian **Initial & Final Marking** (`[start:1]`/`[end:1]` atau `[source:1]`/`[sink:1]`), kontrol **`Zoom +`**, **`Zoom −`**, **`Fit to view`**, geser diagram dengan mouse (*drag/pan*), serta tombol **`Ekspor PNG`** dan **`Ekspor SVG`**.
8. **`8. Soundness & Kualitas Model` (F11 & F12):**
   - Pilih model hasil *discovery* lalu klik **`Evaluasi Model Dipilih`** atau klik **`Evaluasi Semua Model`**.
   - Periksa 5 kartu KPI dan tabel perbandingan (**Soundness**, **Fitness**, **Precision**, **Generalization**, **Simplicity**), panel diagnostik *soundness* & alasan **`N/A`** (kegagalan metrik tidak pernah diganti nilai `0`), serta simpan laporan evaluasi menggunakan tombol **`Ekspor Evaluasi (CSV)`**.

### C. Mode Baris Perintah (CLI Opsional / Verifikasi Cepat)
```powershell
# Uji Process Discovery Inductive Miner (F09b)
.\.venv\Scripts\python.exe -m src.inductive_miner "data/Sepsis Cases - Event Log.xes"

# Uji Evaluasi Soundness & 4 Dimensi Kualitas untuk Alpha + Inductive Miner (F11 & F12)
.\.venv\Scripts\python.exe -m src.model_evaluation "data/Sepsis Cases - Event Log.xes"

# Modul analisis Tahap 1 pada BPIC17
.\.venv\Scripts\python.exe -m src.analysis_117 "data/BPI Challenge 2017.xes"
.\.venv\Scripts\python.exe -m src.analysis_115_118 "data/BPI Challenge 2017.xes"
.\.venv\Scripts\python.exe -m src.analysis_1122 "data/BPI Challenge 2017.xes"
```
*(Tambahkan argumen `--json` pada perintah di atas untuk keluaran berformat JSON).*

---

## 4. Konfigurasi Eksperimen & Hasil Metrik per Model (Sepsis Log)

### A. Konfigurasi Eksperimen
- **Dataset:** `Sepsis Cases - Event Log.xes` (**Full Log**: `1.050` cases, `15.214` events, `16` aktivitas unik, `846` variants)
- **Pemetaan Atribut:** Case ID = `concept:name` (trace) | Activity = `concept:name` | Timestamp = `time:timestamp` | Lifecycle = `lifecycle:transition` | Pelaksana = `org:group`
- **Preprocessing & Urutan Event:** *Stable sort* `(time:timestamp, indeks_asli_XES)` yang identik untuk kedua algoritma tanpa mutasi event
- **Parameter Baseline:** Alpha Miner `{"setting": "default"}` | Inductive Miner `{"noise_threshold": 0.0}`
- **Lingkungan Pengujian:** Python `3.13.6`, PM4Py `2.7.23.15`, pandas `3.1.1`, PySide6 `6.12.0`, Windows 11

### B. Tabel Rekap Hasil Discovery & Evaluasi Kualitas Model (F09–F12)

| Aspek / Metrik | Alpha Miner (`default`) | Inductive Miner (`noise_threshold = 0.0`) |
| :--- | :--- | :--- |
| **Jumlah Data Dievaluasi** | `1.050` cases / `15.214` events (Full Log) | `1.050` cases / `15.214` events (Full Log) |
| **Struktur Petri Net** | `6` places, `16` transitions (`16` visible, `0` silent $\tau$), `34` arcs | `39` places, `50` transitions (`16` visible, `34` silent $\tau$), `116` arcs |
| **Initial → Final Marking** | `[start:1]` → `[end:1]` | `[source:1]` → `[sink:1]` |
| **Waktu Discovery Murni** | `~0,013 – 0,021 detik` *(di luar impor & render)* | `~0,501 – 0,993 detik` *(di luar impor & render)* |
| **F11 · Soundness** | **`Not Sound`** | **Kendala komputasi Woflan pada Full Log** *(lihat catatan)* |
| **Diagnostik / Catatan Soundness** | `Petri Net is a not a worflow net.` | Pada lingkungan uji tanpa solver `pulp`, *state-space* Woflan pada 39 places & 34 silent transitions $\tau$ sangat berat *(secara konstruksi Process Tree Inductive Miner menjamin block-structured sound workflow net; pada log lebih kecil mengembalikan `Sound`, dan bila gagal ditampilkan sebagai `N/A` + alasan)* |
| **F12 · Fitness (`log_fitness`)** | **`0.2659`** *(0% trace fit utuh)* | **`1.0000`** *(100% trace fit utuh)* |
| **F12 · Precision (TBR)** | **`0.4426`** | **`0.2576`** |
| **F12 · Generalization (TBR)** | **`0.9132`** | **`0.9025`** |
| **F12 · Simplicity (Arc Degree)** | **`0.4783`** | **`0.6224`** |

### C. Ringkasan Interpretasi
- **Alpha Miner** sangat cepat menemukan graf langsung (`~0,02s`), tetapi sensitif terhadap *short-loops* pemeriksaan medis (`CRP`, `Leucocytes`) dan variasi jalur keluar pada Sepsis Log sehingga menghasilkan jaringan **`Not Sound`** (bukan *workflow net*) dengan *replay fitness* sangat rendah (**`0.2659`**).
- **Inductive Miner (`noise_threshold = 0.0`)** membangun struktur blok *Process Tree* menggunakan 34 transisi bisu ($\tau$) yang mengakomodasi seluruh percabangan, aktivitas opsional, dan pengulangan kasus pasien hingga mencapai **Fitness sempurna (`1.0000`)** serta *simplicity* derajat busur lebih baik (**`0.6224`**), namun dengan konsekuensi model menjadi sangat permisif sehingga nilai **Precision turun menjadi `0.2576`** (dibanding `0.4426` pada Alpha Miner). Pembahasan lengkap tersedia pada [`docs/evaluasi_model.md`](docs/evaluasi_model.md).

---

## 5. Ringkasan Revisi Tahap 1 & Pemetaan Soal BPIC17

Sesuai arahan diskusi kelas, aplikasi tidak lagi memisahkan tab per nomor soal buku. Seluruh pertanyaan Bab 11 FBPM pada `BPI Challenge 2017.xes` tetap dapat dijawab secara *general-purpose* melalui kombinasi menu **`3. Statistics`**, **`4. Cases & Variants`**, dan **`5. Filter Log`**:

| Soal FBPM | Pengaturan pada Menu *General-Purpose* | Hasil Terverifikasi BPIC17 |
| :--- | :--- | :--- |
| **11.7 A & B** | Tanpa filter (*Full Log*) → menu `3. Statistics` | `31.509` cases, *mean* `21,90` hari |
| **11.7 C** | `5. Filter Log` → *Attribute Filter* (`Mandatory`), `concept:name = O_Accepted` | `17.228` cases, *mean* `18,13` hari |
| **11.7 D** | `5. Filter Log` → *Attribute Filter* (`Mandatory`), `concept:name = O_Refused` | `3.720` cases, *mean* `16,88` hari |
| **11.7 E** | `5. Filter Log` → *Endpoints Filter* (`Keep`), `End = O_Cancelled` | `4.436` cases, *mean* `23,51` hari |
| **11.15** | `5. Filter Log` → *Follower & Rework*, `A = B = W_Assess Potential Fraud`, `complete`, `Min = 2` | `13` cases |
| **11.18** | Sama seperti 11.15 + `Syarat Resource = Same Resource` | `3` cases |
| **11.22** | `5. Filter Log` → *Follower Filter*, `O_Cancelled` → `O_Accepted` (*Eventually follows*) | `902 / 31.509` cases (`2,86%`) |

Rincian lengkap catatan revisi Tahap 1 terdokumentasi pada [`docs/revisi_tahap1.md`](docs/revisi_tahap1.md).

---

## 6. Struktur Proyek & Indeks Dokumentasi Teknis

```text
bpic17-desktop/
├── main.py                         # Entry point aplikasi desktop PySide6
├── requirements.txt                # Daftar lengkap dependency Python
├── README.md                       # Panduan utama proyek, instalasi, & rekap eksperimen
├── docs/
│   ├── revisi_tahap1.md            # Catatan revisi Tahap 1, desain Disco, & bukti uji ulang
│   ├── inductive_miner.md          # Dokumentasi teknis F09b Inductive Miner & hasil Sepsis
│   ├── evaluasi_model.md           # Dokumentasi teknis F11–F12, konfigurasi, & metrik model
│   ├── gui.md                      # Dokumentasi arsitektur GUI 8 menu & QThread workers
│   ├── aturan_117.md               # Spesifikasi aturan analisis Exercise 11.7 A–E
│   ├── aturan_115_118.md           # Spesifikasi aturan analisis Exercise 11.15 & 11.18
│   ├── aturan_1122.md              # Spesifikasi aturan analisis Exercise 11.22
│   ├── csv_export.md               # Skema & API ekspor CSV (UTF-8-SIG)
│   └── pengujian.md                # Dokumentasi pengujian Tahap 1
├── src/
│   ├── contracts.py                # Kontrak tipe bersama (AnalysisResult, DiscoveryResult, ModelEvaluationResult)
│   ├── data_loader.py              # Pembacaan & validasi XES / XES.GZ (termasuk org:group)
│   ├── preprocessing.py            # Penyiapan event_log konsisten, subset case, & auto-detect Graphviz
│   ├── overview.py                 # Perhitungan durasi case, frekuensi aktivitas, & statistik dasar
│   ├── process_map.py              # Widget & kalkulasi Directly-Follows Map (Frequency & Performance)
│   ├── disco_filters.py            # Mesin 6 mode Case-Level Process Mining Filter
│   ├── case_explorer.py            # Widget Cases & Variants Explorer + highlight event bukti
│   ├── alpha_miner.py              # F09a: Process Discovery Alpha Miner (default)
│   ├── inductive_miner.py          # F09b: Process Discovery Inductive Miner (noise_threshold=0.0)
│   ├── petri_net_visualizer.py     # F10: Widget visualisasi Petri Net SVG, marking, zoom/pan, ekspor PNG/SVG
│   ├── model_evaluation.py         # F11–F12: Evaluasi Soundness & 4 metrik kualitas + penanganan N/A
│   ├── exporter.py                 # Ekspor ringkasan & case evidence ke CSV
│   ├── workers.py                  # Worker QThread latar belakang untuk seluruh operasi GUI
│   ├── main_window.py              # Jendela utama aplikasi terintegrasi (8 menu Sidebar)
│   ├── analysis_117.py             # Modul referensi Exercise 11.7 A–E
│   ├── analysis_115_118.py         # Modul referensi Exercise 11.15 & 11.18
│   └── analysis_1122.py            # Modul referensi Exercise 11.22
└── tests/                          # Suite pengujian otomatis pytest (102 unit & integration tests)
```

---

## 7. Pengujian Otomatis (`pytest`)

Seluruh modul pemuatan data, filter *general-purpose*, *discovery* Alpha & Inductive Miner, visualisasi Petri net, evaluasi *soundness* & metrik kualitas, ekspor CSV, serta alur GUI diuji otomatis menggunakan `pytest`:

```powershell
# Menjalankan seluruh rangkaian pengujian (Windows PowerShell)
.\.venv\Scripts\python.exe -m pytest -v -p no:faulthandler

# Menjalankan pengujian khusus fitur Tahap 2 (F08–F12 & GUI)
.\.venv\Scripts\python.exe -m pytest -v -p no:faulthandler tests/test_loader.py tests/test_disco_filters.py tests/test_alpha_miner.py tests/test_inductive_miner.py tests/test_petri_net_visualizer.py tests/test_model_evaluation.py tests/test_gui.py
```

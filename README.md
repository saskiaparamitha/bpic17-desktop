# bpic17-desktop

Aplikasi desktop untuk menganalisis event log **BPI Challenge 2017 (BPIC17)**
menggunakan Python dan PM4Py, sebagai jawaban Exercise 11.7, 11.15, 11.18, dan
11.22 dari Bab 11 buku *Fundamentals of Business Process Management* (FBPM).

---

## A. Project Overview

### Tujuan

Menyediakan alat analisis event log yang menghitung jawaban kuantitatif untuk
empat exercise process mining, lengkap dengan bukti (evidence) per case yang
dapat ditelusuri, serta ekspor hasil ke CSV.

### BPIC17

BPI Challenge 2017 adalah dataset event log publik dari proses pengajuan kredit
pinjaman konsumen (consumer credit loan application) sebuah lembaga keuangan
Belanda. Setiap case merepresentasikan satu pengajuan kredit (`Application_...`)
dan berisi event dari aktivitas seperti `A_Create Application`,
`W_Validate application`, `O_Accepted`, `O_Refused`, dan `O_Cancelled`.

### Process Mining

Process mining adalah disiplin yang menjembatani data mining dan analisis
proses bisnis. Analisis dilakukan dengan mengekstraksi pengetahuan dari event
log — kumpulan record yang mencatat *case*, *activity*, dan *timestamp* — untuk
menjawab pertanyaan seperti: berapa lama sebuah proses berjalan, aktivitas apa
yang muncul, dan pola urutan apa yang menandakan keberhasilan atau kegagalan.

### Exercise yang Dianalisis

| Kode | Pertanyaan | Jenis filter |
| :--- | :--- | :--- |
| **11.7 A** | Berapa jumlah seluruh case unik? | Tanpa filter |
| **11.7 B** | Berapa mean cycle time seluruh case (hari)? | Tanpa filter |
| **11.7 C** | Successful cases (contains `O_Accepted`) & mean cycle time | Contains |
| **11.7 D** | Unsuccessful cases (contains `O_Refused`) & mean cycle time | Contains |
| **11.7 E** | Canceled cases (event terakhir `O_Cancelled`) & mean cycle time | Endpoint |
| **11.15** | Case dengan `W_Assess potential fraud` complete minimal 2× | Complete occurrence |
| **11.18** | Case dengan 2× complete aktivitas yang sama oleh resource yang sama | Same resource |
| **11.22** | Case dengan `O_Cancelled` yang eventually diikuti `O_Accepted` | Eventually follows |

---

## B. Tech Stack

| Komponen | Versi | Penggunaan |
| :--- | :--- | :--- |
| Python | 3.10+ (diuji pada 3.14.8) | Bahasa utama |
| PM4Py | 2.7.23.15 | Membaca XES sebagai objek `EventLog` legacy |
| pandas | 3.1.1 | Menyusun dan menulis CSV |
| pytest | 9.2.0 | Unit & integration test |
| PySide6 | 6.12.0 | Framework GUI yang direncanakan |

> **Status GUI:** GUI PySide6 sudah tersedia dan mencakup halaman F10 Visualisasi
> Petri Net. Modul visualisasi menerima hasil discovery dari modul lain; ia tidak
> menjalankan Alpha Miner atau Inductive Miner sendiri.

---

## C. Project Structure

```
bpic17-desktop/
├── README.md
├── requirements.txt
├── docs/
│   ├── aturan_117.md          # Metode & aturan Exercise 11.7 A-E
│   ├── aturan_115_118.md      # Metode & aturan Exercise 11.15 & 11.18
│   ├── aturan_1122.md         # Metode & aturan Exercise 11.22
│   ├── csv_export.md          # Skema & API CSV exporter
│   ├── pengujian.md           # Skenario dan hasil pengujian
│   └── screenshots/           # Placeholder screenshot GUI (lihat README di dalam)
├── src/
│   ├── contracts.py           # Kontrak AnalysisResult bersama
│   ├── data_loader.py         # Pembacaan & validasi berkas XES
│   ├── overview.py            # Statistik dasar & utilitas timestamp/durasi
│   ├── analysis_117.py        # Exercise 11.7 A-E
│   ├── analysis_115_118.py    # Exercise 11.15 & 11.18
│   ├── analysis_1122.py       # Exercise 11.22
│   └── exporter.py            # Ekspor hasil ke CSV
└── tests/
    ├── conftest.py            # sys.path & fixture xes_writer
    ├── helpers.py             # Pembuat XES sintetis
    ├── test_loader.py         # Test data_loader
    ├── test_117.py            # Test Exercise 11.7
    ├── test_115_118.py        # Test Exercise 11.15 & 11.18
    ├── test_1122.py           # Test Exercise 11.22
    ├── test_exporter.py       # Test CSV exporter
    └── test_integration.py    # Test integrasi lintas modul
```

### Tanggung jawab modul

| Modul | Tanggung jawab |
| :--- | :--- |
| `src/contracts.py` | Mendefinisikan `AnalysisResult` dan factory `create_analysis_result` yang dipakai semua modul analisis. |
| `src/data_loader.py` | Membaca XES via PM4Py, memvalidasi ekstensi, atribut wajib, dan Case ID; mengembalikan metadata dataset. |
| `src/overview.py` | `generate_overview` (statistik dasar), `get_event_timestamp`, `calculate_case_duration`, `get_case_trace`, `format_timestamp`. |
| `src/analysis_117.py` | Analisis 11.7 A-E beserta perhitungan cycle time. |
| `src/analysis_115_118.py` | Analisis 11.15 dan 11.18 (complete occurrence, resource berulang). |
| `src/analysis_1122.py` | Analisis 11.22 (eventually follows). |
| `src/exporter.py` | Ekspor seluruh `AnalysisResult` ke dua berkas CSV. |
| `src/petri_net_visualizer.py` | Render PM4Py, marking, zoom, fit-to-view, dan ekspor PNG/SVG. |
| `src/main_window.py` | GUI PySide6 dan integrasi halaman F10. |

---

## D. Installation

```bash
# 1. Clone repository
git clone <URL_REPOSITORY>
cd bpic17-desktop

# 2. Buat virtual environment
python -m venv .venv

# 3a. Aktifkan (macOS / Linux)
source .venv/bin/activate

# 3b. Aktifkan (Windows PowerShell)
.venv\Scripts\Activate.ps1

# 4. Install dependency
pip install -r requirements.txt
```

Visualisasi PM4Py membutuhkan executable Graphviz `dot` selain package Python
`graphviz` yang tercantum di `requirements.txt`. Install sesuai OS, misalnya
`brew install graphviz` pada macOS atau `sudo apt install graphviz` pada Debian/Ubuntu.

Catatan: PM4Py bergantung pada `cvxopt`. Pada sebagian kombinasi Python/OS,
`cvxopt` perlu di-build dan membutuhkan GLPK. Jika muncul
`ImportError: cannot import name 'glpk' from 'cvxopt'`, gunakan versi Python
yang memiliki wheel `cvxopt` siap pakai untuk platform Anda (penulis menguji
pada Python 3.14).

---

## E. Dataset Setup

1. Unduh **BPI Challenge 2017** dari 4TU.ResearchData:
   <https://doi.org/10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b>
2. Ekstrak hingga memperoleh berkas berformat **XES**:
   `BPI Challenge 2017.xes`.
3. Letakkan di folder `data/` pada root repository:

   ```
   data/BPI Challenge 2017.xes
   ```

4. Berkas XES **tidak boleh di-commit** karena ukurannya besar. `.gitignore`
   sudah mengabaikan `data/*.xes`.

Dataset tidak disertakan di repository ini.

---

## F. Running Application

Jalankan GUI dengan:

```bash
python main.py
```

Halaman **8. Visualisasi Petri Net** menerima hasil discovery melalui:

```python
window.set_petri_net_result(
    {"net": net, "im": im, "fm": fm},
    algorithm="Alpha Miner",
)
```

Kontrak ini adalah titik integrasi F10 dengan Anggota 2/3. `net`, `im`, dan
`fm` harus merupakan objek PM4Py yang sudah dihasilkan oleh modul discovery.
Model kosong atau kegagalan Graphviz ditampilkan sebagai pesan pada GUI dan
tidak membuat aplikasi crash.

```bash
# Exercise 11.7 A-E
python -m src.analysis_117 "data/BPI Challenge 2017.xes"

# Exercise 11.15 & 11.18
python -m src.analysis_115_118 "data/BPI Challenge 2017.xes"

# Exercise 11.22
python -m src.analysis_1122 "data/BPI Challenge 2017.xes"
```

Setiap perintah menerima opsi `--json` untuk keluaran JSON lengkap.

### Menjalankan seluruh analisis + ekspor CSV

```python
from src.analysis_117 import run_all_117
from src.analysis_115_118 import run_all_115_118
from src.analysis_1122 import analyze_1122
from src.data_loader import load_xes
from src.exporter import export_results

loaded = load_xes("data/BPI Challenge 2017.xes")
event_log = loaded["event_log"]

combined = {
    **run_all_117(event_log),
    **run_all_115_118(event_log),
    "11.22": analyze_1122(event_log),
}

paths = export_results(combined, output_dir="exports")
print(paths["summary"], paths["case_evidence"])
```


---

## G. Analysis Methodology

Semua modul analisis mengembalikan `AnalysisResult` dari `src/contracts.py`:

```python
{
    "exercise_code": str,
    "rule_description": str,
    "summary": dict,
    "case_ids": list[str],
    "evidence": list[dict],
    "per_case": list[dict],
}
```

### Perbedaan konsep filter

| Konsep | Definisi formal | Dipakai oleh |
| :--- | :--- | :--- |
| **Contains** | `∃ i : activity[i] == X` | 11.7 C, 11.7 D, 11.15 |
| **Endpoint** | `activity[n-1] == X` (tidak boleh ada event setelahnya) | 11.7 E |
| **Complete occurrence** | Event dengan `activity == X` **dan** `lifecycle:transition == complete`, minimal N kali | 11.15 |
| **Same resource** | Dua event memenuhi kriteria dan memiliki `org:resource` identik | 11.18 |
| **Eventually follows** | `∃ i, j : i < j ∧ activity[i] == X ∧ activity[j] == Y` | 11.22 |

Perbedaan kritis:

- **Contains** hanya memeriksa keberadaan aktivitas, tidak peduli posisi.
- **Endpoint** mensyaratkan aktivitas berada di **ujung** trace. Jika
  `O_Cancelled` muncul di tengah lalu masih ada event lain, case **tidak**
  dihitung canceled.
- **Complete occurrence** menambahkan syarat lifecycle. Event `schedule`,
  `start`, atau `abort` tidak dihitung.
- **Same resource** menuntut aktivitas yang sama dikerjakan oleh resource yang
  sama; resource kosong/`None`/`NaN` tidak dianggap sama.
- **Eventually follows** memperbolehkan event penyela. Ini **bukan**
  *directly follows*, yang mensyaratkan kedua event bersebelahan
  (`j == i + 1`). Jika 11.22 diimplementasikan sebagai directly follows, case
  `O_Cancelled → W_Call after offers → O_Accepted` akan salah dinilai.

### Aturan 11.7 A-E

- **A**: seluruh case unik pada log.
- **B**: mean `(timestamp terakhir - timestamp pertama)` per trace, dalam hari.
- **C**: contains `O_Accepted`; mean cycle time dihitung dari trace utuh.
- **D**: contains `O_Refused`; tidak saling eksklusif dengan C.
- **E**: event terakhir trace adalah `O_Cancelled`.

Detail lengkap: `docs/aturan_117.md`.

### Aturan 11.15

Case memiliki minimal **2 event** `W_Assess Potential Fraud` dengan
`lifecycle:transition == complete`. Nama aktivitas dibandingkan tanpa membedakan
huruf besar/kecil. Case dihitung satu kali.

### Aturan 11.18

Pada kandidat 11.15, harus ada `org:resource` yang sama pada minimal 2 event
complete aktivitas tersebut. Resource kosong (`None`, `""`, `"nan"`, `"none"`,
`"null"`) diabaikan.

Detail lengkap: `docs/aturan_115_118.md`.

### Aturan 11.22

Case memiliki minimal satu `O_Cancelled` yang diikuti `O_Accepted` pada posisi
trace lebih akhir (`i < j`). Event penyela diperbolehkan. Setiap `O_Cancelled`
dipasangkan ke `O_Accepted` **pertama** setelahnya. Case dihitung satu kali
meskipun memiliki banyak pasangan.

Detail lengkap: `docs/aturan_1122.md`.

### Urutan event dan timestamp

- 11.7 dan 11.15/11.18 mengurutkan event dengan kunci
  `(time:timestamp, indeks asli XES)` — stable sort, sehingga timestamp identik
  mempertahankan urutan berkas.
- 11.22 memakai **urutan aktual trace** tanpa sorting; timestamp hanya untuk
  evidence.
- Tidak ada modul yang menghapus atau mengubah event dari log asli.

---

## H. CSV Export

`src/exporter.py` menghasilkan dua berkas dengan encoding **UTF-8-SIG** (nyaman
dibuka di Excel).

### `bpic17_summary.csv`

Satu baris per exercise:

| Kolom | Keterangan |
| :--- | :--- |
| `exercise_code` | Kode exercise (`11.7A`, `11.15`, `11.22`, ...) |
| `rule_description` | Deskripsi aturan |
| `case_count` | Jumlah case yang lolos |
| `total_cases` | Jumlah case yang dievaluasi |
| `mean_cycle_time_days` | Rata-rata cycle time (kosong bila tidak relevan) |
| `percentage` | Persentase case lolos terhadap `denominator` |
| `denominator` | Pembagi persentase; untuk 11.22 = jumlah case unik non-kosong |

Field yang tidak dimiliki suatu exercise dibiarkan kosong. `percentage`
tidak dihitung ulang oleh exporter.

### `bpic17_case_evidence.csv`

Satu baris per `(exercise_code, case_id)`:

| Kolom | Keterangan |
| :--- | :--- |
| `exercise_code` | Kode exercise |
| `case_id` | Case ID |
| `evidence` | JSON list baris bukti untuk case tersebut |
| `per_case_details` | JSON objek `per_case` untuk case tersebut |

Kolom JSON dapat dibaca kembali dengan `json.loads` dan mempertahankan seluruh
informasi pasangan (termasuk `pair_id` dan `role` pada 11.22).

Skema lengkap dan contoh pemakaian: `docs/csv_export.md`.

---

## I. Testing

```bash
# Seluruh test
pytest -v

# Per modul
pytest -v tests/test_loader.py
pytest -v tests/test_117.py
pytest -v tests/test_115_118.py
pytest -v tests/test_1122.py
pytest -v tests/test_exporter.py
pytest -v tests/test_integration.py
```

Seluruh unit test memakai **event log XES sintetis** dan tidak membutuhkan
dataset BPIC17. Integration test membuat XES sintetis, menjalankan seluruh
modul analisis, mengekspor CSV ke direktori sementara (`tmp_path`), lalu
membacanya kembali untuk validasi.

Skenario dan hasil pengujian: `docs/pengujian.md`.

---

## J. Limitations

1. **Dataset tidak disertakan.** Berkas XES harus diunduh terpisah dari
   4TU.ResearchData.
2. **GUI belum ada.** PySide6 baru direncanakan; belum ada antarmuka desktop di
   repository ini.
3. **Belum ada pengujian performa.** Log BPIC17 berisi ±1,2 juta event; performa
   pada perangkat kelas bawah belum diukur.
4. **11.18 berbeda dari Disco.** Hasil modul (3 case) sesuai versi Celonis,
   sedangkan Disco v2.0 memberi 8 case. Perbedaan ini berasal dari definisi
   tool, bukan filter; belum diverifikasi lebih lanjut (lihat
   `docs/aturan_115_118.md`).
5. **11.22 memakai urutan trace apa adanya.** Bila berkas XES tersusun tidak
   kronologis, posisi `i < j` mengikuti urutan berkas, bukan urutan waktu.
   Untuk BPIC17 yang tersusun kronologis, keduanya ekuivalen.
6. **Sanity check dataset asli untuk 11.22 belum dijalankan** pada lingkungan
   pengembangan Anggota 4 karena dataset tidak tersedia.
7. **Ekspor CSV bersifat datar.** Evidence kompleks disimpan sebagai JSON
   dalam satu sel, sehingga analisis lanjutan memerlukan parsing JSON.

---

## K. F10 Visualisasi Petri Net & Filter Event Log General-Purpose

Aplikasi ini bersifat **general-purpose** dan tidak terbatas pada exercise BPIC17. Pengguna dapat memuat berkas XES apa pun, mengeksplorasi case, memfilter event log, dan memvisualisasikan model Petri Net dari hasil discovery.

### 1. Dependensi & Kebutuhan Sistem

- **Dependensi Python**: tercantum di `requirements.txt` (`PySide6`, `pm4py`, `pandas`, `graphviz`, dll.).
- **Executable Graphviz (`dot`)**: wajib terpasang pada `PATH` sistem untuk merender diagram Petri Net ke SVG/PNG.
  - macOS: `brew install graphviz`
  - Ubuntu/Debian: `sudo apt-get install graphviz`
  - Windows: unduh installer Graphviz dan tambahkan folder `bin` ke `PATH`.

### 2. Menjalankan GUI

```bash
.venv/bin/python main.py
```

### 3. Integrasi Hasil Alpha Miner & Inductive Miner

Halaman **8. Visualisasi Petri Net** tidak menjalankan ulang discovery; ia menerima objek `net`, `im`, dan `fm` melalui API publik `MainWindow`:

```python
# Contoh hasil Alpha Miner
alpha_net, alpha_im, alpha_fm = pm4py.discover_petri_net_alpha(event_log)
window.set_petri_net_result(
    {
        "algorithm": "Alpha Miner",
        "net": alpha_net,
        "im": alpha_im,
        "fm": alpha_fm,
    },
    algorithm="Alpha Miner",
)

# Contoh hasil Inductive Miner
ind_net, ind_im, ind_fm = pm4py.discover_petri_net_inductive(event_log)
window.set_petri_net_result(
    {
        "algorithm": "Inductive Miner",
        "net": ind_net,
        "im": ind_im,
        "fm": ind_fm,
    },
    algorithm="Inductive Miner",
)
```

### 4. Contoh Penggunaan Menu Filter Event Log

Buka halaman **9. Filter Event Log** setelah memuat dataset XES:
1. **Filter Aktivitas**: masukkan satu atau beberapa nama aktivitas dipisahkan koma (mis. `A_Create Application, O_Accepted`).
2. **Filter Case ID**: masukkan satu atau beberapa Case ID dipisahkan koma.
3. **Filter Atribut Event**: pilih kolom atribut dari dropdown dan masukkan nilai pencarian (case-insensitive).
4. **Filter Rentang Waktu**: atur waktu mulai dan selesai.
5. Klik **Terapkan Filter** untuk melihat jumlah case/event sebelum & sesudah filter, atau **Reset Filter** untuk kembali ke event log asli (log asli tidak pernah dimodifikasi).

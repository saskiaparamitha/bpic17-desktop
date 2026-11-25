# CSV Export — `src/exporter.py`

Modul ini mengubah satu atau beberapa `AnalysisResult` (`src/contracts.py`)
menjadi dua berkas CSV yang dapat dibuka langsung di Microsoft Excel.

- `bpic17_summary.csv` — ringkasan satu baris per exercise.
- `bpic17_case_evidence.csv` — satu baris per case, berisi evidence dan detail
  per case dalam bentuk JSON.

Kedua berkas ditulis dengan encoding **UTF-8-SIG** (`utf-8-sig`) sehingga
karakter non-ASCII tampil benar di Excel, dan pemisah baris `\n`.

---

## 1. API Publik

```python
from src.exporter import (
    export_results,
    export_summary_csv,
    export_case_evidence_csv,
    build_summary_rows,
    build_case_evidence_rows,
    ExportError,
)

# Kedua CSV sekaligus (dipakai GUI)
paths = export_results(results, output_dir="exports")
# -> {"summary": Path("exports/bpic17_summary.csv"),
#     "case_evidence": Path("exports/bpic17_case_evidence.csv")}

# Atau satu per satu dengan path kustom
export_summary_csv(results, "exports/ringkasan.csv")
export_case_evidence_csv(results, "exports/bukti.csv")
```

Bentuk `results` yang diterima:

| Masukan | Contoh |
| :--- | :--- |
| Satu `AnalysisResult` | `analyze_1122(log)` |
| `list[AnalysisResult]` | `[run_all_117(log)["11.7C"], analyze_1122(log)]` |
| `dict[str, AnalysisResult]` | `run_all_117(log)`, `run_all_115_118(log)`, atau gabungan keduanya |

Bentuk `dict` dianggap kumpulan hasil (diambil `.values()`), kecuali dict
tersebut memiliki key `exercise_code` — maka dianggap satu `AnalysisResult`.

`build_summary_rows` dan `build_case_evidence_rows` mengembalikan
`list[dict]` tanpa menulis berkas; berguna bila GUI ingin menampilkan tabel
pratinjau terlebih dahulu.

---

## 2. `bpic17_summary.csv`

Kolom (urutan tetap):

| Kolom | Tipe | Nullable | Sumber |
| :--- | :--- | :--- | :--- |
| `exercise_code` | string | tidak | `result["exercise_code"]` |
| `rule_description` | string | ya | `result["rule_description"]` |
| `case_count` | integer | ya | `summary["case_count"]` |
| `total_cases` | integer | ya | `summary["total_cases"]` |
| `mean_cycle_time_days` | float | ya | `summary["mean_cycle_time_days"]` |
| `percentage` | float | ya | `summary["percentage"]` |
| `denominator` | integer | ya | `summary["denominator"]`, fallback `summary["total_cases"]` |

Ketentuan:

- Nilai diambil dengan `summary.get(...)`. Field yang tidak dimiliki exercise
  tertentu ditulis sebagai sel kosong, bukan `0` dan bukan `nan`.
- `percentage` **tidak** dihitung ulang — modul analisis adalah sumber
  kebenaran. Jika tidak ada, sel dibiarkan kosong.
- `mean_cycle_time_days` hanya terisi untuk 11.7 A–E (dan hasil lain yang
  menyediakannya); 11.15, 11.18, dan 11.22 membiarkannya kosong.
- `denominator` untuk 11.22 = jumlah seluruh case unik non-kosong.
- Hasil 11.7 A–E, 11.15, 11.18, dan 11.22 dapat diekspor dalam satu berkas:
  setiap analisis menjadi satu baris.

Contoh:

```csv
exercise_code,rule_description,case_count,total_cases,mean_cycle_time_days,percentage,denominator
11.7A,"Menghitung jumlah keseluruhan case unik...",31509,31509,21.8996,100.0,31509
11.15,"Case dengan aktivitas 'W_Assess Potential Fraud'...",13,31509,0.0413,31509
11.22,"Case dengan minimal satu event 'O_Cancelled'...",1234,31509,3.9165,31509
```

---

## 3. `bpic17_case_evidence.csv`

Kolom (urutan tetap):

| Kolom | Tipe | Nullable | Isi |
| :--- | :--- | :--- | :--- |
| `exercise_code` | string | tidak | Kode exercise |
| `case_id` | string | tidak | Case ID |
| `evidence` | JSON string | ya | List baris evidence milik case tersebut |
| `per_case_details` | JSON string | ya | Objek `per_case` milik case tersebut |

Aturan:

- **Satu baris per `(exercise_code, case_id)`**.
- Kolom `evidence` **tidak** dideduplikasi: seluruh pasangan/baris pembukti
  untuk case tersebut dipertahankan, termasuk `pair_id` dan `role` pada 11.22.
- Kolom JSON memakai `json.dumps(..., ensure_ascii=False)` sehingga teks
  Indonesia tetap terbaca.
- Case yang muncul di `evidence` tetapi tidak ada di `per_case` tetap
  dituliskan, agar tidak ada bukti yang hilang. Urutan case mengikuti
  `per_case` lebih dulu, lalu case sisa dari `evidence`.

Contoh isi kolom `evidence` untuk 11.22:

```json
[
  {"case_id": "Application_1", "pair_id": 1, "role": "cancelled",
   "event_index": 3, "position": 3, "concept:name": "O_Cancelled",
   "time:timestamp": "2017-01-03T08:00:00+00:00",
   "lifecycle:transition": "complete", "org:resource": "User_144",
   "evidence_note": "O_Cancelled (posisi 3) eventually precedes O_Accepted (posisi 7)"},
  {"case_id": "Application_1", "pair_id": 1, "role": "accepted",
   "event_index": 7, "position": 7, "concept:name": "O_Accepted",
   "time:timestamp": "2017-01-09T11:15:00+00:00",
   "lifecycle:transition": "complete", "org:resource": "User_144",
   "evidence_note": "O_Cancelled (posisi 3) eventually precedes O_Accepted (posisi 7)"}
]
```

### Jaminan round-trip

`json.loads` pada kolom `evidence` mengembalikan struktur yang identik dengan
`list` evidence asli per case. Tidak ada pasangan yang hilang, tergabung, atau
berubah tipe. Hal ini diuji di `tests/test_exporter.py`
(`test_case_evidence_one_row_per_case_and_json_roundtrip`).

Untuk membaca kembali dari pandas:

```python
import json
import pandas as pd

frame = pd.read_csv("exports/bpic17_case_evidence.csv", encoding="utf-8-sig")
rows = json.loads(frame.loc[0, "evidence"])
```

---

## 4. Serialisasi Nilai

Sebelum `json.dumps`, nilai dinormalkan secara rekursif oleh `_to_json_safe`:

| Nilai asal | Hasil JSON |
| :--- | :--- |
| `None`, `NaN`, `NaT`, `pd.NA` | `null` |
| `datetime` / `date` | string ISO-8601 |
| `tuple` / `set` | `list` |
| `dict` | `dict` dengan key string |
| `str` / `int` / `float` / `bool` | apa adanya |

Tidak ada argumen `default=str` yang menyamarkan tipe salah; nilai yang tidak
dapat diserialisasi akan memunculkan `TypeError` yang jelas.

---

## 5. Penanganan Error

| Kondisi | Exception | Pesan |
| :--- | :--- | :--- |
| Masukan bukan `AnalysisResult`/list/dict | `ValueError` | "Hasil analisis harus berupa AnalysisResult, ..." |
| `AnalysisResult` kehilangan key wajib | `ValueError` | "AnalysisResult untuk exercise '...' tidak lengkap; key yang hilang: ..." |
| Folder induk belum ada | — | Dibuat otomatis (`mkdir(parents=True)`) |
| Gagal menulis berkas (izin, path salah) | `ExportError` | "Gagal menulis <label> ke <path>: ..." |

Fungsi ekspor **tidak memutasi** `AnalysisResult` yang diberikan
(diuji di `test_export_does_not_mutate_results`).

---

## 6. Contoh Pemakaian di GUI (Anggota 5)

```python
from src.analysis_117 import run_all_117
from src.analysis_115_118 import run_all_115_118
from src.analysis_1122 import analyze_1122
from src.exporter import export_results, ExportError

combined = {
    **run_all_117(event_log),
    **run_all_115_118(event_log),
    "11.22": analyze_1122(event_log),
}

try:
    paths = export_results(combined, output_dir="exports")
except ExportError as error:
    tampilkan_pesan_error(str(error))
else:
    tampilkan_pesan_sukses(paths["summary"], paths["case_evidence"])
```

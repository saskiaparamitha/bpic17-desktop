# Dokumentasi Pengujian — Anggota 4

Cakupan: Exercise 11.22, CSV exporter, dan integration test lintas modul.

**Lingkungan pengujian lokal:** Python 3.14.8, pandas 3.1.1, PM4Py 2.7.23.15,
pytest 9.2.0 (macOS arm64).

> Catatan: seluruh pengujian di bawah memakai **event log XES sintetis**.
> Dataset BPIC17 asli tidak tersedia di workspace ini, sehingga sanity check
> terhadap dataset asli **belum dijalankan** (lihat bagian 6).

---

## 1. Perintah Pengujian

```bash
# Seluruh suite
pytest -v

# Hanya Exercise 11.22
pytest -v tests/test_1122.py

# Hanya CSV exporter
pytest -v tests/test_exporter.py

# Hanya integration test
pytest -v tests/test_integration.py

# Regresi modul anggota 1-3
pytest -v tests/test_loader.py tests/test_117.py tests/test_115_118.py
```

---

## 2. Unit Test Exercise 11.22 (`tests/test_1122.py`)

Seluruh test memakai helper `write_xes` / `event` dari `tests/helpers.py`
(XES sintetis dibuat di `tmp_path`, bukan dataset BPIC17).

| # | Test | Skenario | Ekspektasi |
| :-- | :--- | :--- | :--- |
| 1 | `test_cancelled_directly_followed_by_accepted_matches` | `O_Cancelled` lalu `O_Accepted` bersebelahan | MATCH, 1 pasangan, 2 baris evidence |
| 2 | `test_cancelled_with_intervening_activity_still_matches` | `O_Cancelled` → 2 event penyela → `O_Accepted` | MATCH (eventually follows), index 1 < 4 |
| 3 | `test_accepted_before_cancelled_does_not_match` | `O_Accepted` sebelum `O_Cancelled` | NOT MATCH, percentage 0.0 |
| 4 | `test_only_cancelled_does_not_match` | hanya `O_Cancelled` | NOT MATCH |
| 5 | `test_only_accepted_does_not_match` | hanya `O_Accepted` | NOT MATCH |
| 6 | `test_without_target_activities_does_not_match` | tanpa kedua aktivitas | NOT MATCH |
| 7 | `test_multiple_pairs_counted_as_single_case` | C,A,C,A dalam satu case | 1 case, 2 pasangan, 4 baris evidence, `pair_ids == [1,2]` |
| 8 | `test_multiple_cases_and_duplicate_case_id` | 3 trace, salah satu Case ID duplikat | 1 case lolos, `total_cases == 2` |
| 9 | `test_empty_event_log` | `EventLog()` kosong | 0 case, denominator 0, tanpa `ZeroDivisionError` |
| 9b | `test_none_event_log_raises_value_error` | `analyze_1122(None)` | `ValueError` |
| 10 | `test_percentage_and_denominator_are_correct` | 1 match dari 4 case unik | `percentage == 25.0`, `denominator == 4` |
| 11 | `test_identical_timestamp_uses_trace_order` | timestamp identik, dua urutan XES berbeda | urutan cancelled→accepted MATCH; sebaliknya NOT MATCH |
| 12 | `test_event_log_is_not_mutated` | snapshot trace sebelum/sesudah analisis | identik (log tidak berubah) |
| 13 | `test_evidence_pair_invariants` | 2 pasangan dengan penyela | tiap `(case_id, pair_id)` tepat 2 baris, role lengkap, index cancelled < accepted |
| 14 | `test_analysis_result_contract` | kontrak keluaran | key `AnalysisResult` lengkap, `len(case_ids) == case_count == len(per_case)` |

Catatan implementasi untuk skenario 9: `load_xes` (Anggota 1) menolak berkas
XES tanpa trace, sehingga log kosong diuji dengan `EventLog()` PM4Py langsung.
Ini bukan bug — validasi loader memang disengaja.

### Hasil

```
15 passed
```

---

## 3. Unit Test CSV Exporter (`tests/test_exporter.py`)

| Test | Yang divalidasi |
| :--- | :--- |
| `test_summary_rows_cover_all_exercises` | Kolom & urutan tepat, 11.15/11.22 `mean_cycle_time_days` kosong, fallback `denominator` dari `total_cases` |
| `test_summary_does_not_compute_percentage` | `percentage` tidak dihitung ulang oleh exporter |
| `test_case_evidence_one_row_per_case_and_json_roundtrip` | 1 baris per case, `json.loads` mengembalikan struktur identik (termasuk `pair_id`) |
| `test_case_evidence_keeps_evidence_without_per_case` | Bukti tidak hilang bila `per_case` tidak memuat case tersebut |
| `test_csv_uses_utf8_sig_bom` | 3 byte awal = `EF BB BF` |
| `test_nested_output_directory_is_created` | Folder tujuan berlapis dibuat otomatis |
| `test_input_forms_produce_same_rows` | single / list / dict menghasilkan baris sama |
| `test_export_results_returns_both_paths` | `export_results` mengembalikan dua path valid |
| `test_none_nan_and_datetime_are_handled` | `None`→`null`, `datetime`→ISO, `NaN`→`null`, `tuple`→list, tidak ada literal `nan` |
| `test_numpy_scalars_keep_native_type` | `np.int64`/`np.float64`/`np.bool_` menjadi tipe Python native; `np.nan` → `null` |
| `test_na_values_are_written_as_empty` | `NaN`/`pd.NA` di summary ditulis sebagai sel kosong; fallback `denominator` tetap bekerja |
| `test_empty_results_write_header_only` | Hasil kosong tetap menghasilkan CSV dengan header benar |
| `test_build_case_evidence_rows_matches_written_csv` | `build_case_evidence_rows` mengembalikan baris yang sama dengan CSV tertulis |
| `test_invalid_result_raises_value_error` | `AnalysisResult` tidak lengkap → `ValueError` |
| `test_unwritable_path_raises_export_error` | Path tidak bisa ditulis → `ExportError` dengan pesan jelas |
| `test_export_does_not_mutate_results` | Hasil analisis asli tidak berubah |

### Hasil

```
16 passed
```

---

## 4. Integration Test (`tests/test_integration.py`)

Dataset sintetis 4 trace:

| Case | Pola | Peran |
| :--- | :--- | :--- |
| `APP_MATCH` | Cancel → penyela → Fraud complete ×2 (U1) → Accepted | Lolos 11.7C, 11.15, 11.18, 11.22 |
| `APP_REFUSED` | Create → Refused → Cancelled (akhir) | Lolos 11.7D, 11.7E |
| `APP_PLAIN` | Create → Validate | Hanya menambah total case |
| `APP_ACCEPT_FIRST` | Create → Accepted → Cancelled | Lolos 11.7C & 11.7E, **tidak** lolos 11.22 |

Alur yang diuji:

1. XES sintetis ditulis ke `tmp_path`.
2. `load_xes` → 4 case, 14 event.
3. `generate_overview` → total case/event konsisten, `mean_cycle_time_days` terisi.
4. `run_all_117` → 5 hasil, asersi per kode (termasuk endpoint 11.7E).
5. `run_all_115_118` → 11.15 & 11.18 sama-sama hanya `APP_MATCH`.
6. `analyze_1122` → hanya `APP_MATCH`.
7. Gabungan 8 `AnalysisResult`.
8. `export_results` → dua CSV.
9. `read_csv(encoding="utf-8-sig")` → summary 8 baris, evidence 1 baris per case.
10. Validasi silang `case_count` CSV vs `len(case_ids)`, dan `json.loads` evidence
    memuat pasangan `cancelled`/`accepted`.

Test kedua (`test_integration_artifacts_stay_in_tmp`) memastikan hanya tiga
berkas berada di `tmp_path` (XES + dua CSV), sehingga tidak ada artefak yang
tertinggal di repository.

### Hasil

```
2 passed
```

---

## 5. Hasil Seluruh Suite

```
$ pytest -v
collected 61 items
...
61 passed, 1 warning in 1.57s
```

Rincian:

| Berkas | Jumlah test | Status |
| :--- | :--- | :--- |
| `tests/test_loader.py` | 8 | PASSED (tidak diubah) |
| `tests/test_117.py` | 7 | PASSED (tidak diubah) |
| `tests/test_115_118.py` | 13 | PASSED (tidak diubah) |
| `tests/test_1122.py` | 15 | PASSED (baru) |
| `tests/test_exporter.py` | 16 | PASSED (baru) |
| `tests/test_integration.py` | 2 | PASSED (baru) |
| **Total** | **61** | **semua PASSED** |

Tidak ada test yang gagal, error, atau di-skip.

Satu-satunya warning berasal dari PM4Py:

```
UserWarning: Install the optional requirement `r4pm` to import/export files faster.
```

Warning ini informatif dan tidak memengaruhi hasil.

---

## 6. Sanity Check Dataset BPIC17 Asli

**Status: BELUM DIJALANKAN.**

Dataset `BPI Challenge 2017.xes` tidak tersedia di workspace pengujian ini.
Sesuai instruksi proyek, tidak ada klaim hasil terhadap dataset asli. Untuk
menjalankannya saat dataset tersedia:

```bash
python -m src.analysis_1122 "data/BPI Challenge 2017.xes"
python -m src.analysis_117 "data/BPI Challenge 2017.xes"
python -m src.analysis_115_118 "data/BPI Challenge 2017.xes"
```

Ekspektasi dari modul lain yang sudah terdokumentasi (bukan hasil pengujian
Anggota 4): 11.7 A–E cocok dengan kunci materi, 11.15 ≈ 13 case, 11.18 = 3
case (lihat `docs/aturan_117.md` dan `docs/aturan_115_118.md`). Angka 11.22
pada BPIC17 belum diverifikasi.

---

## 7. Temuan Bug dan Perbaikan Selama Implementasi

| # | Temuan | Dampak | Perbaikan |
| :-- | :--- | :--- | :--- |
| 1 | Ekspektasi awal integration test mengira `APP_ACCEPT_FIRST` tidak lolos 11.7E | Test gagal (false negative), bukan bug modul | Asersi diperbaiki: trace tersebut memang diakhiri `O_Cancelled`, sehingga sah lolos **endpoint** filter. Modul 11.7 tidak diubah. |
| 2 | Rencana awal menguji empty log lewat `load_xes` | `load_xes` menolak log tanpa trace sehingga test error | Empty log diuji dengan `EventLog()` PM4Py langsung; perilaku loader tidak diubah karena validasi tersebut disengaja. |
| 3 | `cvxopt` di Python 3.15 ter-build tanpa GLPK → `ImportError: cannot import name 'glpk'` saat PM4Py diimpor | Environment pengujian tidak bisa import PM4Py | Venv pengujian dipindah ke Python 3.14 yang memiliki wheel cvxopt lengkap. Tidak ada perubahan kode proyek. |
| 4 | Helper penulisan XES duplikat di 3 file test lama | Risiko divergensi format | Ditambahkan `tests/helpers.py` + fixture `xes_writer` untuk modul Anggota 4. Test lama **tidak** diubah agar tidak menimbulkan regresi. |
| 5 | Scalar numpy (`np.int64`, `np.float64`, `np.bool_`) jatuh ke `str()` di `_to_json_safe` | Tipe berubah: angka jadi string `"3"`, boolean jadi `"True"` | Ditambahkan cabang `value.item()` sebelum fallback `str()`, sehingga JSON mempertahankan tipe numerik/boolean. Diuji di `test_numpy_scalars_keep_native_type`. |

Tidak ditemukan bug pada `analysis_1122` maupun `exporter` setelah test suite
dijalankan.

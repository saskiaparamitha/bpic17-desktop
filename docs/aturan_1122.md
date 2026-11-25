# Aturan Exercise 11.22 — Eventually Follows (O_Cancelled → O_Accepted)

**Modul:** `src/analysis_1122.py`
**Pengujian unit:** `tests/test_1122.py`
**Fungsi publik:** `analyze_1122(event_log)`, `find_cancelled_accepted_pairs(trace)`

---

## 1. Definisi Formal

Sebuah case lolos filter jika dan hanya jika terdapat posisi event `i` dan `j`
pada trace dengan:

```
i < j
activity[i] == "O_Cancelled"
activity[j] == "O_Accepted"
```

Kedua event **tidak harus bersebelahan**. Ini adalah pola **eventually follows**.

---

## 2. Eventually Follows vs Directly Follows

Ini pembeda terpenting pada Exercise 11.22 dan sumber kesalahan paling umum.

| Pola | Definisi formal | Event penyela |
| :--- | :--- | :--- |
| **Directly follows** | `∃ i : activity[i] == X ∧ activity[i+1] == Y` | **Dilarang** — `Y` harus tepat setelah `X` |
| **Eventually follows** | `∃ i, j : i < j ∧ activity[i] == X ∧ activity[j] == Y` | **Diperbolehkan** sebanyak apa pun |

Exercise 11.22 memakai **eventually follows**. Artinya `O_Cancelled` boleh
diikuti oleh sejumlah event lain (`W_Call after offers`, `A_Submitted`,
`W_Validate application`, dan sebagainya) sebelum `O_Accepted`, selama posisi
`O_Accepted` lebih besar dari posisi `O_Cancelled`.

- Jika kasus diimplementasikan sebagai *directly follows* (mensyaratkan
  bersebelahan), Case A pada soal akan **salah** dinilai NOT MATCH.
- Pencarian hanya dilakukan ke **depan** (`i+1 .. len(trace)-1`), sehingga
  `O_Accepted` yang muncul **sebelum** `O_Cancelled` tidak pernah dianggap
  memenuhi kondisi.

---

## 3. Contoh dari Soal

| # | Trace | Hasil | Alasan |
| :-- | :--- | :--- | :--- |
| A | `O_Cancelled → W_Call after offers → O_Accepted` | **MATCH** | Ada penyela, tetapi posisi `O_Accepted` lebih akhir (`i < j`) |
| B | `O_Accepted → O_Cancelled` | **NOT MATCH** | Tidak ada `O_Accepted` **setelah** `O_Cancelled` |
| C | `O_Cancelled → W_Call after offers → O_Cancelled` | **NOT MATCH** | Tidak ada `O_Accepted` sama sekali |
| D | `O_Cancelled → O_Accepted → O_Cancelled → O_Accepted` | **MATCH (1 case)** | Dua pasangan ditemukan, tetapi case dihitung satu kali |

---

## 4. Penentuan Pasangan Pembukti (Evidence)

Untuk setiap `O_Cancelled` pada trace, modul mencari **`O_Accepted` pertama yang
muncul setelahnya**. Aturan ini deterministik sehingga tidak ada pasangan yang
ambigu ketika satu case memiliki beberapa `O_Cancelled` dan beberapa
`O_Accepted`.

Contoh:

```
posisi : 1 O_Cancelled
         2 O_Accepted
         3 O_Cancelled
         4 W_Call after offers
         5 O_Accepted
```

Pasangan: `(1, 2)` dan `(3, 5)` → 2 pasangan, case tetap dihitung **1 kali**.

Setiap pasangan menghasilkan **tepat dua baris** evidence:

| Field | Nilai baris cancelled | Nilai baris accepted |
| :--- | :--- | :--- |
| `case_id` | ID case | ID case |
| `pair_id` | nomor pasangan (1..n) | nomor pasangan yang sama |
| `role` | `cancelled` | `accepted` |
| `event_index` / `position` | posisi 1-based event `O_Cancelled` | posisi 1-based event `O_Accepted` |
| `concept:name` / `activity` | `O_Cancelled` | `O_Accepted` |
| `time:timestamp` / `timestamp` | ISO-8601 | ISO-8601 |
| `lifecycle:transition` | nilai atribut (bila ada) | nilai atribut (bila ada) |
| `org:resource` | nilai atribut (bila ada) | nilai atribut (bila ada) |
| `evidence_note` | penjelasan posisi | penjelasan posisi |

Invarian yang dijamin dan diuji:

1. Setiap `(case_id, pair_id)` memiliki tepat 2 baris dengan role
   `{cancelled, accepted}`.
2. `event_index` baris cancelled **selalu** lebih kecil daripada baris accepted
   pada pasangan yang sama.
3. Himpunan `pair_id` per case adalah `{1 .. pair_count}` tanpa celah, sama
   persis dengan `per_case[i]["pair_ids"]`.

`per_case` memuat ringkasan pasangan:

```json
{
  "case_id": "Application_X",
  "pair_count": 2,
  "pair_ids": [1, 2],
  "pairs": [
    {"pair_id": 1, "cancelled_index": 1, "accepted_index": 2},
    {"pair_id": 2, "cancelled_index": 3, "accepted_index": 5}
  ],
  "cancelled_positions": [1, 3],
  "accepted_positions": [2, 5],
  "first_cancelled": "2017-01-03T08:00:00+00:00",
  "first_accepted": "2017-01-06T10:30:00+00:00"
}
```

---

## 5. Satu Case Dihitung Satu Kali

`summary["case_count"]` dihitung dari **jumlah case yang lolos**, bukan dari
jumlah pasangan. `summary["pair_count"]` disediakan terpisah sebagai total
pasangan pembukti. Case dengan 5 pasangan tetap menyumbang 1 ke `case_count`.

Case ID duplikat pada event log juga hanya dihitung satu kali, menggunakan
mekanisme `seen_case_ids` yang sama dengan modul analisis lain.

---

## 6. Denominator

`summary["denominator"]` (alias dari `summary["total_cases"]`) adalah jumlah
**seluruh case unik non-kosong** pada event log aktif:

- trace tanpa event (`len(trace) == 0`) tidak dihitung;
- Case ID duplikat tidak dihitung dua kali;
- seluruh case dihitung, baik yang lolos maupun tidak.

Persentase:

```
percentage = (case_count / denominator) * 100
```

Jika denominator bernilai 0 (log kosong), `percentage = 0.0` tanpa
`ZeroDivisionError`.

---

## 7. Urutan Event dan Timestamp

- Urutan event mengikuti **urutan aktual trace** sebagaimana dikembalikan
  loader. Modul **tidak** melakukan sorting ulang dan tidak menormalkan urutan
  berdasarkan timestamp.
- `time:timestamp` hanya dipakai untuk mengisi evidence, bukan untuk menentukan
  posisi `i < j`.
- Karena tidak ada sorting, timestamp identik **tidak mungkin** mengubah hasil.
  Dua trace dengan timestamp sama persis tetapi urutan XES berbeda (satu
  `O_Cancelled` dulu, satu `O_Accepted` dulu) akan menghasilkan keputusan
  berbeda — sesuai urutan trace masing-masing.
- Tidak ada event yang dihapus atau dimodifikasi; trace asli tetap utuh
  (diuji di `test_event_log_is_not_mutated`).

---

## 8. Pencocokan Nama Aktivitas

Perbandingan memakai **exact match** (`"O_Cancelled"`, `"O_Accepted"`), sama
seperti `src/analysis_117.py`. Normalisasi `casefold` **tidak** dipakai di sini
karena kedua nama aktivitas ini memang camel-case pada dataset BPIC17 dan tidak
terdapat variasi kapitalisasi.

---

## 9. Ringkasan Keluaran

```python
{
  "exercise_code": "11.22",
  "rule_description": "...",
  "summary": {
    "case_count": int,          # case lolos, dihitung 1x per case
    "total_cases": int,         # denominator
    "denominator": int,         # alias total_cases
    "percentage": float,        # case_count / denominator * 100
    "cancelled_activity": "O_Cancelled",
    "accepted_activity": "O_Accepted",
    "pair_count": int           # total pasangan pembukti
  },
  "case_ids": [...],
  "evidence": [...],            # 2 baris per pasangan
  "per_case": [...]
}
```

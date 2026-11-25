# Dokumentasi Metode & Aturan Filter Exercise 11.7 (A–E)

**Modul Terkait:** `src/analysis_117.py`  
**Pengujian Unit:** `tests/test_117.py`  
**Fitur Aplikasi:** F03 — Analisis Exercise 11.7 (A–E) & Perhitungan *Cycle Time*  
**Penanggung Jawab:** Anggota 2

---

## 1. Metode & Prinsip Perhitungan

Seluruh fungsi pada `src/analysis_117.py` memproses objek `EventLog` PM4Py hasil pembacaan `load_xes()` dari `src/data_loader.py` secara dinamis tanpa nilai jawaban statis (*hard-code*) dan mengikuti empat prinsip utama:

1. **Agregasi pada Level *Case* Unik:**
   - Identitas setiap *case* diambil melalui `get_trace_case_id(trace)` (`trace.attributes["concept:name"]` atau fallback `"case:concept:name"`).
   - Setiap *case* unik hanya dihitung **satu kali** dalam metrik agregat (`case_count`), meskipun *event* pemicu (misalnya `O_Accepted` atau `O_Refused`) muncul lebih dari satu kali pada satu *trace* yang sama.
2. **Perhitungan Durasi (*Cycle Time*) dari *Trace* Utuh:**
   - Durasi setiap *case* dihitung menggunakan `calculate_case_duration(trace)` dari `src/overview.py`:
     $$\text{Cycle Time (hari)} = \frac{t_{\text{akhir}} - t_{\text{awal}}}{86.400 \text{ detik}}$$
   - **Tidak ada pemotongan atau penghapusan *event*** dari *trace* sebelum menghitung durasi. Dengan demikian, durasi suatu *case* yang lolos filter *contains* maupun *endpoint* tetap merepresentasikan waktu tempuh proses dari *event* pertama hingga *event* terakhir pada *trace* aslinya.
   - Apabila suatu *trace* hanya memiliki **1 *event* tunggal**, maka $t_{\text{akhir}} = t_{\text{awal}}$ sehingga durasinya bernilai `0.0` hari.
3. **Aturan Urutan *Event* & Penanganan *Timestamp* Identik (*Tie-Breaking*):**
   - Setiap *event* di dalam *trace* diurutkan secara **stabil (*stable sort* / Python *Timsort*)** menggunakan kunci `(time:timestamp, indeks_asli_xes)`.
   - Jika dua *event* memiliki *timestamp* berbeda, urutan mengikuti kronologi waktu sebenarnya.
   - Jika terdapat beberapa *event* dengan `time:timestamp` yang **identik persis hingga milidetik** (misalnya kejadian simultan `A_Cancelled` dan `O_Cancelled` pada akhir *trace*), urutan kemunculan asli `<event>` di dalam berkas XML `.xes` dipertahankan secara deterministik. Perilaku ini konsisten dengan cara kerja kakas referensi Disco dan Celonis.
4. **Kepatuhan Kontrak Keluaran (`AnalysisResult`):**
   - Kelima fungsi (`analyze_117_a` s.d. `analyze_117_e`) serta fungsi satu lintasan `run_all_117(event_log)` mengembalikan struktur `AnalysisResult` dari `src/contracts.py` yang berisi `exercise_code`, `rule_description`, `summary`, `case_ids`, `evidence`, dan `per_case`.

---

## 2. Definisi Operasional Aturan Filter (11.7 A – 11.7 E)

| Kode | Nama Kategori | Jenis Filter | Kondisi Operasional Lolos Filter | Bukti Event (`evidence`) yang Disimpan |
| :--- | :--- | :--- | :--- | :--- |
| **11.7 A** | *Total Cases* | Tanpa penyaringan (*All Unique Cases*) | Seluruh *trace* tidak kosong dengan Case ID unik pada *event log* aktif. | *Event* pertama pada masing-masing *case* sebagai penanda inisiasi *trace*. |
| **11.7 B** | *Overall Mean Cycle Time* | Tanpa penyaringan (*All Unique Cases*) | Menghitung rata-rata aritmetika (*mean*) *cycle time* dalam satuan hari atas seluruh *case* unik. | Pasangan *event* paling awal (*start*) dan *event* paling akhir (*end*) penentu rentang waktu tiap *case* (atau 1 *event* jika *trace* tunggal). |
| **11.7 C** | *Successful Cases* | *Contains Filter* (Level *Case*) | *Trace* memiliki **minimal satu** *event* dengan `concept:name == "O_Accepted"`. | Seluruh baris *event* beraktivitas `O_Accepted` di dalam *case* terpilih. |
| **11.7 D** | *Unsuccessful Cases* | *Contains Filter* (Level *Case*, *Non-Exclusive*) | *Trace* memiliki **minimal satu** *event* dengan `concept:name == "O_Refused"`. Tidak dipaksa saling eksklusif terhadap 11.7 C (satu aplikasi dengan multi-*offer* dapat memiliki penawaran yang ditolak sekaligus penawaran lain yang diterima). | Seluruh baris *event* beraktivitas `O_Refused` di dalam *case* terpilih. |
| **11.7 E** | *Canceled Cases* | *Endpoint Filter* (*Last Event*) | **Hanya *event* paling akhir** pada urutan *trace* (`ordered_events[-1]`) yang memiliki `concept:name == "O_Cancelled"`. Jika *trace* memuat `O_Cancelled` di tengah namun masih diikuti *event* lain sesudahnya, *case* tersebut **tidak** dihitung sebagai *canceled*. | Baris *event* terakhir beraktivitas `O_Cancelled` pada ujung *trace*. |

---

## 3. Hasil Pengujian pada Dataset BPIC17 Asli & Perbandingan *Sanity Check*

Pengujian dilakukan menggunakan dataset utama **`BPI Challenge 2017.xes`** (sumber: 4TU.ResearchData, `31.509` *cases* dan `1.202.267` *events*). Tabel berikut membandingkan hasil perhitungan aplikasi dengan kunci referensi pada materi dosen **`BPIC-2017.pdf` (Solution 11.7, halaman 7)**:

| Kode | Metrik | Hasil Aplikasi (`src/analysis_117.py`) | Kunci Materi `BPIC-2017.pdf` | Evaluasi & Penjelasan Presisi |
| :--- | :--- | :--- | :--- | :--- |
| **11.7 A** | Jumlah *Case* | **31.509 *cases*** | 31,509 *cases* | **Sama persis (100% cocok).** |
| **11.7 B** | *Mean Cycle Time* | **21,8996 hari** (`~21,9` hari) | 21.9 *days* | **Sama persis** (identik juga dengan angka `21.90` pada *dashboard* referensi hal. 20 dan hasil `overview.py`). |
| **11.7 C** | *Successful Cases* & *Mean Cycle Time* | **17.228 *cases*** \| **18,1343 hari** (`~18,1` hari) | 17,228 *cases*, 18.1 *days* | **Sama persis** baik jumlah *case* maupun pembulatan 1 desimal. |
| **11.7 D** | *Unsuccessful Cases* & *Mean Cycle Time* | **3.720 *cases*** \| **16,8775 hari** (`~16,9` hari) | 3,720 *cases*, 16.8 *days* | **Jumlah *case* sama persis (3.720).** Nilai eksak `16,8775` hari ditampilkan `16.8 days` pada kakas Disco karena pemotongan desimal (*truncation* / pembulatan jam), sedangkan pembulatan matematis terdekat adalah `16,9` hari. |
| **11.7 E** | *Canceled Cases* & *Mean Cycle Time* | **4.436 *cases*** \| **23,5104 hari** (`~23,5` hari) | 4,436 *cases*, 23 *days* | **Jumlah *case* sama persis (4.436).** Pada kunci buku nilai durasi dituliskan bulat tanpa desimal (`23 days` / pemotongan bagian pecahan), sedangkan rata-rata eksak berbasis selisih detik penuh adalah `23,5104` hari. |

---

## 4. Contoh Bukti *Case* (*Case Evidence*) pada BPIC17 Asli

Berikut sampel *case* nyata dari hasil eksekusi pada `BPI Challenge 2017.xes` yang dapat ditelusuri lebih lanjut melalui fitur **Case Explorer (F07)**:

- **11.7 C (*Successful Cases* — `O_Accepted`):**
  - `Application_652823628` — 40 *event*, durasi *trace* utuh `13,2486` hari, aktivitas akhir `W_Validate application`.
  - `Application_428409768` — 45 *event*, durasi *trace* utuh `12,8199` hari, aktivitas akhir `W_Validate application`.
- **11.7 D (*Unsuccessful Cases* — `O_Refused`):**
  - `Application_1691306052` — 31 *event*, durasi *trace* utuh `6,1345` hari, aktivitas akhir `W_Validate application`.
  - `Application_1878239836` — 32 *event*, durasi *trace* utuh `9,8302` hari, aktivitas akhir `W_Validate application`.
- **11.7 E (*Canceled Cases* — *Endpoint* `O_Cancelled`):**
  - `Application_1746793196` — 84 *event*, durasi *trace* utuh `26,9889` hari, aktivitas paling akhir `O_Cancelled`.
  - `Application_1018615109` — 38 *event*, durasi *trace* utuh `20,4153` hari, aktivitas paling akhir `O_Cancelled`.

---

## 5. Rekap Pengujian Unit Log Sintetis (`tests/test_117.py`)

Pengujian unit mandiri dijalankan menggunakan `pytest -v tests/test_117.py` terhadap 7 fungsi uji komprehensif tanpa ketergantungan pada file besar BPIC17:

1. `test_117_a_and_b_with_single_event_trace_and_overview_parity` — Memastikan perhitungan total *case*, penanganan *trace* 1 *event* (`0.0` hari), dan kesamaan presisi `11.7B` dengan `generate_overview()` milik Anggota 1.
2. `test_117_c_duplicate_accepted_counted_once_and_full_trace_duration` — Memastikan *case* dengan 2× `O_Accepted` tetap dihitung **1 *case*** (dengan 2 baris `evidence`) dan durasinya tetap dihitung dari *trace* utuh (10,0 hari, bukan selisih antar `O_Accepted`).
3. `test_117_c_and_d_overlap_non_exclusive` — Memastikan *case* yang memuat `O_Refused` sekaligus `O_Accepted` lolos pada kedua kategori `11.7C` dan `11.7D`.
4. `test_117_e_cancelled_middle_vs_endpoint` — Memastikan `O_Cancelled` di tengah *trace* yang diikuti *event* lain ditolak oleh `11.7E`, sedangkan `O_Cancelled` di posisi terakhir (termasuk *trace* 1 *event*) diterima.
5. `test_117_e_identical_timestamp_and_chronological_order` — Memastikan konsistensi urutan *event* saat terdapat *timestamp* yang identik pada akhir *trace*.
6. `test_117_empty_matches_and_duplicate_case_id_guard` — Memastikan hasil filter 0 *case* mengembalikan `mean_cycle_time_days == 0.0` tanpa `ZeroDivisionError` serta mencegah penghitungan ganda Case ID identik.
7. `test_run_all_117_matches_individual_functions_and_contracts` — Memastikan seluruh kunci kontrak `AnalysisResult` terpenuhi dan `len(case_ids) == summary["case_count"] == len(per_case)`.

# Dokumentasi Evaluasi Soundness & Kualitas Model (Anggota 5 — Fitur F11 & F12)

Dokumen ini memuat spesifikasi teknis, konfigurasi eksperimen, **hasil metrik aktual per model pada Sepsis Cases Event Log (Exercise 11.10 FBPM)**, serta interpretasi kualitas model untuk fitur **F11 (Correctness / Soundness)** dan **F12 (Fitness, Precision, Generalization, Simplicity)**.

- **Modul utama:** `src/model_evaluation.py`
- **Kontrak hasil:** `MetricOutcome` & `ModelEvaluationResult` di `src/contracts.py`
- **Background worker:** `ModelEvaluationWorker` di `src/workers.py`
- **Integrasi GUI:** Menu **`8. Soundness & Kualitas Model`** di `src/main_window.py`
- **Pengujian otomatis:** `tests/test_model_evaluation.py` & `tests/test_gui.py`

---

## 1. Sumber Data & Kontrak Integrasi

Modul evaluasi **tidak pernah menjalankan ulang *process discovery***. Seluruh evaluasi menerima:
1. Objek `DiscoveryResult` (`net`, `im`, `fm`, `algorithm`, `parameters`, `num_cases`, `num_events`, `pm4py_version`, `discovery_seconds`, `is_subset`, `subset_note`) dari **Alpha Miner** (Anggota 2) maupun **Inductive Miner** (Anggota 3).
2. Objek `event_log` aktif yang **sama persis** dengan saat *discovery* dijalankan (`prepare_event_log()` / `MainWindow.get_active_event_log()`), sehingga perbandingan antarmodel dijamin adil pada urutan *event* dan *preprocessing* yang identik.

---

## 2. Pemetaan Fungsi Resmi PM4Py & Penanganan Kegagalan (`N/A`)

Seluruh pengukuran memanggil fungsi evaluasi bawaan PM4Py dengan parameter *default*:

| Fitur | Dimensi | Fungsi PM4Py | Keluaran & Penanganan Kegagalan |
| :--- | :--- | :--- | :--- |
| **F11** | **Soundness** | `pm4py.check_soundness(net, im, fm)` | Mengekstrak elemen Boolean pertama dari tuple `(is_sound, diagnostics)` → `"Sound"` atau `"Not Sound"` beserta daftar `diagnostic_messages` (bukan menganggap tuple sebagai `True`). Bila pemeriksaan gagal atau marking tidak lengkap → **`N/A`** + alasan eksplisit. |
| **F12** | **Fitness** | `pm4py.fitness_token_based_replay(log, net, im, fm)` | Menampilkan nilai `log_fitness` (serta menyimpan `perc_fit_traces` dan `average_trace_fitness` pada panel detail). Jika gagal → **`N/A`** + alasan. |
| **F12** | **Precision** | `pm4py.precision_token_based_replay(log, net, im, fm)` | Menampilkan nilai float *token-based replay precision*. Jika gagal → **`N/A`** + alasan. |
| **F12** | **Generalization** | `pm4py.generalization_tbr(log, net, im, fm)` | Menampilkan nilai float *token-based replay generalization*. Jika gagal → **`N/A`** + alasan. |
| **F12** | **Simplicity** | `pm4py.simplicity_petri_net(net, im, fm)` | Menampilkan nilai float *simplicity* berbasis *inverse arc degree*. Jika gagal → **`N/A`** + alasan. |

Setiap metrik dieksekusi dalam blok `try/except` independen. Apabila satu metrik gagal dihitung, metrik tersebut wajib ditampilkan sebagai **`N/A`** beserta penyebabnya (**tidak pernah diganti angka `0`**), sementara keempat metrik lainnya tetap dihitung normal.

---

## 3. Konfigurasi Eksperimen (Sepsis Cases — Event Log)

| Aspek Konfigurasi | Nilai Aktual Eksperimen |
| :--- | :--- |
| **Nama Berkas Dataset** | `Sepsis Cases - Event Log.xes` (4TU.ResearchData — Exercise 11.10 FBPM) |
| **Cakupan Data** | **Full Log** (`is_subset = False`) — `1.050` cases unik, `15.214` events, `16` aktivitas unik, `846` variants |
| **Pemetaan Atribut** | Case ID: `concept:name` (level trace) \| Activity: `concept:name` \| Timestamp: `time:timestamp` \| Lifecycle: `lifecycle:transition` \| Resource/Group: `org:group` |
| **Aturan Urutan Event** | *Stable sort* deterministik berdasarkan `(time:timestamp, indeks_asli_XES)` tanpa membuang atau memutasi event |
| **Parameter Baseline Discovery** | **Alpha Miner:** `{"setting": "default"}` \| **Inductive Miner:** `{"noise_threshold": 0.0}` |
| **Lingkungan Eksekusi** | Python `3.13.6` \| PM4Py `2.7.23.15` \| pandas `3.1.1` \| PySide6 `6.12.0` \| Graphviz `dot` \| Windows 11 |

---

## 4. Hasil Metrik Aktual per Model pada Sepsis Cases Event Log

Hasil berikut diperoleh langsung dari pemrosesan `Sepsis Cases - Event Log.xes` penuh (`1.050` cases, `15.214` events):

| Komponen / Metrik | Alpha Miner (`default`) | Inductive Miner (`noise_threshold = 0.0`) |
| :--- | :--- | :--- |
| **Jumlah Case / Event** | `1.050` / `15.214` (Full Log) | `1.050` / `15.214` (Full Log) |
| **Struktur Petri Net** | `6` places, `16` transitions (`16` visible, `0` silent $\tau$), `34` arcs | `39` places, `50` transitions (`16` visible, `34` silent $\tau$), `116` arcs |
| **Initial → Final Marking** | `[start:1]` → `[end:1]` | `[source:1]` → `[sink:1]` |
| **Waktu Discovery Murni** | `~0,013 – 0,021 detik` *(tanpa impor & render)* | `~0,501 – 0,993 detik` *(tanpa impor & render)* |
| **Waktu Evaluasi (F11–F12)** | `~4,56 – 5,57 detik` *(seluruh 5 dimensi)* | `~49,36 detik` *(4 metrik kualitas F12; lihat catatan Woflan di bawah)* |
| **F11 · Soundness** | **`Not Sound`** | **Kendala komputasi Woflan pada Full Log** *(lihat catatan diagnostik)* |
| **Diagnostik / Catatan Soundness** | `Input is ok. \| Petri Net is a not a worflow net.` | Pada lingkungan uji tanpa solver `pulp`, `pm4py.check_soundness` (Woflan) mengalami beban *state-space explosion* yang sangat lama pada 39 places, 50 transitions, dan 34 silent transitions $\tau$ (secara konstruksi *Process Tree*, Inductive Miner menjamin *block-structured sound workflow net*, dan pada log berukuran lebih kecil mengembalikan **`Sound`**; bila gagal pada runtime, modul menampilkan **`N/A`** beserta penyebabnya). |
| **F12 · Fitness (`log_fitness`)** | **`0.2659`** *(0,00% trace fit sempurna; avg trace fitness: `0.2940`)* | **`1.0000`** *(100,00% trace fit sempurna; avg trace fitness: `1.0000`)* |
| **F12 · Precision (TBR)** | **`0.4426`** | **`0.2576`** |
| **F12 · Generalization (TBR)** | **`0.9132`** | **`0.9025`** |
| **F12 · Simplicity (Arc Degree)** | **`0.4783`** | **`0.6224`** |

---

## 5. Interpretasi Hasil Evaluasi Kedua Model (Acuan Presentasi Exercise 11.10)

1. **Correctness / Soundness (F11):**
   - **Alpha Miner (`Not Sound`):** Menghasilkan Petri net yang **bukan *workflow net*** (*"Petri Net is a not a worflow net."*). Pada alur klinis Sepsis terdapat banyak *short-loop* (pengulangan tes laboratorium seperti `CRP` dan `Leucocytes`), aktivitas opsional, serta variasi jalur keluar (`Release A–E`, `Return ER`) yang merusak relasi *footprint* langsung Alpha Miner sehingga sejumlah transisi kehilangan jalur sinkronisasi menuju `end`.
   - **Inductive Miner (Catatan Verifikasi Woflan & *Sound by Construction*):** Algoritma Inductive Miner membangun *Process Tree* berstruktur blok (*sequence, XOR, AND, loop*) yang secara teoretis **selalu menjamin workflow net yang sound** (setiap eksekusi dari `[source:1]` pasti dapat mencapai `[sink:1]` tanpa *deadlock* atau token tersisa). Pada log berukuran kecil/sintetis `pm4py.check_soundness` mengembalikan **`Sound`**, namun pada Full Sepsis Log dengan kombinasi paralelisme 16 aktivitas dan **34 transisi bisu ($\tau$)**, verifikasi *state-space* Woflan di PM4Py (terlebih tanpa solver opsional `pulp`) memerlukan komputasi ruang keadaan yang sangat berat (*state-space explosion*). Apabila pemeriksaan gagal pada runtime, modul evaluasi menampilkan **`N/A`** beserta penyebabnya tanpa menggantinya dengan angka `0`.
2. **Fitness (`0.2659` vs `1.0000`):**
   - **Alpha Miner** hanya mencapai `log_fitness = 0.2659` dengan **`0%` trace yang dapat diputar ulang secara utuh**, karena model tidak mampu merepresentasikan pengulangan aktivitas klinis dan lompatan opsional pada pasien Sepsis.
   - **Inductive Miner (`noise_threshold = 0.0`)** mencapai **`log_fitness = 1.0000` (`100%` dari 1.050 kasus cocok sempurna)** karena tanpa pemangkasan noise (`0.0`), seluruh perilaku yang tercatat di log wajib diakomodasi melalui struktur *skip* dan *redo-loop* bertanda $\tau$.
3. **Precision (`0.4426` vs `0.2576`) — Trade-off Klasik Process Discovery:**
   - **Inductive Miner** memiliki presisi lebih rendah (`0.2576`) dibanding Alpha Miner (`0.4426`). Demi menjamin *fitness* `1.0000` pada `846` variasi jalur pasien yang sangat beragam, Inductive Miner membentuk blok paralel dan *loop* yang sangat permisif (*underfitting / flower-like behavior*), sehingga mengizinkan banyak kombinasi urutan aktivitas yang sebenarnya tidak muncul di log.
4. **Generalization (`0.9132` vs `0.9025`):**
   - Kedua model menunjukkan nilai generalisasi yang sama-sama tinggi (`~0.90–0.91`), karena setiap komponen transisi dilalui cukup sering oleh ribuan *event* pada 1.050 kasus Sepsis sehingga model tidak sekadar menghafal satu jalur tunggal.
5. **Simplicity (`0.4783` vs `0.6224`):**
   - Meskipun jumlah elemen graf Inductive Miner lebih besar (`39` places, `50` transitions), metrik `pm4py.simplicity_petri_net` mengukur **rerata derajat busur (*inverse arc degree*) per simpul**. Pada Alpha Miner, beberapa *place* terhubung padat ke banyak aktivitas sekaligus (derajat busur tinggi → `0.4783`), sedangkan pada Inductive Miner setiap *place* dan transisi $\tau$ terhubung secara modular berderajat rendah (rata-rata sekitar 2 busur per simpul → nilai *simplicity* lebih tinggi: `0.6224`).

---

## 6. Cara Menjalankan Evaluasi melalui GUI & CLI

### Melalui GUI Desktop (`python main.py`)
1. Muat `data/Sepsis Cases - Event Log.xes` pada menu **`1. Dataset & Konfigurasi`**.
2. Buka menu **`7. Process Discovery & Petri Net`**, jalankan **Alpha Miner** dan **Inductive Miner**.
3. Buka menu **`8. Soundness & Kualitas Model`**, pilih model lalu klik **`Evaluasi Model Dipilih`** (atau **`Evaluasi Semua Model`**).
4. Gunakan tombol **`Ekspor Evaluasi (CSV)`** untuk menyimpan tabel hasil metrik, parameter, waktu eksekusi, diagnostik soundness, dan alasan `N/A` ke berkas CSV UTF-8-SIG.

### Melalui CLI Mandiri
```powershell
# Cetak ringkasan hasil metrik & interpretasi di terminal
.\.venv\Scripts\python.exe -m src.model_evaluation "data/Sepsis Cases - Event Log.xes"

# Cetak hasil terstruktur dalam format JSON
.\.venv\Scripts\python.exe -m src.model_evaluation "data/Sepsis Cases - Event Log.xes" --json
```

# Dokumentasi Modul Inductive Miner (Anggota 3 — Fitur F09b)

Dokumen ini menjelaskan implementasi, kontrak antarmuka, cara integrasi dengan GUI dan modul lain, hasil pengujian nyata pada **Sepsis Cases Event Log**, serta panduan penjelasan struktur *Petri net* beserta *initial/final marking* untuk fitur **F09b — Process Discovery menggunakan Inductive Miner**.

- **Modul utama:** `src/inductive_miner.py`
- **Unit test:** `tests/test_inductive_miner.py`
- **Kontrak seragam yang digunakan:** `DiscoveryResult` & `create_discovery_result` pada `src/contracts.py`
- **Exception standar yang digunakan:** `DiscoveryError` dari `src/alpha_miner.py`

---

## 1. Metode & Prinsip Kerja Inductive Miner

Modul `src/inductive_miner.py` menjalankan algoritma **Inductive Miner** resmi dari library **PM4Py**:

```python
net, im, fm = pm4py.discover_petri_net_inductive(
    event_log,
    noise_threshold=0.0,
)
```

### Karakteristik & Aturan Eksperimen
1. **Parameter Baseline Wajib (`noise_threshold = 0.0`):**
   - Nilai default `DEFAULT_NOISE_THRESHOLD = 0.0` digunakan sebagai *baseline* wajib Tahap 2 agar seluruh *trace* pada event log diperhitungkan tanpa *filtering* noise terlebih dahulu.
   - Nilai `noise_threshold` divalidasi ketat harus bertipe angka (`int` atau `float`, bukan `bool`, `NaN`, atau `Inf`) pada rentang `[0.0, 1.0]`.
2. **Konsistensi Data & Non-Mutasi bersama Alpha Miner (Anggota 2):**
   - Fungsi `run_inductive_miner(event_log, noise_threshold=0.0)` menerima objek `EventLog` aktif yang **sama persis** dengan `run_alpha_miner(event_log)`.
   - Modul **tidak mengubah urutan event, tidak memfilter trace, dan tidak memutasi atribut** pada `event_log` masukan. Hal ini diverifikasi melalui *unit test* snapshot sebelum dan sesudah pemanggilan berurutan Alpha Miner dan Inductive Miner.
3. **Pengukuran Waktu Murni Discovery (`discovery_seconds`):**
   - Waktu eksekusi diukur menggunakan `time.perf_counter()` **hanya** mengapit pemanggilan `pm4py.discover_petri_net_inductive(...)`.
   - Waktu pembacaan berkas `.xes` (`load_xes`) dan waktu pembuatan diagram visualisasi Petri net (Graphviz/PNG/SVG) **tidak termasuk** dalam `discovery_seconds`.

---

## 2. Kontrak Keluaran (`DiscoveryResult`) & Serah-Terima ke Anggota 4 dan 5

`run_inductive_miner` mengembalikan dictionary bertipe `DiscoveryResult` melalui `create_discovery_result(...)` dari `src/contracts.py` dengan struktur kunci yang **100% identik** dengan `run_alpha_miner`:

| Kunci | Tipe | Nilai pada Inductive Miner | Kegunaan Hilir |
| :--- | :--- | :--- | :--- |
| `algorithm` | `str` | `"Inductive Miner"` | Label pemisah tegas terhadap `"Alpha Miner"` di UI, visualisasi (Anggota 4), dan tabel evaluasi (Anggota 5). |
| `parameters` | `dict[str, Any]` | `{"noise_threshold": 0.0}` | Dokumentasi parameter eksperimen pada panel metadata & laporan evaluasi. |
| `net` | `PetriNet` | Objek Petri net PM4Py | Input langsung untuk visualisasi Petri net (Anggota 4) dan uji *soundness/fitness/precision* (Anggota 5). |
| `im` | `Marking` | *Initial marking* (contoh: `[source:1]`) | Penanda token awal saat rendering & replay evaluasi. |
| `fm` | `Marking` | *Final marking* (contoh: `[sink:1]`) | Penanda token akhir saat rendering & replay evaluasi. |
| `num_cases` | `int` | Jumlah *trace/case* pada log aktif | Verifikasi paritas dataset antar algoritma (`1.050` pada Sepsis Log). |
| `num_events` | `int` | Jumlah total *event* pada log aktif | Verifikasi paritas dataset antar algoritma (`15.214` pada Sepsis Log). |
| `pm4py_version` | `str` | Versi PM4Py aktif (mis. `"2.7.23.15"`) | Reproduksibilitas eksperimen. |
| `discovery_seconds` | `float` | Durasi murni *discovery* (detik) | Perbandingan performa eksekusi antar algoritma. |

### Pemisahan Label Algoritma untuk Anggota 4 & 5
- Hasil Alpha Miner selalu berlabel `result["algorithm"] == "Alpha Miner"` dengan `result["parameters"] == {"setting": "default"}`.
- Hasil Inductive Miner selalu berlabel `result["algorithm"] == "Inductive Miner"` dengan `result["parameters"] == {"noise_threshold": 0.0}`.
- Dengan demikian, `PetriNetVisualizerWidget` (Anggota 4) dan modul evaluasi *soundness, token-based replay fitness, alignment fitness, precision, generalization, simplicity* (Anggota 5) dapat menerima hasil dari kedua algoritma secara bergantian ataupun berdampingan tanpa risiko tertukar.

---

## 3. Panduan Integrasi GUI & Penggunaan Mandiri

### 3.1 Pemanggilan Langsung (Sinkron / Backend)

```python
from src.data_loader import load_xes
from src.inductive_miner import (
    DiscoveryError,
    run_inductive_miner,
    summarize_petri_net,
)

loaded = load_xes("data/Sepsis Cases - Event Log.xes")
result = run_inductive_miner(loaded["event_log"], noise_threshold=0.0)
summary = summarize_petri_net(result["net"], result["im"], result["fm"])

print(result["algorithm"], result["parameters"], result["discovery_seconds"])
print(summary["initial_marking_str"], "->", summary["final_marking_str"])
```

### 3.2 Pemanggilan Asinkron di GUI PySide6 (`InductiveMinerWorker`)

Agar antarmuka desktop tidak membeku (*freeze*) saat discovery berjalan pada log berukuran besar, gunakan `InductiveMinerWorker(QThread)` yang memiliki pola sinyal identik dengan `AlphaMinerWorker`:

```python
from src.inductive_miner import InductiveMinerWorker

def on_run_inductive_clicked(self) -> None:
    self._inductive_worker = InductiveMinerWorker(
        event_log=self._event_log,
        noise_threshold=0.0,
        parent=self,
    )
    self._inductive_worker.status_changed.connect(self.statusBar().showMessage)
    self._inductive_worker.succeeded.connect(self._on_inductive_succeeded)
    self._inductive_worker.failed.connect(self._on_discovery_failed)
    self._inductive_worker.start()

def _on_inductive_succeeded(self, result: dict) -> None:
    # Simpan terpisah berdasarkan kunci label algoritma
    self._discovery_results["Inductive Miner"] = result
    # Serahkan ke widget visualisasi Anggota 4:
    # self.visualizer.display_discovery_result(result)
```

### 3.3 Eksekusi CLI Mandiri

Modul menyediakan antarmuka baris perintah untuk menguji langsung file `.xes` (mendukung `.xes` XML biasa maupun `.xes` terkompresi GZIP) dan mencetak metadata eksperimen:

```powershell
# Format tabel ringkas
.\.venv\Scripts\python.exe -m src.inductive_miner "data/Sepsis Cases - Event Log.xes"

# Format JSON (memudahkan pencatatan laporan / otomasi)
.\.venv\Scripts\python.exe -m src.inductive_miner "data/Sepsis Cases - Event Log.xes" --json
```

---

## 4. Hasil Eksperimen Nyata pada Sepsis Cases Event Log

Pengujian nyata dijalankan langsung menggunakan objek `event_log` yang sama persis dari `data/Sepsis Cases - Event Log.xes` (Exercise 11.10 FBPM) pada lingkungan Python `3.13.6` dan `pm4py == 2.7.23.15`.

### 4.1 Rekap Metadata & Perbandingan Langsung dengan Alpha Miner

| Metrik Eksperimen | Alpha Miner (Anggota 2) | Inductive Miner (Anggota 3) |
| :--- | :--- | :--- |
| **Berkas Dataset** | `Sepsis Cases - Event Log.xes` | `Sepsis Cases - Event Log.xes` |
| **Label `algorithm`** | `"Alpha Miner"` | `"Inductive Miner"` |
| **Parameter (`parameters`)** | `{"setting": "default"}` | `{"noise_threshold": 0.0}` |
| **Versi PM4Py** | `2.7.23.15` | `2.7.23.15` |
| **Jumlah Case (`num_cases`)** | `1.050` | `1.050` |
| **Jumlah Event (`num_events`)** | `15.214` | `15.214` |
| **Waktu Discovery Murni (`discovery_seconds`)** | `~0,041 detik` | `~0,80 – 1,13 detik` *(bervariasi tergantung beban CPU, tanpa impor & render)* |
| **Jumlah Places** | `6` | `39` |
| **Total Transitions** | `16` | `50` |
| **Visible Transitions (Aktivitas Nyata)** | `16` | `16` |
| **Silent Transitions ($\tau$)** | `0` | `34` |
| **Jumlah Arcs** | `34` | `116` |
| **Initial Marking (`im`)** | `[start:1]` (`{"start": 1}`) | `[source:1]` (`{"source": 1}`) |
| **Final Marking (`fm`)** | `[end:1]` (`{"end": 1}`) | `[sink:1]` (`{"sink": 1}`) |

### 4.2 Daftar 16 Aktivitas (*Visible Transitions*) pada Sepsis Log

Kedua algoritma mengenali 16 aktivitas unik yang sama persis dari Sepsis Cases Event Log:
1. `Admission IC`
2. `Admission NC`
3. `CRP`
4. `ER Registration`
5. `ER Sepsis Triage`
6. `ER Triage`
7. `IV Antibiotics`
8. `IV Liquid`
9. `LacticAcid`
10. `Leucocytes`
11. `Release A`
12. `Release B`
13. `Release C`
14. `Release D`
15. `Release E`
16. `Return ER`

---

## 5. Penanganan Error & Ringkasan Pengujian Otomatis

### 5.1 Daftar Kondisi Error yang Ditangani (`DiscoveryError`)
- `event_log is None` → `"Event log belum dimuat."`
- Objek tidak memiliki `len(...)` → `"Format event log tidak valid untuk Inductive Miner: ..."`
- `num_cases == 0` → `"Event log kosong: tidak ada case untuk di-discovery."`
- `num_events == 0` → `"Event log tidak memiliki event."`
- Event tanpa atribut `concept:name` atau hanya spasi → `"Terdapat N event tanpa atribut aktivitas 'concept:name'."`
- `noise_threshold` berupa `bool`, non-numerik (`str`), `NaN`, `Inf`, `< 0.0`, atau `> 1.0` → `"Parameter noise_threshold ..."`
- Exception internal dari PM4Py → `"Inductive Miner gagal dijalankan: ..."`

### 5.2 Hasil Pengujian `pytest` (`tests/test_inductive_miner.py`)

Perintah pengujian yang dijalankan:
```powershell
.\.venv\Scripts\python.exe -m pytest -v -p no:faulthandler tests/test_inductive_miner.py
.\.venv\Scripts\python.exe -m pytest -v -p no:faulthandler
```

| Kelompok Uji | Jumlah Kasus | Cakupan Verifikasi | Status |
| :--- | :---: | :--- | :---: |
| Kontrak `DiscoveryResult` & Petri Net | 1 | Kelengkapan 9 kunci kontrak, label `"Inductive Miner"`, `noise_threshold == 0.0`, validitas `net/im/fm`, dan `discovery_seconds >= 0.0`. | **PASSED** |
| Konsistensi & Non-Mutasi dengan Alpha Miner | 1 | Snapshot `event_log` identik sebelum/sesudah menjalankan Alpha Miner & Inductive Miner, paritas `num_cases`/`num_events`, pemisahan label. | **PASSED** |
| Struktur Loop/Opsional & `summarize_petri_net` | 1 | Deteksi *silent transitions* ($\tau \ge 1$), jumlah *visible transitions*, *places*, *arcs*, serta format *initial/final marking*. | **PASSED** |
| Error Handling & Validasi `noise_threshold` | 7 | `None`, log kosong, trace 0 event, aktivitas kosong, 5 nilai `noise_threshold` ilegal (`-0.1`, `1.01`, `nan`, `"0.0"`, `True`), serta *mock* exception PM4Py. | **PASSED** |
| Background Worker GUI (`InductiveMinerWorker`) | 1 | Verifikasi sinyal `succeeded` & `failed` di lingkungan PySide6 *offscreen*. | **PASSED** |
| **Total Unit Test Anggota 3** | **11** | **11/11 lulus** | **PASSED** |
| **Regresi Seluruh Proyek** | **77** | **77/77 lulus tanpa regresi pada modul Tahap 1 & Anggota 1–2** | **PASSED** |

---

## 6. Panduan Penjelasan Struktur Petri Net & Marking (Referensi Presentasi Anggota 3)

Bagian ini disusun sebagai acuan penjelasan struktur model hasil **Inductive Miner (`noise_threshold = 0.0`)** pada **Sepsis Cases Event Log**:

1. **Mengapa Petri Net Inductive Miner Memiliki Lebih Banyak Place (39) dan Silent Transition (34) dibanding Alpha Miner (6 Place, 0 Silent)?**
   - Inductive Miner bekerja secara *divide-and-conquer* dengan mencari potongan (*cut*) pada *Directly-Follows Graph* untuk membangun **Process Tree** berstruktur blok (*sequence*, *exclusive choice / XOR*, *parallel / AND*, dan *redo-loop*), lalu menerjemahkannya ke **Workflow Petri Net**.
   - Pada proses klinis nyata seperti **Sepsis Cases**, banyak aktivitas bersifat **opsional** (misalnya tidak semua pasien masuk ICU `Admission IC` atau kembali ke IGD `Return ER`) dan **berulang** (*loop*, misalnya pemeriksaan laboratorium `CRP` dan `Leucocytes` yang bisa dilakukan berkali-kali).
   - Setiap jalur *skip* (melewati aktivitas opsional), percabangan XOR/AND, dan lompatan *loop-back* direpresentasikan di Petri net sebagai **silent transition ($\tau$)** (digambar sebagai kotak hitam tanpa teks). Total terdapat **16 transisi tampak (*visible*)** sesuai 16 aktivitas log dan **34 transisi bisu ($\tau$)** sebagai pengendali aliran kontrol.
2. **Makna Initial Marking `[source:1]`:**
   - Menandakan awal eksekusi sebuah kasus pasien sepsis: terdapat tepat **1 token** pada *place* awal bernama `source` (dan 0 token di seluruh *place* lain).
   - Token dari `source` memicu jalur awal masuk ke aktivitas klinis pertama (seperti `ER Registration`) atau struktur gerbang pembuka model.
3. **Makna Final Marking `[sink:1]`:**
   - Menandakan kondisi penyelesaian proses yang sah: seluruh eksekusi kasus berakhir dengan tepat **1 token** pada *place* akhir bernama `sink` dan **tidak ada token tersisa** di *place* internal mana pun.
4. **Kelebihan Struktural yang Akan Diuji Anggota 5:**
   - Karena dibangun dari *Process Tree* yang terstruktur blok (*block-structured*), Petri net hasil Inductive Miner dengan `noise_threshold = 0.0` secara teoretis dirancang agar **sound** (bebas *deadlock* dan selalu dapat mencapai `[sink:1]` dengan bersih) serta mampu memutar ulang seluruh perilaku log (*fitness* tinggi), dengan *trade-off* model menjadi lebih permisif (*flower/loop* lokal) ketika variasi jalur pasien sangat beragam. Evaluasi kuantitatif (*soundness*, *fitness*, *precision*, *generalization*, dan *simplicity*) akan diukur lebih lanjut oleh modul evaluasi **Anggota 5**.

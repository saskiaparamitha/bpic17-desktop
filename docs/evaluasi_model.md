# Dokumentasi Evaluasi Soundness & Kualitas Model (Anggota 5 — Fitur F11 & F12)

Dokumen ini menjelaskan modul evaluasi *soundness* dan empat dimensi kualitas model Petri net untuk **Proyek Tahap 2 (Studi Kasus: Sepsis Cases Event Log)**.

- **Modul utama:** `src/model_evaluation.py`
- **Kontrak hasil:** `MetricOutcome` & `ModelEvaluationResult` di `src/contracts.py`
- **Background worker:** `ModelEvaluationWorker` di `src/workers.py`
- **Integrasi GUI:** Halaman **`8. Soundness & Kualitas Model`** di `src/main_window.py`
- **Pengujian otomatis:** `tests/test_model_evaluation.py` & `tests/test_gui.py`

---

## 1. Sumber Data & Kontrak Integrasi

Modul evaluasi **tidak pernah menjalankan ulang *process discovery***. Seluruh evaluasi menerima:
1. Objek `DiscoveryResult` (`net`, `im`, `fm`, `algorithm`, `parameters`, `num_cases`, `num_events`, `pm4py_version`, `discovery_seconds`, `is_subset`, `subset_note`) dari **Alpha Miner** (Anggota 2) maupun **Inductive Miner** (Anggota 3).
2. Objek `event_log` aktif yang **sama persis** dengan saat *discovery* dijalankan (dari `prepare_event_log` / `MainWindow.get_active_event_log()`).

---

## 2. Pemetaan Fungsi PM4Py & Penanganan `N/A`

| Fitur | Dimensi | Pemanggilan PM4Py | Nilai & Penanganan Kegagalan |
| :--- | :--- | :--- | :--- |
| **F11** | Soundness | `pm4py.check_soundness(net, im, fm)` | Mengekstrak nilai Boolean dari tuple `(is_sound, diagnostics)` → `"Sound"` / `"Not Sound"` + daftar `diagnostic_messages` (bukan menganggap tuple sebagai `True`). Bila gagal atau marking tidak lengkap → **`N/A`** + alasan. |
| **F12** | Fitness | `pm4py.fitness_token_based_replay(log, net, im, fm)` | Mengambil `log_fitness` (beserta `perc_fit_traces` dan `average_trace_fitness` pada panel detail). Bila gagal → **`N/A`** + alasan. |
| **F12** | Precision | `pm4py.precision_token_based_replay(log, net, im, fm)` | Nilai float *token-based replay precision*. Bila gagal → **`N/A`** + alasan. |
| **F12** | Generalization | `pm4py.generalization_tbr(log, net, im, fm)` | Nilai float *token-based replay generalization*. Bila gagal → **`N/A`** + alasan. |
| **F12** | Simplicity | `pm4py.simplicity_petri_net(net, im, fm)` | Nilai float *simplicity* (`arc_degree`). Bila gagal → **`N/A`** + alasan. |

Setiap dimensi dijalankan dalam blok `try/except` terpisah sehingga kegagalan pada satu metrik (misalnya `check_soundness` atau `precision` pada model Alpha Miner) tetap membiarkan metrik lain dihitung, dan nilai yang gagal ditampilkan sebagai **`N/A`** beserta alasan kegagalan (**tidak pernah diganti `0`**).

---

## 3. Fitur di Halaman GUI `8. Soundness & Kualitas Model`

1. **Pemilihan & Evaluasi:**
   - **Evaluasi Model Dipilih** — mengevaluasi model yang dipilih di dropdown (`Alpha Miner` atau `Inductive Miner`).
   - **Evaluasi Semua Model** — mengevaluasi seluruh model *discovery* yang tersedia untuk perbandingan langsung.
   - **Reset Evaluasi** & **Ekspor Evaluasi (CSV)** — menyimpan tabel perbandingan metrik, parameter, versi PM4Py, waktu discovery/evaluasi, diagnostik soundness, dan alasan `N/A` ke CSV UTF-8-SIG.
2. **Kartu KPI & Tabel Perbandingan:** Menampilkan status *Soundness* serta nilai *Fitness*, *Precision*, *Generalization*, dan *Simplicity*, lengkap dengan metadata (`algorithm`, `parameters`, `num_cases`, `num_events`, status Full Log/Subset, versi PM4Py, `discovery_seconds`, dan `evaluation_seconds`).
3. **Panel Diagnostik & Interpretasi:** Menampilkan ringkasan struktur Petri net (places, visible/silent transitions, arcs, IM/FM), `diagnostic_messages` dari soundness, alasan `N/A`, serta catatan perbandingan objektif antarmodel.
4. **Pembersihan State Otomatis:** Hasil evaluasi otomatis dibersihkan saat pengguna memuat berkas XES baru, mengubah konfigurasi preprocessing/subset, menerapkan/me-reset filter, atau mereset hasil discovery.

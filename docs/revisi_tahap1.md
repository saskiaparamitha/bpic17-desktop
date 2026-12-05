# Catatan Revisi Tahap 1 & Transformasi *General-Purpose* (Anggota 1 — F08)

**Branch Kerja:** `rev/ui-disco-general-purpose`  
**Tanggal Revisi:** 5 Desember 2026  
**Penanggung Jawab Fondasi & Integrasi:** Anggota 1 (F08)

---

## 1. Masukan Diskusi Kelas & Arahan Dosen

Berdasarkan evaluasi hasil Tahap 1 pada diskusi kelas, dosen menyampaikan arahan perbaikan utama sebelum masuk ke fitur *process discovery* Tahap 2:
1. **Tidak boleh memisahkan menu/tab berdasarkan nomor latihan buku (`Exercise 11.7`, `11.15 & 11.18`, `11.22`).**
2. **Aplikasi desktop wajib bersifat *general-purpose* seperti referensi aplikasi Fluxicon Disco**—memiliki menu fungsional umum (termasuk menu *Filter* sesuai kebutuhan) yang dapat dipakai pada sembarang *event log* XES (BPIC17, Sepsis Cases, maupun dataset XES lainnya) tanpa menanamkan nama berkas atau nama aktivitas secara *hard-coded*.
3. **Seluruh kemampuan menjawab soal buku FBPM (Bab 11) pada BPIC17 harus tetap berfungsi dengan akurat.**

---

## 2. Cara Menjawab Soal Buku FBPM Melalui Menu *General-Purpose*

Tanpa satu pun tab bernama *"Exercise"*, seluruh pertanyaan Bab 11 FBPM pada `BPI Challenge 2017.xes` tetap terjawab penuh menggunakan kombinasi menu **`3. Statistics`**, **`4. Cases & Variants`**, dan **`5. Filter Log`**:

| Soal FBPM | Cara Mengatur di Aplikasi (General-Purpose) | Hasil Uji Ulang BPIC17 | Kunci `BPIC-2017.pdf` |
| :--- | :--- | :--- | :--- |
| **11.7 A & B** | Tanpa filter (*Full Log*) → buka menu `3. Statistics` | **`31.509` cases**, *mean* **`21,8996` hari** (`~21,9` hr) | `31,509 cases`, `21.9 days` |
| **11.7 C** | Menu `5. Filter Log` → *Attribute Filter* (`Mandatory / Contains`), `concept:name = O_Accepted` | **`17.228` cases**, *mean* **`18,1343` hari** (`~18,1` hr) | `17,228 cases`, `18.1 days` |
| **11.7 D** | Menu `5. Filter Log` → *Attribute Filter* (`Mandatory / Contains`), `concept:name = O_Refused` | **`3.720` cases**, *mean* **`16,8775` hari** (`~16,9` hr) | `3,720 cases`, `16.8 days` |
| **11.7 E** | Menu `5. Filter Log` → *Endpoints Filter* (`Keep`), `End Activity = O_Cancelled` | **`4.436` cases**, *mean* **`23,5104` hari** (`~23,5` hr) | `4,436 cases`, `23 days` |
| **11.15** | Menu `5. Filter Log` → *Follower & Rework Filter*, `A = B = W_Assess Potential Fraud`, `Lifecycle = complete`, `Min = 2`, `Resource = Bebas` | **`13` cases** | `13 cases` (Celonis) |
| **11.18** | Sama seperti 11.15 + ubah `Syarat Resource` → **`Same Resource`** (menolak resource kosong/`None`/`NaN`) | **`3` cases** | `3 cases` (Celonis) |
| **11.22** | Menu `5. Filter Log` → *Follower Filter*, `A = O_Cancelled`, `B = O_Accepted`, `Eventually follows` | **`902 / 31.509` cases (`2,8627%`)** + pasangan bukti di `Cases` | Persentase & denominator tampil eksplisit |

---

## 3. Bukti Pengujian F08 pada **Sepsis Cases — Event Log**

Pengujian pemuatan dan eksplorasi umum pada dataset utama Tahap 2 (`data/Sepsis Cases - Event Log.xes`):
- **Deteksi Kompresi Otomatis:** `was_compressed = True` (didekompresi otomatis tanpa error).
- **Total Cases Unik:** `1.050` cases
- **Total Events:** `15.214` events
- **Jumlah Aktivitas Unik:** `16` aktivitas
- **Jumlah Variants Unik:** `846` variants
- **Pemetaan Atribut Pelaksana:** Otomatis terdeteksi `org:group` (tampil penuh di `Statistics → Resources / Groups` dan kolom *Resource* pada `Cases & Variants`).
- **Durasi Kasus:** *Mean* = `28,4691` hari | *Median* = `5,3434` hari.
- **Process Map (DFG Performance View):** Berhasil dirender menjadi diagram SVG (`80.268` bytes) melalui deteksi otomatis `C:\Program Files\Graphviz\bin\dot.EXE`.

---

## 4. Kontrak untuk Tahap 2

Seluruh anggota Tahap 2 (Alpha Miner, Inductive Miner, Visualisasi Petri Net, serta Soundness & Evaluasi Kualitas) menerima **satu objek `EventLog` yang sama persis** dari keluaran `prepare_event_log()` (`src/preprocessing.py`) atau melalui getter publik pada `MainWindow`:

```python
prepared = window.get_prepared_log_info()
# prepared["event_log"]      -> EventLog PM4Py konsisten (urutan stabil)
# prepared["total_cases"]    -> Jumlah case aktual yang dievaluasi
# prepared["total_events"]   -> Jumlah event aktual yang dievaluasi
# prepared["is_subset"]      -> True jika pengguna mengaktifkan mode subset
# prepared["subset_note"]    -> Keterangan subset untuk dicatat pada hasil eksperimen
# prepared["environment_info"] -> Versi Python, PM4Py, pandas, PySide6, Graphviz
```
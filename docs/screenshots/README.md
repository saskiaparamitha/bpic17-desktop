# Screenshots

Folder ini disediakan untuk screenshot aplikasi.

**Status: belum ada screenshot.**

Modul GUI (PySide6) belum diimplementasikan pada repository ini, sehingga belum
ada antarmuka yang dapat diambil gambarnya. Screenshot final akan ditambahkan
setelah integrasi GUI oleh Anggota 5 selesai.

Tidak ada gambar hasil simulasi atau mockup yang disajikan sebagai tangkapan
layar aplikasi asli.

## Rencana screenshot (setelah GUI tersedia)

1. Halaman impor dataset (memuat berkas XES).
2. Overview dataset (total case, total event, rentang waktu).
3. Hasil Exercise 11.7 A–E.
4. Hasil Exercise 11.15 dan 11.18 beserta evidence.
5. Hasil Exercise 11.22 beserta pasangan `O_Cancelled` → `O_Accepted`.
6. Dialog ekspor CSV dan contoh berkas hasil ekspor.

## Screenshot hasil CLI saat ini

Sebagai bukti fungsionalitas tanpa GUI, keluaran CLI dapat direkam secara
tekstual (bukan gambar):

```bash
python -m src.analysis_1122 "data/BPI Challenge 2017.xes"
```

Contoh keluaran pada log sintetis 3 case (2 case lolos, 3 pasangan):

```
File: demo.xes | Total case: 3

[11.22] Case dengan minimal satu event 'O_Cancelled' yang eventually diikuti
event 'O_Accepted' pada posisi trace yang lebih akhir (i < j, event penyela
diperbolehkan; satu case dihitung satu kali).
case_count = 2 dari 3 case (66.6667%)
total pasangan pembukti: 3
  A: 1 pasangan, posisi cancelled=[1], accepted=[3]
  D: 2 pasangan, posisi cancelled=[1, 3], accepted=[2, 4]
```

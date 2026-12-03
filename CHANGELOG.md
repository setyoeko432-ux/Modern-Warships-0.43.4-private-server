# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Server-side Rank & Statistics System (`src/local/mw0434/OfflineBootstrap.java`)**:
  - Menambahkan kalkulasi otomatis `Rank` dan `Level` dari tabel `ranking` pada `title-data.json` (`computeRankForExp`, `nextRankThreshold`, `syncPlayerRankAndStats`).
  - Menyinkronkan `Experiences`, `Rank`, `Level`, `Battles`, dan `Victories` (serta `Damage` dan `Destroyed` bila tersedia) ke `player.data` dan `player.statistics` saat startup, pembuatan akun, `OfflineBattleReward`, `UpdateUserData`, `UpdatePlayerStatistics`, dan `GetPlayerStatistics`.
  - Mencatat riwayat kenaikan rank ke array `rankHistory` di `players.json` serta file log `rank-history.log`.
  - Menambahkan endpoint `/Client/GetRankStatus` untuk membaca status dan riwayat rank pemain secara langsung.

### Changed
- **Offline Battle EXP (`src/local/mw0434/OfflineBootstrap.java`)**: Menaikkan default EXP `OfflineBattleReward` dari `2.500` menjadi `15.000` agar progresi rank lebih terasa.
- **Class-Based Ship Maneuverability Rebalance (`patch_offline_shop.py`, `offline_data/title-data.json`)**: Meningkatkan `turningFactor`, `turningTorqueFactor`, dan `accelerationFactor` untuk 17 kapal yang berada di bawah rata-rata kelasnya:
  - Corvette (C0): `GradSviyajinsk`, `Sovetsk`, `Type056`
  - Frigate (C1): `Type054`, `YaroslavMudryi`
  - Destroyer (C2): `AdmiralPanteleev`, `ArleighBurke`, `Ashigara`, `Chennai`, `Gravely`, `Type052D`
  - Cruiser (C3): `PyotrVelikiy`, `Varyag`
  - Aircraft Carrier (C5): `Shandong`, `Cavour`
  - Submarine (C6): `Project941Bis`, `DmitryDonskoy`
- **Cross-Platform Build Scripts (`patch_offline_shop.py`, `repack_and_sign.py`)**:
  - `patch_offline_shop.py` otomatis memakai `offline_data/` jika `extracted/assets/offline` belum ada dan melewati `players.json` bila tidak ditemukan.
  - `repack_and_sign.py` mengganti path Windows hardcoded dengan deteksi otomatis `JAVA_HOME`, `ANDROID_HOME`/`ANDROID_SDK_ROOT`, `zipalign`, `apksigner`, `MW_KEYSTORE`/`~/.android/debug.keystore`, `os.pathsep`, serta validasi folder `extracted/`.

### Fixed
- **Java Backend (`src/local/mw0434/OfflineBootstrap.java`)**:
  - Menambahkan fallback `new JSONObject()` jika `offline/players.json` tidak ada di aset APK untuk mencegah crash `FileNotFoundException` saat pertama kali dijalankan.
  - Menambahkan validasi panjang `requestLine` pada HTTP parser `serve()` untuk mencegah `ArrayIndexOutOfBoundsException`.
  - Memperbaiki `ConsumeItem` agar tidak menghapus item yang tidak memiliki field `RemainingUses`.
  - Memperbaiki progresi upgrade senjata (`createInventoryItem` dimulai dari `"0"` dan `maxItems` hanya menginisialisasi key `Upgrade_*` yang belum ada tanpa menimpa progres lama).
- **Native ARM64 Hooks (`src/native/mwlocal0434.cpp`)**:
  - Menggunakan `sysconf(_SC_PAGESIZE)` agar kompatibel dengan perangkat Android ber-page size 4 KB maupun 16 KB.
  - Memulihkan izin asli halaman memori dari `/proc/self/maps` setelah `mprotect`.
  - Menerapkan alokasi trampoline sesuai W^X (`PROT_READ | PROT_WRITE` lalu `PROT_READ | PROT_EXEC`).
  - Menambahkan log peringatan (`LOGE`) jika terdeteksi instruksi ARM64 *PC-relative* pada 16 byte pertama fungsi target.
  - Menambahkan `MSG_NOSIGNAL` pada `send()` untuk mencegah `SIGPIPE`.

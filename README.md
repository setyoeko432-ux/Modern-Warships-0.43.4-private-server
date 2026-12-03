# Modern Warships v0.43.4 Private Server (Offline)

Embedded local PlayFab/CloudScript server, IL2CPP native hooks, and game balance patches for **Modern Warships v0.43.4** (`arm64-v8a`).

## Components

- **`src/local/mw0434/OfflineBootstrap.java`** — Local HTTP server (`127.0.0.1:18080`) implementing PlayFab Client & CloudScript endpoints (`LoginWith*`, `GetTitleData`, `GetCatalogItems`, `GetStoreItems`, `PurchaseItem`, `BuyShipUpdated`, `SellItemUpdated`, `UpgradeItemUpdated`, `ChangePlayerShipItem`, `UpdatePlayerStatistics`, `OfflineBattleReward`, etc.).
- **`src/native/mwlocal0434.cpp`** — JNI + IL2CPP native library (`libmwlocal0434.so`) that:
  - Redirects `PlayFabSettings.LocalApiServer` to `http://127.0.0.1:18080`.
  - Patches `UIShipCustomization.GenerateEquipmentItems` (`0x139d660`) to allow equipping any armament class in any ship slot.
  - Hooks `UIEndRoundPanel.OnSetup` (`0x1325224`) & `BackendManager.GetPlayerData` (`0x12edadc`) to grant automatic offline battle rewards (`+250,000 SF`, `+150 HD`, `+2,500 EXP`) and refresh client UI data.
- **`patch_offline_shop.py`** — Patches `title-data.json`, `catalog.json`, and `player-seed.json` (currency visibility `SF`/`HD`, drop rates, ship HP/speed/maneuverability, aircraft, missiles, AA, cannons, grenade launchers).
- **`repack_and_sign.py`** — Repacks, zipaligns (`ZIP_STORED` for `.so` & `resources.arsc`), and signs the patched APK.
- **`offline_data/`** — Snapshot of the patched `catalog.json`, `player-seed.json`, and `title-data.json`.

## Build Notes

1. **Java (`classes2.dex`)**: Compile `src/local/mw0434/OfflineBootstrap.java` with `javac --release 8` against `android.jar` and convert with `d8 --min-api 21`.
2. **Native (`libmwlocal0434.so`)**: Compile `src/native/mwlocal0434.cpp` with Android NDK `aarch64-linux-android21-clang++ -shared -fPIC -O2 -std=c++17 -static-libstdc++ -llog -ldl`.
3. **APK**: Run `python repack_and_sign.py` after placing `extracted/` assets and OBB/APK files locally.

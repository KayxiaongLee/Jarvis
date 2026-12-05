# Buddy's body: firmware for the XIAO ESP32-S3 Sense

The XIAO runs [XiaoZhi](https://github.com/78/xiaozhi-esp32) 2.6.0 (MIT licence) with our own
board definition. The XIAO shows Buddy's face on the round display and hears you through the
Sense board's microphone. The laptop does the thinking, through Buddy's bridge
([../buddy/bridge.py](../buddy/bridge.py)), not XiaoZhi's cloud service.

| Folder or file | What it is |
|---|---|
| `buddy-xiao-s3-sense/` | Our board: pins, display, microphone, camera, button, LED. Kept in git |
| `buddy.sdkconfig` | Our firmware settings: board, English, the laptop's address, wake word |
| `install_board.py` | Copies the board into the XiaoZhi source and registers it |
| `build.ps1` | Builds (and flashes) the firmware |
| `xiaozhi-esp32/` | XiaoZhi's source, cloned separately (not in our git) |
| `display_test/` | The first display test (Arduino), kept for reference |

## One-time setup

1. **ESP-IDF 6.1.** XiaoZhi 2.6.0 needs ESP-IDF 6.0.1 or later, and recommends the
   `release/v6.1` branch. It's installed in `~\esp\esp-idf`, with its tools in
   `~\.espressif`, about 3 GB in all. Installed with:
   ```powershell
   git clone -b release/v6.1 --depth 1 --recursive --shallow-submodules https://github.com/espressif/esp-idf.git ~\esp\esp-idf
   ```
   then `install.ps1 esp32s3`, run with Python 3.11 first on PATH and
   `IDF_GITHUB_ASSETS=dl.espressif.cn/github_assets` (Espressif's China mirror).
2. **XiaoZhi's source**, from the project folder:
   ```powershell
   git clone -b v2.6.0 --depth 1 https://github.com/78/xiaozhi-esp32.git firmware\xiaozhi-esp32
   ```

## Build and flash

```powershell
powershell -ExecutionPolicy Bypass -File firmware\build.ps1 -Port COM11
```

Leave out `-Port` to build without flashing. Add `-Clean` after changing `buddy.sdkconfig`. The
XIAO was on COM11 for the display test; Device Manager shows the port if it changes.

## First start: Wi-Fi

1. With no Wi-Fi saved, the XIAO starts its own hotspot and shows its name on the screen.
2. Join that hotspot from your phone. A setup page opens; if it doesn't, the screen shows its address.
3. Pick your Wi-Fi and enter the password. The XIAO only works on **2.4 GHz** Wi-Fi, and must
   be on the same network as the laptop.
4. Optional: the setup page's advanced settings include the OTA URL. That's where the XIAO asks
   for Buddy. It's built in as `http://192.168.137.1:8765/xiaozhi/ota/`; change it there if the
   laptop's address changes.

To redo Wi-Fi later, press the BOOT button while the XIAO is starting.

## Talking to it

1. Start Buddy's bridge on the laptop: `uv run python -m buddy --xiao`. The first time, Windows
   Firewall asks whether Python may accept connections: allow it on **private** networks.
2. Press the XIAO's BOOT button (or, once added, say "Hey Buddy") and speak.
3. Until the amplifier and speaker arrive (Phase 6), Buddy answers through the laptop speakers.

`bench/fake_xiao.py` pretends to be the XIAO, to test the bridge without hardware.

## Pins

See the pin plan in [../docs/PLAN.md](../docs/PLAN.md). The camera pins come from Espressif's
`CAMERA_MODEL_XIAO_ESP32S3` map. The speaker pins (D5, D6, D7) are already set for the MAX98357A.

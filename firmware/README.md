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
2. **XiaoZhi's source**, cloned outside the project (not in our git):
   ```powershell
   git clone -b v2.6.0 --depth 1 https://github.com/78/xiaozhi-esp32.git ~\esp\xiaozhi-esp32
   ```
   It must be in a folder **without spaces**: from "Desktop Bot" the final link step failed
   ("cannot find Bot/firmware/..."), because one audio library passes its path unquoted.
3. **Windows Defender exclusion.** Without it, Defender used about half the CPU scanning every
   compiler file and the build crawled. Kaylum ran, in an administrator PowerShell:
   ```powershell
   Add-MpPreference -ExclusionPath "~\esp","~\.espressif","firmware\xiaozhi-esp32"
   ```
   (The third folder is no longer used.) Undo with `Remove-MpPreference` and the same paths.
   The first full build took about 20 minutes, and the libraries download about 760 MB.

## Build and flash

```powershell
powershell -ExecutionPolicy Bypass -File firmware\build.ps1 -Port COM11
```

Leave out `-Port` to build without flashing. Add `-Clean` after changing `buddy.sdkconfig`. The
XIAO was on COM11 for the display test; Device Manager shows the port if it changes.

## First start: Wi-Fi

**Use Kaylum's phone hotspot (2.4 GHz) for both the laptop and the XIAO.**
The campus Wi-Fi doesn't let devices reach each other: the XIAO couldn't reach
the laptop there.

1. With no Wi-Fi saved, the XIAO starts its own hotspot (Xiaozhi-XXXX) and shows it on screen.
   To redo Wi-Fi later, replug the XIAO and tap BOOT while it's starting.
2. Join that hotspot from the laptop and open http://192.168.4.1.
3. **Advanced** tab first: set the OTA URL to the address the bridge prints at start-up, for
   example `http://192.168.137.1:8765/xiaozhi/ota/`, and save.
4. **Wi-Fi Config** tab: choose the hotspot, enter its password, then click Connect. The XIAO
   restarts and shows the time and a face. Reconnect the laptop to the hotspot.

If the XIAO can see the hotspot but "could not connect", **check its antenna is clicked on**
and keep the phone close. If it still fails, set the phone hotspot's security to WPA2-Personal.

The built-in OTA URL in `buddy.sdkconfig` is an old campus address. The bridge always tells the
XIAO to connect back on whatever address it reached the laptop on, so only the OTA URL itself
needs updating if the laptop's address on the hotspot changes.

## Talking to it

1. Start Buddy's bridge on the laptop: `uv run python -m buddy --xiao --no-face`. Closing the
   face window stops Buddy, and the XIAO is the face now. Windows treats the hotspot as a
   Public network; Python is already allowed through the firewall there.
2. Press the XIAO's BOOT button (or, once added, say "Hey Buddy") and speak.
3. Until the amplifier and speaker arrive (Phase 6), Buddy answers through the laptop speakers.
   Follow-ups work for 8 s after each reply, as on the laptop.

**First live test, 5 Dec 2026: it worked.** Speech through the XIAO's microphone was transcribed
accurately, follow-ups worked, and the first sound came 5.4-6.5 s after Kaylum stopped speaking.
For now the screen shows XiaoZhi's emoji faces, not Buddy's own eyes.

`bench/fake_xiao.py` pretends to be the XIAO, to test the bridge without hardware.

## Pins

See the pin plan in [../docs/PLAN.md](../docs/PLAN.md). The camera pins come from Espressif's
`CAMERA_MODEL_XIAO_ESP32S3` map. The speaker pins (D5, D6, D7) are already set for the MAX98357A.

# Jarvis's body: firmware for the XIAO ESP32-S3 Sense

The XIAO runs [XiaoZhi](https://github.com/78/xiaozhi-esp32) 2.6.0 (MIT licence) with our own
board definition. The XIAO shows Jarvis's face on the round display and hears you through the
Sense board's microphone. The laptop does the thinking, through Jarvis's bridge
([../jarvis/bridge.py](../jarvis/bridge.py)), not XiaoZhi's cloud service.

| Folder or file | What it is |
|---|---|
| `jarvis-xiao-s3-sense/` | Our board: pins, display, microphone, camera, button, LED. Kept in git |
| `jarvis.sdkconfig` | Our firmware settings: board, English, the laptop's address, wake word |
| `install_board.py` | Copies the board into the XiaoZhi source and registers it |
| `build.ps1` | Builds (and flashes) the firmware |
| `display_test/` | The first display test (Arduino), kept for reference |

## One-time setup

1. **ESP-IDF 6.1.** XiaoZhi 2.6.0 needs ESP-IDF 6.0.1 or later, and recommends the
   `release/v6.1` branch. It's installed in `~\esp\esp-idf`, with its tools in
   `~\.espressif`, about 3 GB in all. Installed with:
   ```powershell
   git clone -b release/v6.1 --depth 1 --recursive --shallow-submodules https://github.com/espressif/esp-idf.git $env:USERPROFILE\esp\esp-idf
   ```
   then `install.ps1 esp32s3`, run with Python 3.11 first on PATH and
   `IDF_GITHUB_ASSETS=dl.espressif.cn/github_assets` (Espressif's China mirror).
2. **XiaoZhi's source**, cloned outside the project (not in our git):
   ```powershell
   git clone -b v2.6.0 --depth 1 https://github.com/78/xiaozhi-esp32.git $env:USERPROFILE\esp\xiaozhi-esp32
   ```
   It must be in a folder **without spaces**: from "Desktop Bot" the final link step failed
   ("cannot find Bot/firmware/..."), because one audio library passes its path unquoted.
3. **Windows Defender exclusion.** Without it, Defender used about half the CPU scanning every
   compiler file and the build crawled. Kaylum ran, in an administrator PowerShell:
   ```powershell
   Add-MpPreference -ExclusionPath "$env:USERPROFILE\esp","$env:USERPROFILE\.espressif"
   ```
   Undo with `Remove-MpPreference` and the same paths.
   The first full build took about 20 minutes, and the libraries download about 760 MB.

## Build and flash

```powershell
powershell -ExecutionPolicy Bypass -File firmware\build.ps1 -Port COM11
```

Leave out `-Port` to build without flashing. Add `-Clean` after changing `jarvis.sdkconfig`. The
XIAO was on COM11 for the display test; Device Manager shows the port if it changes.

**After the rename to Jarvis (6 Dec 2026):** the board is now `jarvis-xiao-s3-sense` and the
settings file `jarvis.sdkconfig`. Before the next build, run
`uv run python firmware/install_board.py` once, then build with `-Clean`, so XiaoZhi picks up
the new board name. The firmware already on the XIAO keeps working until then.

## Wi-Fi: the laptop's own hotspot

**The XIAO joins the laptop's Windows Mobile hotspot.** The laptop itself stays on Kaylum's
phone hotspot for internet. Two other setups failed:
- **Campus Wi-Fi:** doesn't let devices reach each other at all.
- **Both on the phone hotspot:** the phone relayed badly between its clients, losing 25-70% of
  pings to the XIAO with 6-second gaps. The XIAO got stuck on "Listening" and failed to connect
  after its wake word.
On the laptop's own hotspot: 60/60 pings at about 5 ms.

**Laptop: Settings → Network & internet → Mobile hotspot.** Share from Wi-Fi, over Wi-Fi.
Under Properties → Edit:
- **Band: 2.4 GHz.** On "Auto" Windows chose 5 GHz, which the XIAO can't see.
- **Power saving: off.** Otherwise the hotspot switches off when no device is connected.
The laptop is always **192.168.137.1** on its own hotspot.

**Give the XIAO the Wi-Fi details over USB** (the setup page can't see the laptop's hotspot,
because joining the XIAO's network silences it):
```powershell
uv run python firmware/set_wifi.py
```
It asks for the hotspot name, the password (typed by you, not shown or kept) and Jarvis's address
(default `http://192.168.137.1:8765/xiaozhi/ota/`). It writes them into the XIAO's settings
area and restarts it. To start completely fresh instead, erase that area and use the XIAO's own
setup page (hotspot Xiaozhi-XXXX, http://192.168.4.1):
```powershell
$env:USERPROFILE\.espressif\python_env\idf6.1_py3.11_env\Scripts\python.exe -m esptool --chip esp32s3 -p COM11 erase-region 0x9000 0x4000
```

If the XIAO sees a network but "could not connect", **check its antenna is clicked on**.

## Talking to it

1. Start Jarvis's bridge on the laptop: `uv run python -m jarvis --xiao --no-face`. It prints the
   address the XIAO should use, and warns if the laptop's Mobile hotspot is off. (Closing the
   face window stops Jarvis, and the XIAO is the face now.)
2. **Say "Jarvis"** (or press the XIAO's BOOT button), pause a moment, then speak.
   English or Chinese both work.
3. Follow-ups work for 8 s after each reply, as on the laptop. Then the XIAO goes back to
   waiting for "Jarvis".
4. Until the amplifier and speaker arrive (Phase 6), Jarvis answers through the laptop speakers.

**The wake word is "Jarvis"**: Espressif's trained WakeNet model, running on the XIAO itself.
- **First tried:** a custom "Hey Buddy" (the project's earlier name), using Espressif's English speech-command model
  (MultiNet 7). It scored about 0.1 confidence on Kaylum's voice and woke about once in six
  tries, even with the microphone boosted 10x and the threshold halved.
- **The microphone needs boosting:** without it, Kaylum's voice reached the XIAO at -29 dB
  (loud parts). The board boosts it 10x (`AUDIO_MIC_GAIN`), giving about -18 to -24 dB.
- **Wi-Fi is kept fully awake** (no power saving). **The camera is on** (`CAMERA_ENABLED 1`,
  with the image turned 180 degrees: the sensor sits upside down on the Sense board). Both were
  switched off while chasing the drop-outs, and the camera came back on 6 Dec; the real cause was the
  phone hotspot.
- **Flash layout:** Jarvis has its own 8 MB layout (`partitions-jarvis-8m.csv`): one 3.5 MB app
  slot plus 4.4 MB of assets. It was needed for the custom wake-word model, and kept for room.

**Live tests:**
- **5 Dec 2026 (BOOT button, phone hotspot):** worked; first sound 5.4–6.5 s after speaking.
- **6 Dec 2026 ("Jarvis", laptop hotspot):** four exchanges in a row (gold price, a misheard
  "solver" that Jarvis checked and queried, silver price, a silver fact). No stalls. First sound
  about 9–10 s after speaking, which includes the 2 s wait to be sure you've finished.
- **6 Dec 2026 (after the rename, board `jarvis-xiao-s3-sense`):** worked; seven exchanges with
  follow-ups and a camera look. First sound 5–9 s after speaking. The camera look was slow (about
  34 s), which is still to be looked into.
- **The screen shows Jarvis's own eyes** (`jarvis-xiao-s3-sense/jarvis_eyes.h`, since 6 Dec 2026), a
  port of the laptop's face window: they blink and glance when idle, grow with a pulsing ring
  when listening, look up with counting dots when thinking, bob when speaking, and show the
  seven moods. The bridge sends "thinking" and the mood names as XiaoZhi `llm` emotions.

`bench/fake_xiao.py` pretends to be the XIAO, to test the bridge without hardware.

## Pins

See the pin plan in [../docs/PLAN.md](../docs/PLAN.md). The camera pins come from Espressif's
`CAMERA_MODEL_XIAO_ESP32S3` map. The speaker pins (D5, D6, D7) are already set for the MAX98357A.

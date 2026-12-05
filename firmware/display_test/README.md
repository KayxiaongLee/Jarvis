# Round display test

A quick test that the XIAO ESP32S3, the 1.28" GC9A01 round display and the wiring between them all work, before we build anything on top of them. If this works, the face hardware is proven.

## 1. Wire it (with the USB cable unplugged)

| Display pin | XIAO pin |
|---|---|
| VCC | 3V3 |
| GND | GND |
| SCL | D8 |
| SDA | D10 |
| DC | D3 |
| CS | D1 |
| RST | D0 |

The pin names are printed on the bottom of the XIAO: D0 to D6 down one side, and 5V, GND, 3V3, D10, D9, D8, D7 down the other.

Check before powering up:
- **VCC goes to 3V3, not 5V.**
- No stray wire strands touch a neighbouring pad on the display.

## 2. Upload it

1. Plug the XIAO into the laptop with a USB-C **data** cable. Some cables only charge.
2. Open `display_test.ino` in the Arduino IDE.
3. **Tools → Board → esp32 → XIAO_ESP32S3**.
4. **Tools → USB CDC On Boot → Enabled.** This lets the Serial Monitor work.
5. **Tools → PSRAM → OPI PSRAM.**
6. **Tools → Port →** the COM port that appears when you plug the XIAO in (COM11 on your laptop).
7. Click **Upload** (the right-arrow button).

If the upload fails with "no serial data received" or the port is missing: hold the **B** (BOOT) button on the XIAO, tap **R** (RESET), release B, then upload again. After uploading this way, press R once to start the sketch.

## 3. What you should see

1. The screen turns **red, green, blue, then white**, with the colour's name written on it.
2. Then two cyan eyes appear. They blink, glance around, and change mood every 5 seconds: normal → happy → sleepy → angry.

Open **Tools → Serial Monitor** at 115200 baud to see status messages. To control the eyes, type one of these letters and press Enter:

| Letter | Effect |
|---|---|
| `n` / `h` / `s` / `a` | Normal / happy / sleepy / angry (this stops the automatic mood cycle) |
| `b` | Blink |
| `l` / `r` / `c` | Look left / right / centre |

## If something is wrong

| What you see | Likely cause | Fix |
|---|---|---|
| Screen stays black, no light at all | No power | Check VCC → 3V3 and GND → GND |
| Backlight glows but no picture | A data wire is wrong, loose, or shorted | Re-check SCL → D8, SDA → D10 and DC → D3, and look for frayed strands between pads |
| Picture is noisy or has random coloured pixels | Long or loose wires can't handle the speed | In the sketch, change `freq_write = 40000000` to `20000000` |
| The word says RED but the screen is blue | This display uses blue-green-red colour order | Set `SWAP_RED_BLUE = true` |
| Colours look like a photo negative (white screen shows black) | This display does not need colour inversion | Set `INVERT_COLOURS = false` |
| Serial Monitor shows nothing | USB CDC On Boot is disabled | Set Tools → USB CDC On Boot → Enabled and upload again |

# Jarvis v2 (six-legged): every part and what it does

Written 7 December 2026, from the enclosed-shell Blender model in [cad/](../cad/README-hexapod.md) and the design in [BODY-v2.md](BODY-v2.md). Sizes are the model's; masses are estimates. "Status" says whether you have it, whether it was checked in [parts-shortlist.md](parts-shortlist.md), or whether it is still to be researched. Nothing has been bought.

## 1a. Printed parts for stage 1, the open frame (27)

This is the version to build first. Stage 2 (section 1b) is the enclosed upgrade.

| Part | Qty | Size (mm) | What it does |
|---|---|---|---|
| Lower plate | 1 | 124 × 114 × 3 | The body's floor. The cells, charger, logic buck and the six coxa servos sit on it |
| Top plate | 1 | 128 × 114 × 3 | The deck for the display stand, XIAO tower, speaker, servo buck and switch. It has four triangular cut-outs |
| Standoff | 4 | 8 × 8 × 32 | Hold the plates 30 mm apart |
| Display bezel | 1 | 42 × 14 × 41 | A ring that holds the round display |
| Display stand | 1 | 30 × 8 × 4 | Raises the bezel off the top plate and tilts the display back |
| XIAO tower | 1 | 19 × 10 × 41 | Holds the XIAO and Sense board upright so the camera looks out above the display |
| Hip bracket | 6 | 53 × 29 × 36 | A U-shaped channel under each coxa servo's horn. It swings with the coxa servo and holds the femur servo |
| Femur plate | 6 | 62 × 3 × 64 | The upper-leg link, a flat plate with a hooked ear, bolted to the femur horn. It carries the tibia servo |
| Blade | 6 | 19–32 × 3 × 67 | The shin and foot: a curved blade bolted to the tibia horn |

About 190 g of PETG (estimate). The bed needs to be at least about 135 mm each way.

## 1b. Printed parts for stage 2, the enclosed upgrade (22)

| Part | Qty | Size (mm) | What it does |
|---|---|---|---|
| Base tray | 1 | 144 × 134 × 30 | The body's floor and walls, with a boxy pocket at each of the six corners. The two 18650 cells, the charger, the logic buck and the six coxa servos sit in it |
| Inner deck | 1 | 126 × 110 × 2 | A plate across the top of the tray. It splits the body into a lower chamber and the dome chamber, and carries the two PCA9685 boards and the servo buck |
| Dome | 1 | 130 × 114 × 39 | The faceted hexagonal lid. It has the window for the round display, slots for the speaker and a hole for the power switch |
| Camera pod | 1 | 28 × 24 × 29 | A small box on top of the dome. It holds the XIAO upright so its camera looks forward through a round window, and the Wi-Fi antenna stands on it |
| Hip housing | 6 | 75 × 27 × 32 | A closed box under each coxa servo's horn. It swings with the coxa servo and holds the femur servo sideways inside it |
| Knee housing | 6 | 64 × 27 × 34 | A closed box bolted to the femur servo's horn, on the outside of the hip housing. It holds the tibia servo and lifts and lowers with the femur servo |
| Claw | 6 | 44 × 8 × 73 | The shin and foot: a thick curved blade with a rounded head and a pointed tip. It bolts to the tibia servo's horn and is what touches the desk |

Printing: about 340 g of PETG in total (estimate, counting 85 % of the model's volume). The base tray needs a printer bed of at least about 150 mm each way. The housings are closed boxes, so print each in two halves and join them. Use TPU or stick-on silicone pads for the claw tips if they slip.

## 2. Moving parts

| Part | Qty | Status | What it does |
|---|---|---|---|
| MG90S servo, 180°, metal gears | 18, plus 2 spare | Buy. Checked in the shortlist (about ¥6.85 each, if the option's price holds) | Each leg has three. **Coxa:** swings the leg forward and back. **Femur:** lifts the leg up and down. **Tibia:** bends the blade out and in, which sets how far the foot reaches. Pick the 180° option, never "360°", which spins round and can't hold a position. **Torque warning:** the closed shell makes the robot about 800 g, and the femur (lift) servos would then be at or over an MG90S's rating even when standing. The bench test decides whether the six femur servos need to be a stronger type, which would also mean bigger housings |
| PCA9685 16-channel servo board | 2 | Buy. Checked in the shortlist (about ¥10) | The XIAO has no spare pins for 18 servos. Each board turns I2C messages from the XIAO into 16 servo signals. The second board needs its A0 jumper soldered so it answers at address 0x41 |

## 3. Brain, senses and voice

| Part | Qty | Status | What it does |
|---|---|---|---|
| XIAO ESP32-S3 with the Sense board | 1 | Have | The robot's brain. It runs Wi-Fi to the laptop, the walking code, the display and the voice. The Sense board adds the camera, the microphone and the microSD slot (the card must come out, because its pin is used for the battery reading) |
| Camera (OV2640, on the Sense board) | 1 | Have | Sees what is ahead, through the window in the camera pod. It tells the brain "an object is ahead, flat-topped" and finds your face. It cannot measure height |
| Microphone (on the Sense board) | 1 | Have | Hears the wake word and your voice. It will need a small hole in the camera pod, which isn't modelled yet |
| 1.28" round display (GC9A01) | 1 | Have | Jarvis's face: the animated eyes, seen through the window in the dome's front facet |
| Laser distance sensor, VL53L0X (GY-530 board) | 1 | Buy. Checked in the shortlist (about ¥4–5). Check the chip on arrival | Measures the distance ahead through a slot in the front wall. It finds desk edges and, while the body tilts, measures the height of a step. The VL53L1X may suit steps better because its view can be narrowed (not checked) |
| Motion sensor, MPU6050 (GY-521 board) | 1 | Buy. Not researched (a guess of about ¥8) | Reports the body's true tilt, so the step measuring knows the real pitch. Also notices if Jarvis is tipping or has been picked up. Recommended, not essential for flat walking |
| MAX98357A amplifier | 1 | Buy. Checked in the shortlist (about ¥5) | Turns the XIAO's digital audio into a signal strong enough for the speaker |
| Speaker, 3525 box, 4 Ω 3 W | 1 | Buy. Checked in the shortlist (about ¥3). Its thickness is not listed, so measure it | Jarvis's voice. It sits under the dome's top, and the sound leaves through slots |

## 4. Power

| Part | Qty | Status | What it does |
|---|---|---|---|
| 18650 cell, 2500 mAh or more, high-drain, with solder tabs | 2, a matched pair | Buy. **No listing I trust yet** (see the shortlist) | The batteries. Two in series give 7.4 V (8.4 V full). Test both on arrival |
| 2S USB-C charger and protection board | 1 | Buy. **Not researched** | Charges the two cells in series over USB-C, and cuts the power on over-discharge, overcharge or a short. It needs a cut-out of 10 A or more. The TP4056 board from v1 can't do two cells in series |
| Servo regulator: adjustable step-down (buck) board, set to 6.0 V, 5 A or more | 1 | Buy. **Not researched** (a guess of about ¥10–20) | Turns the battery's 7.4 V into the steady 6 V the 18 servos run on. It must handle the short peaks of 5–6 A |
| Logic regulator: small 5 V step-down board, 1–2 A | 1 | Buy. **Not researched** | Powers the XIAO (through its 5V pin) and the amplifier on a separate branch, so a servo surge can't reset the brain or crackle the speaker. Check the XIAO's behaviour with USB plugged in as well, before connecting it |
| Power switch: round rocker, 2-pole, 4-pin, 20 mm | 1 | Buy. Checked in the shortlist (about ¥3) | It sits in a hole in the dome's rear-right facet. One pole switches the logic branch and the other the servo branch. With it off you can still flash the XIAO over USB without powering the servos |
| Capacitor, 1000 µF, 10 V or more | 3 | Buy. Not checked in the shortlist (about ¥1.3–1.9 each) | One on each PCA9685's power terminal and one at the servo buck's output. They smooth the servos' current surges |
| Resistors, 100 kΩ | 2 | Buy. Not checked in the shortlist (about ¥1.7) | A voltage divider that lets the XIAO read the battery level on pin D9. The ratio must be recalculated for 8.4 V so the pin stays under 3.3 V |

## 5. Wiring and hardware

| Part | Qty | Status | What it does |
|---|---|---|---|
| Silicone wire, 26 AWG for power and 28–30 AWG for signals | a few metres | Buy. Not checked in the shortlist (about ¥3–20) | Connects everything. Soft silicone wire survives the legs' movement |
| Heat-shrink tubing | 1 set | Buy. Not checked in the shortlist (about ¥9) | Insulates the solder joints |
| Screws and nuts | about 36 + 72 M2, about 8 M3 | Buy. Not checked in the shortlist | **M2 self-tapping screws, 5–8 mm:** 2 per servo for its mounting flange (36), and 4 per horn to bolt it to its part (72, though the servos' own bags usually include some). **M3 screws, 8–10 mm:** 2 per standoff (8). These counts are my estimates from the model; the holes are modelled (1.8 mm pilots for M2, 3.4 mm clearance for M3) but the screw lengths are not checked |
| Double-sided foam tape or hook-and-loop strips | 1 | Buy. Not in the shortlist | Holds the boards, cells and speaker in place. The model has no screw posts for them yet |
| Silicone grip pads or TPU filament | 1 sheet | Buy. Not checked in the shortlist (about ¥3) | Stops the blade tips slipping on a smooth desk |
| PETG filament, matte black | about 0.5 kg with spares and failed prints | Have or buy | The printed parts (about 0.34 kg of plastic) |
| Breadboard and jumper wires | – | Have | For the bench tests before anything is printed |

## 6. What's dropped from v1

The neck servo and its PH2.0 connector, the arms, the biped's seven servos (replaced by the 18 above), the TP4056 charger and the 5 V boost board.

## Rough cost

About **¥250–350**, against about ¥190 for v1. This is an estimate, not a price check: the three power boards and the motion sensor have no prices yet. See [BODY-v2.md](BODY-v2.md#rough-cost).

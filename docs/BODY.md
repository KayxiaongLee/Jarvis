# Jarvis's body: design v1 (dropped)

> **Dropped on 7 December 2026.** We are building the six-legged design instead: see [BODY-v2.md](BODY-v2.md) and its parts list [PARTS-v2.md](PARTS-v2.md). This document is kept as a record. The pin plan, the power reasoning (battery and servo branches, the dead 5V pin) and the edge-sensor idea carry over to the hexapod.

Written 6 December 2026. This is a proposal. Nothing has been bought or printed yet, and the sizes are targets. A first 3D model, built from the listed part sizes, is in [cad/](../cad/README.md) (7 December). It gets updated once the parts arrive and can be measured.

This design takes over two items in [PLAN.md](PLAN.md): the battery and speaker wiring of Phase 6, and the 3D-printed case of Phase 7.

## The short version

- **Shape:** a two-legged desk robot about 20 cm tall. It has a rounded head with the round display as its face, a box-shaped torso, two arms, and two short legs with flat feet.
- **Movement comes from 7 small servo motors:**
  - Each leg has a hip servo that swings the leg and an ankle servo that tilts the foot. That is enough to walk, turn and dance; it is the same leg layout as the open-source Otto robot.
  - Each arm has one shoulder servo, for raising the arm, waving and cheering.
  - One neck servo turns the head, and the camera turns with it.
- **It turns as well as walking straight,** but it walks blind: nothing measures where it has gone, so it drifts a little. A small laser distance sensor in the front of the pelvis looks down and ahead. It stops Jarvis before it walks off the edge of the desk or into something. The sensor shares the servo board's wires, so it needs no extra XIAO pins.
- **The XIAO stays in the head,** because the camera's ribbon cable is only a few centimetres long. Everything new goes in the torso.
- **The firmware already has the moves.** XiaoZhi's `otto-robot` board has walking, turning, dances, waving and other arm moves, offered to the brain as one tool (`self.otto.action`). We reuse that code and change it to drive the servos through a servo board.
- **New parts:** 7 servos, a servo driver board, an edge sensor, a battery, a charger board, a 5 V boost board and a power switch, plus the amplifier and speaker that were already on the list. The full list is below.
- **Biggest risk: power.** Servos pull short bursts of 2–3 A. The design keeps the XIAO and the voice on their own power branch so a servo surge can't reset Jarvis. The first build step tests the power on the bench before anything is printed.
- **A correction to the current plan:** the pin plan in PLAN.md powers the amplifier from the XIAO's 5V pin. That pin only has power while USB is plugged in; on battery it is dead ([Seeed forum](https://forum.seeedstudio.com/t/voltage-of-5v-pin-when-only-connected-to-battery/291904), [pinout guide](https://esp32.co.uk/seeed-xiao-esp32-s3-pinout-battery-power-arduino-setup/)). In the body, the amplifier runs straight from the battery instead.

## What it looks like

![Front and side cutaway of Jarvis's body showing where each part sits](body-layout.svg)

## Parts

### Already have

| Part | Goes in |
|---|---|
| XIAO ESP32-S3 + Sense board (camera, microphone, battery charger, antenna, heatsinks) | Head |
| 1.28" GC9A01 round display | Head, as the face |
| Breadboard and jumper wires | The bench test only |
| A Li-ion battery (from earlier notes; type and size unknown) | Probably not; see the 18650 row below. A photo of its label will settle it |

### To buy

All of these are common hobby parts. I haven't checked prices.

| Part | Qty | What to look for | Goes in |
|---|---|---|---|
| MG90S micro servo (metal gears) | 4, plus 1 spare | 180° positional. **Not** "360°" servos, which spin round and can't hold a position | Hips and ankles |
| SG90 micro servo | 3, plus 1 spare | 180° positional | Shoulders and neck |
| PCA9685 16-channel servo board | 1 | The common 62 × 25 mm board with 16 three-pin servo headers and a V+ screw terminal | Torso, flat on a shelf |
| 18650 Li-ion cell | 1 | 2500 mAh or more, high-drain (rated 10 A or more), with solder tabs. A brand-name cell such as Samsung 25R or Molicel P28A from a reputable shop, because fakes are common | Torso, low down behind the hips |
| USB-C charger board with protection | 1 | A TP4056 board that also has the DW01 + 8205A protection chips (6 pads: IN+, IN−, B+, B−, OUT+, OUT−). Charges at 1 A | Torso, back wall |
| 5 V boost board | 1 | Input 3–4.2 V (one cell), output 5 V at **3 A continuous**. Boards based on the TPS61088 chip are one option. Avoid MT3608 and SX1308 boards: from one cell they only manage about 1 A | Torso, on the shelf at the front left |
| MAX98357A I2S amplifier | 1 | Already on the Phase 6 list | Torso, on the shelf at the front right |
| Speaker | 1 | A "3525" box speaker, 4 Ω, 3 W (the listing also has an 8 Ω 2 W option). About 35 × 25 mm, sealed in its own plastic box, so no printed speaker box is needed. It comes with a 2-pin lead. The listing doesn't give its thickness | Chest, behind the grille |
| Power switch | 1 | 2-pole ON/OFF mini rocker switch (4 pins), rated 3 A or more. Tiny slide switches are only rated about 0.5 A | Torso, back |
| Edge sensor: VL53L0X laser distance board | 1 | A small board (about 25 × 11 mm) with VIN, GND, SCL, SDA, GPIO1 and XSHUT pins, that runs on 3.3 V. The GY-530 is a common one | Front of the pelvis, tilted down |
| Capacitor | 1 | 1000 µF electrolytic, 10 V or more | On the PCA9685's power terminal |
| Resistors | 2 | 100 kΩ | Head, for the battery-level reading |
| Neck connector | 1 pair | 8-pin, 2.0 mm pitch (PH2.0), with ready-made wires | Neck |
| Silicone wire | A few metres | 26 AWG for power, 28–30 AWG for signals | Everywhere |
| M2 screws | 1 set | Self-tapping, 5–10 mm long. The servos come with their own horn screws | Shell and mounts |
| Grip pads | 1 sheet | Thin self-adhesive silicone, or print the soles in TPU | Feet |
| Heat-shrink tubing | 1 set | | Wire joints |

Filament: PLA for most parts, PETG for the head if you have it (see the heat note under Head), and TPU for the soles if you have it.

## Where everything goes

Left and right below mean Jarvis's own left and right.

### Head (about 66 wide × 70 tall × 48 deep, in mm)

- **Display:** fills the face. A printed ring clamps it from behind; the visible screen is 32.4 mm across ([Waveshare's size for this display](https://www.waveshare.com/1.28inch-lcd-module.htm)).
- **XIAO and Sense board:** stand upright above the display, with the camera looking out through a small round window in the forehead.
  - Before drawing the head, test-fit the real stack. Check which way the camera faces compared with the header pins, and how far its ribbon lets it move.
- **Microphone:** it sits on the Sense board, so the shell gets a hole of about 2 mm right over it.
- **USB-C:** the XIAO's port lines up with a slot in the top of the head, for flashing and logs.
- **Wi-Fi antenna:** stuck to the inside of the back wall, away from the display.
- **Heat:** the XIAO gets hot with the camera and Wi-Fi running, and PLA starts to soften at about 60 °C.
  - The head gets vents at the back and top.
  - The heatsinks must not touch the shell.
  - Print the head in PETG if you can.
- **Wiring:** wires are soldered straight onto the XIAO's header pins, because push-on jumper plugs work loose in a moving robot.
  - The battery-level resistors are soldered at the XIAO end.
  - The wires end in the 8-pin neck plug, so the head comes off for repairs.

### Neck

- **Neck servo:** an SG90 stands upright in the top centre of the torso, shaft up. The head screws onto its round horn.
- **Collar:** a ring around the shaft on top of the torso, printed as part of it. A skirt under the head fits round it, so knocks to the head land on the torso instead of bending the servo shaft.
- **Wires:** the 8 neck wires pass through a hole behind the shaft with a slack loop, so the head can turn. The firmware limits the turn to about ±70°.

### Torso (about 84 wide × 60 deep × 80 tall, in mm)

The torso has three levels:

- **Bottom (pelvis):**
  - The two hip servos stand upright, shafts pointing down into the legs.
  - The battery lies across the pelvis behind them. The heaviest part sits lowest, which keeps Jarvis steady when it walks.
  - The edge sensor sits in the front wall of the pelvis, between the hip servos, tilted 45° down (see the next section).
- **Middle (chest):**
  - **The speaker** is a small "3525" box speaker, about 35 × 25 mm. It comes sealed in its own box, so nothing has to be printed behind it.
    - It lies on its side (35 mm across, 25 mm tall) against the inside of the chest wall, facing out through the grille. On its side it fits the chest level between the shoulder servos and the pelvis.
    - A frame built into the torso's front half holds it in place.
    - The listing doesn't give its thickness. The chest has about 25 mm of depth in front of the PCA9685 shelf, so measure the real speaker and draw the frame to fit.
    - Its two wires go to the amplifier's + and − terminal. Cut off the plug it comes with.
  - The amplifier lies on the shelf at the front right, below the speaker.
  - The PCA9685 servo board lies flat on the shelf behind them, with the servo plugs pointing up.
  - The boost board lies on the shelf at the front left. The 1000 µF capacitor stands on the PCA9685, next to its power terminal.
  - The USB-C charger sits high at the back right, on a small ledge, with its port in the back wall.
- **Top (shoulders):**
  - The two arm servos lie sideways, shafts out through the side walls.
  - The neck servo stands between them.
- **Back panel:** the round power switch (top left, 20 mm hole), the USB-C charge port and a window for the charger's light.

The torso prints as a front half and a back half, screwed together, so it opens for wiring and for changing the battery.

### Arms

- Each arm has one SG90 at the shoulder, shaft pointing sideways. The printed arm (about 55 mm long, hollow) screws straight onto the servo horn.
- The arms swing forward and up: raising a hand, waving, cheering, and swinging while walking.
- There are no electronics in the arms, which keeps them light.

### Legs and feet

- **Hip servo:** sits in the pelvis, long side front to back, and turns the whole leg around a vertical axis.
- **Ankle servo:** stands upright in the leg block with its shaft pointing forward, so the leg is only about 17 mm wide. The foot hangs from it and tilts side to side. The servo drops in from the top, and a printed cap closes the leg.
- **Feet:** about 28 × 53 mm, with grip pads.
- **One movement limit:** the legs must not swing toward each other by more than 15°, or the feet touch. The 3D model's check found this at about 20°.
- **How it walks:** it tilts onto one foot, swings the other leg forward, and repeats. This is Otto's walk, and it is what XiaoZhi's code does.
- **MG90S servos with metal gears:** used here because the legs carry the weight and take the falls.
- **Turning:** one hip swings while the other holds still, so Jarvis pivots on the standing leg, a little with each step. Turning while walking gives a gentle curve.
- **No sense of position:** nothing measures how far Jarvis has walked or turned, so "turn 90°" comes out as roughly 90°, and a smooth desk makes it drift. Each step is a guess; the edge sensor below is what keeps those guesses safe.

### Edge sensor

- **What it is:** a VL53L0X, a tiny laser distance sensor. It measures how far away the nearest surface is in a cone about 25° wide, up to about 1 m.
- **Where it goes:** in the front wall of the pelvis, between the hip servos and about 5 cm above the desk. It is tilted 45° down, so its beam passes between the feet and lands on the desk about 5 cm in front of Jarvis.
- **How it works:** on a desk, the sensor always reads about the same distance, roughly 7–8 cm along the tilted beam. Before each step, the firmware checks that reading.
  - **Much longer, or nothing:** the desk has ended ahead. Jarvis stops, and the brain is told why, so it can say so.
  - **Much shorter:** something is in the way. Jarvis stops.
  - **About the same:** keep walking.
  - When the reading is unclear, Jarvis stops. A false alarm only makes it stand still, which is the safe way to be wrong.
- **What it can't see:**
  - It only looks forward. Walking backward is blind, so the firmware should allow at most one or two steps back.
  - Turning on the spot is mostly safe, because Jarvis pivots where it stands. It checks again before the next step forward.
  - It doesn't help Jarvis know where it is; it only says "safe to step" or "not safe".
- **Wiring:** it joins the servo board's I2C wires (3V3, GND, SDA, SCL). The PCA9685 board has the same four pins at both ends, so the sensor plugs into its second end. The two boards have different I2C addresses (0x29 and 0x40), so they don't clash. Leave the sensor's GPIO1 and XSHUT pins unconnected.
- **Weak spot: dark or shiny desks.** Black or glossy surfaces reflect little of the laser back to the sensor, and readings get unreliable ([Pololu forum](https://forum.pololu.com/t/vl53l0x-gives-incorrect-reading-against-shiny-plastic/13107), [ST forum](https://community.st.com/imaging-sensors-49/student-capstone-vl53l1x-vs-vl53l5cx-for-drop-off-detection-on-a-wearable-aid-for-blind-users-168773)). On such a desk, Jarvis would mostly stop when it doesn't need to, rather than walk off. Giving each reading more time helps. The walking test checks your actual desk.

## Power

![Power and wiring diagram from battery to servos, amplifier and XIAO](body-wiring.svg)

### How it works

1. **One 18650 cell feeds the charger board.**
   - The charger board charges the cell over USB-C.
   - It also cuts the power if the cell is over-drained, overcharged or shorted.
2. **A 2-pole switch splits the power into two branches** that only meet at the battery:
   - **Pole 1, brain and voice:** the XIAO's battery pads (its own regulator makes 3.3 V) and the amplifier.
   - **Pole 2, muscles:** the 5 V boost board, which feeds only the servos, through the PCA9685.
3. **Why two branches:** when several servos start at once, a 5 V line dips.
   - If the XIAO were on that line, it could reset mid-sentence, and the speaker would crackle.
   - The battery itself dips far less, so the XIAO and amplifier take their power straight from it.
4. **Why the switch has 2 poles, not 1:** with a 1-pole switch, the XIAO and the servos would share a wire even when switched off.
   - Plugging the XIAO into USB to flash it would then let the XIAO's own charger feed the servos.
   - With 2 poles and the switch off, only the XIAO has power while flashing.
5. **Charging:**
   - Use the USB-C port on the back, with the switch **off**, so the charger can tell when the cell is full.
   - A 2500 mAh cell takes about 3 hours at 1 A.
   - The XIAO's own USB-C also charges the cell when the switch is on, but slowly: about 100 mA, according to [Seeed's wiki](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started). Sources disagree on the exact figure.
6. **Grounds:** every ground wire ends at the charger board's OUT− terminal. That way the servos' current never flows through the XIAO's ground wire.

### Current budget

These are estimates. The bench test measures the real numbers.

| Load | Usual | Short peaks |
|---|---|---|
| XIAO with Wi-Fi, camera and display | 0.1–0.2 A | about 0.35 A |
| Amplifier and speaker | about 0.1 A | about 0.6 A |
| 7 servos holding still | about 0.07 A | |
| Waving one arm | about 0.2 A | about 0.5 A |
| Walking (4 leg servos) | about 1 A | 2–3 A |

The servo figures are at 5 V. Drawn from the battery, they are about 1.4 times higher, because the boost board raises the voltage.

- **The weak spot:** protection chips on these charger boards cut out at about 3 A ([DW01 notes](https://best-microcontroller-projects.com/dw01a.html)), and walking peaks come close to that.
  - XiaoZhi's moves are smooth curves rather than jumps, so the peaks should be short.
  - This is still the main thing the bench test checks.
  - If the protection trips, the fix is a protection board with two 8205A chips, which roughly doubles the limit.
- **Battery life (rough):** a 2500 mAh cell holds about 9 Wh.
  - Mostly talking, with little movement (about 1.5 W): roughly 5 hours.
  - Moving often (about 3 W): roughly 3 hours.

## Pins

All 11 header pins are now used.

| XIAO pin | GPIO | Use | Status |
|---|---|---|---|
| D0 | 1 | Display RST | As now |
| D1 | 2 | Display CS | As now |
| D2 | 3 | I2C clock (SCL) to the PCA9685 | New |
| D3 | 4 | Display DC | As now |
| D4 | 5 | I2C data (SDA) to the PCA9685 | New |
| D5 | 6 | Amplifier DIN | Planned in Phase 6 |
| D6 | 43 | Amplifier BCLK | Planned in Phase 6 |
| D7 | 44 | Amplifier LRC | Planned in Phase 6 |
| D8 | 7 | Display SCL | As now |
| D9 | 8 | Battery level (analog reading) | New |
| D10 | 9 | Display SDA | As now |
| BAT+ / BAT− pads | – | Battery, pole 1 | New |
| 3V3 | – | Display and PCA9685 logic power | |

- **I2C pins:** D4 is the XIAO's labelled SDA pin. Its labelled SCL pin (D5) is already the amplifier's, so the clock goes on D2 instead. The ESP32-S3 can put I2C on any pin.
- **microSD card:** D9 is also the microSD card's data line, so the card has to come out. Nothing uses it.
- **No header pins are left.** Future servos or lights go on the PCA9685's 9 spare channels. Future I2C sensors, like the edge sensor, join the same two I2C wires.

## Software changes

These come after the hardware. They are not part of this design.

1. **Board definition** (`firmware/jarvis-xiao-s3-sense`): add the servo board on I2C and the battery level on D9.
   - The camera already uses one of the ESP32-S3's two I2C controllers, so the servo board uses the other.
2. **Movement code:** copy XiaoZhi's `otto-robot` code (`otto_movements.cc`, `oscillator.cc`, `otto_controller.cc`).
   - Change it to send servo positions to PCA9685 channels instead of driving pins directly.
   - Its trim tool (`self.otto.set_trim`) handles calibration.
   - Keep the two hips from swinging in opposite directions by more than 15°. Otto's `Jitter` and `AscendingTurn` moves do this, and past about 20° the feet touch.
3. **Neck:** add a tool that turns the head.
4. **Edge sensor:** read it before every step of a walk.
   - On the first walk, it learns the normal desk distance.
   - It stops the walk on a much longer or much shorter reading, and reports "edge ahead" or "something in the way" to the brain.
   - It limits walking backward to one or two steps.
5. **Laptop side:** the bridge already calls the XIAO's tools (that is how the camera works), so the brain can call moves the same way.
   - Simple gestures, such as a wave on "hello", can be triggered from code, the way `requested_mood()` sets faces.
6. **Battery percentage:** XiaoZhi's `otto-robot/power_manager.h` reads the same two-resistor divider.
   - It pauses readings while servos move, because the voltage dips.

## 3D model

The body is modelled in Blender: see [cad/README.md](../cad/README.md) for how to open, pose and rebuild it. It's built by a script from the sizes in this document, so it can be rebuilt with the real sizes once the parts are measured.

What its checks found (7 December), with the parts at their listed sizes:
- **Fit:** nothing collides, at rest or with the head, arms, ankles and hips moved through their ranges, apart from the feet limit above.
- **Weight:** about 370 g in total (an estimate).
- **Balance:** the centre of gravity is 89 mm up and at least 24 mm inside the edge of the feet in every direction.
- **Ankle load:** standing on one foot loads an ankle servo with about 0.8 kg·cm, under half of an MG90S's rating.
- **Edge sensor:** it sits 56 mm up, and its beam lands 51 mm in front of the toes.

![The modelled body, with the front halves hidden to show the parts inside](../cad/renders/jarvis_inside_front.png)

## Printing

- **Printed parts (14):**
  - Head: front and back halves, plus the display ring.
  - Torso: front and back halves, and the inner shelf. The speaker frame, the grille and the neck collar are part of the torso halves.
  - 2 arms, 2 feet, and 2 legs, each in two pieces: the leg block and its top cap.
- **Size:** every part is under 100 mm, so any printer bed fits them.
- **Fit test:** print a servo-pocket test piece first to tune the fit.
  - SG90 and MG90S bodies are about 22.8 × 12.2 mm.
  - Aim for 0.2–0.3 mm of clearance.
- **Walls and materials:** 2 mm walls. PLA for the torso, arms and legs; PETG for the head; TPU for the soles if you have it.
- **Screws:** M2 self-tapping screws into 1.6 mm holes.
- **Chest grille:** a pattern of holes over the speaker's front, an area of about 35 × 25 mm.

## Build order, and how we'll know each step works

| Step | What gets built | Done when |
|---|---|---|
| 1 | **Bench power test,** on the breadboard, nothing printed. Battery → charger → switch → boost → PCA9685 → all 7 servos, with the XIAO and amplifier on pole 1. A test firmware loops walking and waving while Jarvis talks | 10 minutes of moving and talking with no XIAO reset, no protection cut-out and no buzz in the speaker |
| 2 | **Legs and pelvis** printed, with the battery and edge sensor in place and weights standing in for the head and arms | Walks 10 steps forward and turns without falling over. Told to walk toward the edge of your desk, it stops before the edge in 10 tries out of 10. It also stops in front of a book |
| 3 | **Head:** display, XIAO, camera window, microphone hole | The wake word, a camera look and the eyes all work with the head closed, and the head is still comfortable to touch after 30 minutes |
| 4 | **Torso, arms and neck;** everything together | A full conversation on battery in which Jarvis waves hello, turns its head and walks a few steps when asked |

Step 1 comes first because power is the part most likely to go wrong, and it needs no printing.

## Open questions

- **Walking or sitting:** this design walks. The alternative is legs that are fixed or only pose, which drops 4 servos and most of the power risk. I recommend walking, because XiaoZhi already has the moves.
- **The battery you already have:** type and size unknown.
- **Your desk's surface:** if it is dark or glossy, the edge sensor may give false alarms. Step 2 tests this.
- **The camera stack:** which way the camera faces compared with the header pins on the real stack. Test-fit before drawing the head.
- **Servo currents:** stall currents vary a lot between sources ([MG90S](https://components101.com/motors/mg90s-metal-gear-servo-motor), [SG90](https://protosupplies.com/product/servo-motor-micro-sg90/)). The bench test measures ours.
- **The boost board:** I found no independent test of the cheap "5 V 3 A" boost boards ([TPS61088 chip](https://www.ti.com/product/TPS61088)). The bench test checks the one we buy.
- **The speaker's thickness:** the listing doesn't give it. Measure the speaker before drawing the frame in the chest.

## Sources

- XiaoZhi's `otto-robot` and `electron-bot` boards, in the local copy at `~\esp\xiaozhi-esp32\main\boards\`.
- XIAO 5V pin on battery: [Seeed forum](https://forum.seeedstudio.com/t/voltage-of-5v-pin-when-only-connected-to-battery/291904), [pinout guide](https://esp32.co.uk/seeed-xiao-esp32-s3-pinout-battery-power-arduino-setup/).
- XIAO charging current: [Seeed wiki](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started).
- Servo specs: [MG90S](https://components101.com/motors/mg90s-metal-gear-servo-motor), [SG90](https://protosupplies.com/product/servo-motor-micro-sg90/).
- Charger protection cut-out: [DW01 notes](https://best-microcontroller-projects.com/dw01a.html).
- Boost chip: [TI TPS61088](https://www.ti.com/product/TPS61088).
- Display size: [Waveshare 1.28" LCD](https://www.waveshare.com/1.28inch-lcd-module.htm).
- Edge sensor: [Adafruit VL53L0X guide](https://learn.adafruit.com/adafruit-vl53l0x-micro-lidar-distance-sensor-breakout?view=all) (I2C address 0x29), [Pololu VL53L0X carrier](https://www.pololu.com/product/2490) (2.6–5.5 V), and on dark and shiny surfaces the [Pololu forum](https://forum.pololu.com/t/vl53l0x-gives-incorrect-reading-against-shiny-plastic/13107) and [ST forum](https://community.st.com/imaging-sensors-49/student-capstone-vl53l1x-vs-vl53l5cx-for-drop-off-detection-on-a-wearable-aid-for-blind-users-168773).

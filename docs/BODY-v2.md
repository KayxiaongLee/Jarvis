# Jarvis's body: design v2, the six-legged "spider"

Written 7 December 2026. This is a proposal and an alternative to [BODY.md](BODY.md) (the two-legged design), which stays as it is. Nothing has been bought or printed. A 3D model of the design is in [cad/](../cad/README-hexapod.md). All sizes, weights and currents below are my estimates, not measurements, and each one is marked where a test is meant to replace it.

## The short version

- **Shape:** a six-legged walker with a closed body: a hexagonal tray under a faceted dome, about 132 mm across the corners, with a boxy enclosed housing at each of the six corners for the leg servos. Each leg ends in a long curved claw. The feet land about 163 mm from the centre, so the whole robot spans about 33 cm (326 × 292 mm in the Blender model). That is wider than the 25 cm I first guessed.
- **Movement:** 18 MG90S servos, three per leg (swing, lift, reach). Two-servo legs can walk on flat ground but cannot reach up onto an object.
- **Gait:** tripod, so three feet are always on the desk. It turns on the spot by moving all six legs together, and it walks in any direction without turning first.
- **Senses:**
  - **Camera** (on the XIAO, at the front) spots that something is ahead and what kind of thing it is.
  - **Laser distance sensor** (behind a slot in the front wall, below the display) measures. It finds desk edges and the height of a step.
  - **Motion sensor** (a small MPU6050 board, recommended) reports the body's true tilt, so Jarvis knows its own pitch while tilting to look.
- **The goal:** walk across a desk, stop at its edge, and when it meets a step it can manage, measure it and walk over it without bumping into it. The first target is **one textbook, about 3 cm**. Two stacked textbooks (5–8 cm) are a later goal that needs bigger legs and stronger servos (see Scaling).
- **Biggest risks, in order:** servo torque (the closed shell makes the robot heavy, about 800 g), power (18 servos), and how well the laser can read a step's height.
- **What carries over from v1:** the XIAO, display, MAX98357A amplifier, speaker, laser sensor, 2-pole switch idea, the pin plan, and the Blender build script's method.
- **What is dropped from v1:** the neck, the two arms, the ankle and hip pairs of the biped.

## Build stages

We build this in two stages, so the mechanics can be tested before the styling is added.

**Stage 1: open frame (build and test first).** Two flat plates held apart by four standoffs, and legs made from flat plates (a U-shaped hip bracket, a femur link plate with a hooked ear, and a curved blade). Every servo is exposed and bolted where you can see it, so each joint can be watched, adjusted and swapped. Model: [cad/jarvis_hexapod_open.blend](../cad/jarvis_hexapod_open.blend), built by [cad/build_jarvis_hexapod_open.py](../cad/build_jarvis_hexapod_open.py).

Results of its last build (7 December, nominal sizes):
- **Collisions:** none at rest, through each leg's tested range (swing ±15°, femur −30° to +40°, tibia ±40°), with all six legs swinging together or the two tripods opposed, or in the step pose on a 30 mm book. Swing is limited to ±15° because at ±20° neighbouring legs meet when the two tripods swing against each other.
- **Parts:** 27 printed parts, all closed solids: the two plates (about 120 × 107 mm and 3 mm thick, as laid flat), 4 standoffs, the display bezel, display stand and XIAO tower, and for each leg a hip bracket, a femur plate and a blade. About 218 g of PETG or PLA (estimate, counting 85 % of the model's volume).
- **Mass:** about 688 g (estimate). The centre of gravity is at least 42 mm inside each tripod's triangle of feet.
- **Size:** the span is 296 × 216 mm and the height is 146 mm. The belly is 45 mm above the desk.
- **Servo load:** femur 1.56 kg·cm standing on three legs and 2.34 if only two carry the weight; tibia 0.6 and 0.89. Against an MG90S rating of about 1.8–2.2 kg·cm, that is workable standing but over the limit if two legs carry the body.
- **Fit:** the laser sensor sticks out 3 mm past the plate's front edge so it can see out; the display is level with the edge. Neither is a collision.

**Servo mounting and printing (stage 1).** Each servo's case passes through a cutout in its plate with 0.3 mm clearance each side, and its mounting flange sits against the back of the plate, held by two M2 self-tapping screws into 1.8 mm pilot holes. The coxa servos sit on the lower plate, the femur servos on the hip bracket's side plate, and the tibia servos on the femur plate. Every horn is bolted to its part through a centre hole and four ring holes. The plates and standoffs have M3 holes. The leg parts all lean outward from the body so neighbouring legs clear each other. The 2S charger board must be no wider than 20 mm to clear the front coxa servos.
- **Printer and filament:** Bambu Studio is set to a Bambu Lab H2S (0.4 mm nozzle, 340 × 320 × 340 mm bed) with Generic PLA. Every part fits the bed with room to spare.
- **Print-ready files:** `cad/hexapod_open_print/` has every part already lying in its printing position (thin plates flat, the hip bracket and standoffs as assembled, base down), in millimetres, ready to import into Bambu Studio. `cad/hexapod_open_stl/` has the same parts in assembled position.
- **Print the fit-test coupon first** (`00_servo_fit_test_coupon.stl`, a 3 mm plate, 132 × 76 mm). It has servo cutouts with 0.2, 0.3, 0.4 and 0.5 mm clearance (marked with 1 to 4 dots), servo boss holes at three sizes (the design value is the middle one), and rows of flange-pilot, M3, and horn-centre holes at three sizes each. Fit a real servo, boss, horn and screws, pick the sizes that work, and tell me; I'll change the numbers in the script and re-export.
- **PLA warning:** the design notes assumed PETG. PLA is fine for this mechanics test, but thin PLA plates are brittle, they can creep under a servo's steady load, and PLA softens at about 55–60 °C. Print the plates and leg plates with 4 wall loops and 30 % or more infill instead of the preset's 2 loops and 15 %.

**Stage 2: enclosed (the upgrade).** The closed hexagonal tray, faceted dome, boxy leg housings and thick claws described in the rest of this document. It is the better-looking version and it weighs about 800 g, so it needs the stage 1 tests, and probably stronger lift servos, first. Model: [cad/jarvis_hexapod_enclosed.blend](../cad/jarvis_hexapod_enclosed.blend).

The sections below describe stage 2 unless they say otherwise. The electronics, power, pins, software and build order are the same for both.

## Look

The style comes from three images you sent on 7 December: a printed hexapod in a video (a flat hexagonal body with a dome, enclosed leg housings and curved claws), a close photo of a similar printed hexapod, and a CAD figure of a plate-built one. I only know what the images show, not their sizes, servo types or makers, so they are style references only. The model is drawn from scratch.

![The Blender model, front-left view](../cad/hexapod_enclosed_renders/hexapod_3q.png)

What follows the reference:
- **A closed hexagonal body** under a **faceted dome**: six sloped facets rising to a flat hexagonal top. It is matte black.
- **Every leg mechanism is enclosed.** At each corner there is a boxy housing with rounded edges for the coxa servo (part of the body), a second box for the femur servo, and a third box for the tibia servo. Only the horns and the claw show.
- **A long, thick, curved claw** on each leg, with a rounded head and a pointed tip.
- **A wide stance.** The feet land well outside the body: about 326 mm across against 132 mm for the body.
- **A thin antenna on top.**

What is ours, kept from the sketch you liked: the round display and the camera on the front, the laser sensor below them, and the speaker firing up through slots in the top.

Where it differs from the reference, and why:
- **The dome is taller than the reference's.** The body is 71 mm tall (from the belly to the top of the dome), about half its width. The reference body looks flatter. The reason is the 1.28" display, whose 32 mm visible circle needs a facet about 41 mm long. A flatter dome would not fit it.
- **The camera sits in a small pod on top of the dome,** in front of the antenna. The XIAO's camera is fixed to its board, and the board needs more height than the facet beside the display allows.
- **The leg housings all lean the same way,** so the top view looks like a pinwheel. In the reference photo they look mirrored left to right. Mirroring made the front pair's housings touch in the first try, so I used the pinwheel. It could be revisited with narrower housings.

## What it does

### Walking and edges

1. It walks a tripod gait at roughly 3–5 cm/s (a guess).
2. Before every step, the laser sensor, tilted about 25° down at the front and about 60 mm above the desk, should read the same distance (about 14 cm along the beam, landing about 13 cm ahead). The firmware learns the normal reading on its first walk.
   - **Much longer or nothing:** the desk ends ahead. Stop and tell the brain.
   - **Much shorter:** something is ahead. Go to the step routine below.
   - **Unclear:** stop. A false alarm only makes it stand still.
3. Walking backward is blind, so it is limited to a step or two, and it turns around instead.

### Meeting a step

1. **Stop** about 8 cm short of it (the exact distance comes from the leg test).
2. **Look:** the camera frame says "an object ahead, flat-topped". This is a sanity check only; one low-resolution lens cannot tell how tall it is.
3. **Tilt and measure:** the body pitches nose-up in small steps, using the legs (front legs lower, rear legs push up). At each step the laser reads a distance, and the motion sensor gives the true pitch.
   - While the beam hits the step's front face, the reading is short.
   - The pitch at which the beam clears the top edge, and the reading just before it, give the height of the top edge (basic trigonometry from the sensor's known height).
4. **Decide:**
   - **Height ≤ 3 cm (the first target):** climb it.
   - **Taller:** do not try. Tell the brain "too tall", and walk round it or stop.
5. **Climb:** the body rises so its belly clears the top by at least 1 cm. The front legs reach up and place their feet on top with at least 1 cm of lift margin, the weight shifts onto them, and the middle and rear pairs follow, one tripod at a time. It walks across, and steps down the same way in reverse. The step down is checked with the laser too, because it is also an edge.
6. **If anything looks wrong** (the reading jumps, the motion sensor shows a tilt that's too large, or a servo stalls), it stops, lowers the body and tells the brain.

Steps "sized to the robot" work the same way: a printed step of 2–3 cm is the easiest test object, because its height is known exactly.

## Parts

### Already have

The XIAO ESP32-S3 with the Sense board (camera, microphone, antenna, heatsinks), the 1.28" round display, the breadboard and jumper wires.

### Carried over from v1's "To buy" list

MAX98357A amplifier, the 3525 box speaker, the VL53L0X laser board (see the note after this table), 2-pole round switch, 1000 µF capacitors (now 3), M2 screws, silicone wire, heat-shrink, grip pads.

### New or changed

| Part | Qty | What to look for | Notes |
|---|---|---|---|
| MG90S servo (180°, metal gears) | 18, plus 2 spare | Same as v1: 180° positional, not "360°" | v1's SG90s and the neck servo are no longer needed |
| PCA9685 servo board | 2 | Same board as v1 | The second one needs its A0 jumper soldered, so it answers at address 0x41 instead of 0x40 |
| 18650 cell | 2 | A matched pair, ideally from the same order | The trust problem from [parts-shortlist.md](parts-shortlist.md) is now twice as big; test both on arrival |
| 2S charger and protection board | 1 | USB-C in, 2 cells in series (8.4 V full), protection rated 10 A or more | **Not yet researched.** The TP4056 board from v1 cannot do two cells in series |
| Servo regulator | 1 | A step-down (buck) board, adjustable, set to 6.0 V, rated 5 A or more continuous | **Not yet researched.** A 3 A board will run out of power during a climb |
| Logic regulator | 1 | A small 5 V buck, 1–2 A, for the XIAO and the amplifier | Replaces v1's "XIAO from its own battery pads" |
| Motion sensor | 1 | A GY-521 board (MPU6050), I2C, address 0x68 | Recommended, not essential for the flat walk |

**On the laser sensor:** the VL53L0X looks through a cone about 25° wide, so near a step's edge it reads whichever surface is nearest in that cone, which blurs the edge. The VL53L1X, which is sold on the same-looking board, can narrow its view. If it does what I remember (I haven't checked its datasheet), it is the better sensor for measuring steps. Decide this after the sensor test in step 4 below, and buy both if it is cheap (they were about ¥4–5 each in the shortlist).

### Dropped from v1

The neck servo and the PH2.0 neck connector, v1's servo list (4 MG90S and 3 SG90, replaced by the 18 MG90S above), the TP4056 charger and the 5 V boost board. The two 100 kΩ resistors stay for the battery reading, but sit on the body, not in a head.

### Rough cost

About **¥250–350**, against about ¥190 for v1. This is an estimate, not a price check.
- 20 MG90S (18 plus 2 spares) at the shortlist's ¥6.85 each: about ¥137. This assumes the cheapest option's price holds, which the shortlist says to check.
- Second PCA9685 (about ¥10) and second cell (about ¥14–25).
- 2S charger board, buck boards and the motion sensor: not priced, a guess of ¥30–60 together.
- Everything carried over from v1, at the shortlist's prices: about ¥50–80.

## Body layout

Left, right, front and back below mean Jarvis's own.

- **Tray (printed part 1):** a hexagonal tray with rounded corners, 132 mm across the corners, a 3 mm floor and 1.6 mm walls up to 75 mm. The underside of the floor is 45 mm above the desk. At each corner a boxy pocket sticks out to 72 mm from the centre; it holds the coxa servo, which stands upright with its shaft pointing down through the floor. The pocket's inner end is open to the inside of the tray. Slots in the front wall let the laser sensor see out and the charger's USB-C port reach the edge.
- **Inner deck (part 2):** a 2 mm plate on top of the tray's walls, with six holes for wires. It splits the body into a lower chamber and the dome chamber.
- **Lower chamber (floor to 75 mm):** the two 18650 cells lying side by side along the left-right axis, the 2S charger at the front, and at the rear the logic buck with the amplifier and the motion sensor stacked on it. The six coxa servos stand in the corner pockets. The laser sensor sits behind the front slot, tilted 25° down.
- **Dome (part 3):** six sloped facets from 77 mm up to a flat top at 116 mm, with 1.6 mm walls. The dome chamber holds the two PCA9685 boards and the servo buck on the deck, and the speaker under the top, with slots in the top above it. The round display sits behind a window in the front facet, and the round power switch behind a hole in the rear-right facet.
- **Camera pod (part 4):** a small rounded box on top of the dome, near the front, holding the XIAO and Sense board upright. The lens looks forward through a round window. The XIAO's own USB-C port is reachable through a slot in the pod's roof for flashing. The Wi-Fi antenna stands on top of the pod.
- **Face:** the display window is in the front facet. The laser sensor is below it, in the front wall.
- **Microphone:** it is on the Sense board inside the pod. It will need a small hole in the pod, which isn't modelled.
- **Heat:** the XIAO is in a small closed pod with little air. Check its temperature after 30 minutes with the camera and Wi-Fi on, and add vent slots if it is warm.
- **Fit, from the Blender model:** with every board at its listed or guessed size, nothing collides and nothing hangs over the body outline. The sizes of the servo buck, logic buck, 2S charger and speaker thickness are guesses, so measure them when they arrive.
- **Legs (parts 5 to 22):** one at each corner, 60° apart. The coxa servo's horn is under the floor, and it carries a hip housing: a closed box that swings with the coxa servo and holds the femur servo sideways. The femur servo's horn is bolted to a knee housing, a second closed box on the outside of the first. It holds the tibia servo and swings up and down with the femur servo. The tibia servo's horn is bolted to the claw, which sits between the two boxes' side. Femur axis to tibia axis is 42 mm, the claw is about 65 mm long in a straight line, and the feet land about 163 mm from the centre.

## Legs and scaling

The leg segment lengths are the one setting that decides how tall a step the robot can climb. They go into the Blender build script as numbers, as the v1 sizes do.

| | First target | Later goal |
|---|---|---|
| Step height | about 3 cm (one textbook, or a printed step) | 5–8 cm (two textbooks stacked) |
| Femur + tibia | about 4 + 6.5 cm | about 7 + 8 cm |
| Servos | MG90S | Stronger servos such as MG996R, about 55 g each (about 1 kg for 18) |
| Total span | about 33 cm | about 40 cm |
| Weight | about 800 g (Blender estimate) | well over 1 kg |

- **The ground clearance** has to beat the step: a standing belly height of about 45 mm clears a 30 mm book by 15 mm, and the body rises further for the climb.
- **If the first target works,** the second needs new legs, stronger servos, a bigger battery and a sturdier body. The electronics approach (two PCA9685 boards, a 2S pack, a buck board) carries over, but the servo supply would need to rise from 6 V and 5 A to something larger.

### Torque, the part most likely to go wrong

Rough sums for the first target, with an 806 g robot (the Blender model's estimate, which includes about 336 g of printed shell) and an MG90S rated about 1.8–2.2 kg·cm:

| Case | Load on one lift servo |
|---|---|
| Standing on 3 legs, foot 6.8 cm out from the femur axis | about 1.8 kg·cm, at the rating |
| Standing on 3 legs, foot about 9 cm out (stretched) | about 2.4 kg·cm, over the rating |
| Carried by only 2 legs, foot 6.8 cm out | about 2.7 kg·cm, over the rating |

- **The closed shell makes this worse than the open-plate version.** The printed shell is about 336 g, against about 196 g for the open-plate version when both are counted the same way. I also now count 85 % of the model's volume instead of the 60 % I used for the flat plates, because thin plastic prints almost solid. The earlier 610 g was too low for that reason.
- A servo held near its rated torque gets hot and may stall. At 1.8 kg·cm just standing, the MG90S has no margin for climbing.
- **Fallbacks:** stronger servos for the six lift joints (a servo of the MG996R class is rated around 10 kg·cm but is about 40 × 20 × 43 mm and 55 g, so the housings would have to grow; I haven't checked its specification), a lighter body (thinner or smaller shells, or a flatter dome), or moving the feet in closer to the body so the lever is shorter. The one-leg test in step 1 decides which.

## Power

The idea is the same as v1's, with a bigger supply: two branches that meet only at the battery, so the servos' surges cannot reset the XIAO or crackle the speaker.

1. **Two 18650 cells in series** (7.4 V nominal, 8.4 V full) feed the 2S charger and protection board, which charges them over USB-C with the power switch off.
2. **A 2-pole switch** splits the power:
   - **Pole 1, brain and voice:** the small 5 V buck, feeding the XIAO (through its 5V pin) and the amplifier.
   - **Pole 2, muscles:** the 6 V, 5 A buck, feeding both PCA9685 boards.
3. **One thing to check before wiring:** v1 relied on the XIAO's battery pads, which don't work with a 2-cell pack. Feeding its 5V pin from the buck is the usual alternative, but I haven't checked what happens when USB is also plugged in for flashing. Test with the switch off and USB only, then on with USB, before connecting servos.
4. **Capacitors:** a 1000 µF electrolytic on each PCA9685's power terminal, and one at the servo buck's output.
5. **Grounds:** every ground ends at one point on the charger board's output, so servo current never flows through the XIAO's ground wire.
6. **Battery reading:** a two-resistor divider on D9, as in v1. With 8.4 V full, the divider's ratio has to be recalculated so D9 stays under 3.3 V.

### Current budget

Estimates only. Step 1 measures the real figures.

| Load | Usual | Short peaks |
|---|---|---|
| XIAO with Wi-Fi, camera, display | 0.1–0.2 A at 5 V | about 0.35 A |
| Amplifier and speaker | about 0.1 A | about 0.6 A |
| 18 servos holding still | about 0.2 A | |
| Walking, tripod gait | about 2.5–3.5 A at 6 V | about 5–6 A |
| Climbing | not estimated | likely above walking |

- The servo side runs at 6 V but the battery is at about 7.4 V, so the cells supply less current than the servos draw (roughly 3 A usual and 5 A at the peaks, after the buck board's losses). The 25R cell is rated far higher than that; the protection board's cut-out is what to check.
- **Battery life:** two 2500 mAh cells in series hold about 18 Wh. Mostly standing and talking (about 2–3 W): roughly 6–9 hours. Walking constantly (about 20 W): under an hour. These are rough.

## Pins

The same as v1, since the legs go on the I2C wires and need no direct pins.

| XIAO pin | GPIO | Use |
|---|---|---|
| D0 | 1 | Display RST |
| D1 | 2 | Display CS |
| D2 | 3 | I2C clock: both PCA9685 boards, the laser sensor and the motion sensor |
| D3 | 4 | Display DC |
| D4 | 5 | I2C data (same devices) |
| D5 | 6 | Amplifier DIN |
| D6 | 43 | Amplifier BCLK |
| D7 | 44 | Amplifier LRC |
| D8 | 7 | Display SCL |
| D9 | 8 | Battery level (analog) |
| D10 | 9 | Display SDA |

The microSD card has to stay out, because D9 is also its data line (as in v1).

## Software

These come after the hardware and are not part of this design.

1. **Board definition:** as v1 (servo boards on I2C, battery level on D9), plus two more devices on the same wires.
2. **Gait and leg kinematics:** new code. XiaoZhi's Otto moves are for two legs and do not cover this. I would write inverse kinematics for one three-joint leg, then a tripod gait on top, running on the XIAO at about 50 updates a second, with all 18 channels sent to the two boards in one transfer each (about 1–2 ms at 400 kHz).
3. **Tool for the brain:** a small set of calls (walk, turn, stop, tilt, "look at the step and climb it if it is under the limit"), offered through XiaoZhi's tool mechanism the way the camera is.
4. **Step routine:** the measure-and-decide sequence above, with the height limit as a setting.
5. **Edge check before every step,** as v1.
6. **Laptop side:** the camera frames go to the brain as now. The brain can say "there's a book ahead", but the walking and climbing logic stays on the XIAO, because the laptop link is too slow to balance with.

## 3D model

The stage 2 model is built in Blender 5.3 by [cad/build_jarvis_hexapod_enclosed.py](../cad/build_jarvis_hexapod_enclosed.py); see [cad/README-hexapod.md](../cad/README-hexapod.md) for how to open, pose and rebuild it. It models the 22 printed parts, the 18 servos with their horns, and every bought part at its listed or guessed size. The sizes are at the top of the script.

![Inside the dome chamber, with the dome and pod hidden](../cad/hexapod_enclosed_renders/hexapod_inside_dome.png)

Results of the last build (7 December, with the nominal sizes):
- **Collisions:** none at rest, none through each leg's tested range (swing ±20°, femur −30° to +40°, tibia ±40°), none with all six legs swinging together or with the two tripods in opposition, and none in the step pose with the front feet on a 30 mm book.
- **Mass:** about 806 g, with the printed parts about 336 g (estimates).
- **Balance:** the centre of gravity is 62 mm up and at least 80 mm inside the edges of each tripod's three feet.
- **Servo load:** femur 1.8 kg·cm standing on three legs and 2.7 kg·cm if only two carry the weight; tibia 0.7 and 1.1 kg·cm (see the torque section).
- **Size:** the span is 326 × 292 mm. The dome's top is 116 mm up, the pod's top 145 mm and the antenna's top 175 mm. The belly is 45 mm above the desk, which clears a 30 mm book by 15 mm.
- **Printable:** all 22 parts are closed solids with no open edges.

The checks found a few problems on the way, all fixed in the script: the claw touching the tibia horn, the display's lower edge touching the deck, two boards touching each other, and the power switch hitting the servo buck.

## Printing

- **Printed parts, 22:**

  | Part | Qty | Size (mm) | What it does |
  |---|---|---|---|
  | Base tray | 1 | 144 × 134 × 30 | The body's floor, walls and six corner pockets for the coxa servos |
  | Inner deck | 1 | 126 × 110 × 2 | Splits the body into a lower chamber and the dome chamber, and carries the servo boards |
  | Dome | 1 | 130 × 114 × 39 | The faceted lid, with the display window, speaker slots and switch hole |
  | Camera pod | 1 | 28 × 24 × 29 | Holds the XIAO and its camera on top of the dome |
  | Hip housing | 6 | 75 × 27 × 32 | A closed box under each coxa servo's horn, holding the femur servo |
  | Knee housing | 6 | 64 × 27 × 34 | A closed box on the femur servo's horn, holding the tibia servo |
  | Claw | 6 | 44 × 8 × 73 | The curved shin and foot, bolted to the tibia servo's horn |

- **Fit:** print a servo-pocket test piece first, as v1: the servo bodies are about 22.8 × 12.2 mm, with 0.2–0.3 mm clearance. The walls are 1.6 mm, about four lines of a 0.4 mm nozzle.
- **Material:** PETG if you have it, matte black. TPU or silicone pads for the claw tips if they slip.
- **Size:** the base tray is about 144 × 134 mm, so the printer bed needs at least about 150 mm each way. Every other part is smaller.
- **Splitting:** the housings are closed boxes, so each is best printed in two halves (split along its mid-plane) and glued or screwed. The model shows them whole.

## Build order and how we'll know each step works

| Step | What gets built | Done when |
|---|---|---|
| 1 | **One leg and the power on the bench:** three servos on one PCA9685, the 2S pack, charger and buck board, with a weight of about 270 g (the share of one leg, 806 g / 3) hung on the foot | The leg holds the weight for 5 minutes with no stall, the servos stay under about 60 °C, and the leg lifts the weight 3 cm. Currents are measured and written into the table above |
| 2 | **All 18 servos moving, nothing printed:** the servos on both boards, tripod gait running in the air, XIAO and amplifier on pole 1, talking at the same time | 10 minutes with no XIAO reset, no protection cut-out and no buzz in the speaker |
| 3 | **Body and legs printed;** walking on the flat | 10 steps straight, a 90° turn within ±20°, and a stop before the edge of your desk in 10 out of 10 tries |
| 4 | **Step measuring, no climbing:** the body tilts and the laser reads three known steps (printed 2, 3 and 4 cm) | The height comes out within ±5 mm on 9 out of 10 tries at each height. If not, try the VL53L1X or use the camera to help |
| 5 | **Climb one 3 cm step,** then one textbook | 8 out of 10 climbs without the body or the feet touching the step on the way. A 6 cm stack is refused 10 out of 10 times, and it walks round or stops |
| 6 | **Everything together:** a full conversation on battery in which Jarvis walks, turns, stops at the edge and climbs when asked | Done as in v1's step 4 |

Steps 1 and 2 come first because power and torque are what is most likely to fail, and neither needs any printing.

## Open questions

- **Does the MG90S have the torque?** With the closed shell, no: the sums above put it at or over the rating even when standing. Step 1 measures it, and stronger lift servos or a lighter body are the fallbacks.
- **Can the laser read a step's height well enough?** The 25° view blurs the edge. Step 4 decides, and the VL53L1X may be the fix.
- **The 2S charger and the 6 V, 5 A buck:** I haven't searched for either yet, or checked what the shops sell.
- **The two 18650 cells:** no trusted listing yet (see the shortlist).
- **The XIAO on a 5 V feed:** check what happens with USB plugged in as well (power section, point 3).
- **Body weight:** the Blender model puts it at about 806 g, of which the printed parts are about 336 g. The printed figure assumes 85 % of the model's volume prints as plastic, and is the biggest unknown.
- **The speaker's thickness:** the listing doesn't give it, as in v1.
- **Gait code:** this is the largest piece of new software, with nothing to copy from XiaoZhi.

# Jarvis body: parts shortlist

What to look for, what to avoid and what to check when each part arrives, for the six-legged design in [BODY-v2.md](BODY-v2.md). The full list of parts and what each does is in [PARTS-v2.md](PARTS-v2.md). Nothing has been bought.

Prices are rough figures from one browsing session on 6 December 2026 (the cheapest option shown, free shipping). They are not confirmed: check the price of the exact option before paying.

## Servos and servo board

### MG90S micro servo (18, plus 2 spare)
- **Price:** about ¥6.85 each at the cheapest option, so about ¥137 for 20.
- **Get:** 180° positional servos with metal gears, sold as "MG90S".
- **Avoid:** the "360°" option that is often sold in the same listing. It spins round and can't hold a position.
- **Watch for:** generic clones with the same case size, about 22.8 × 12.2 mm. Check the case against the printed pocket before printing everything.
- **Check on arrival:** that the gears are metal (a magnet sticks to them) and that every servo holds a position.

### PCA9685 16-channel servo board (2)
- **Price:** about ¥10 each.
- **Get:** the common blue board with 16 three-pin servo headers in colour-coded groups, a green V+ screw terminal and a 6-pin I2C header.
- **Avoid:** listings titled as a "replacement" for the PCA9685, which use a different chip.
- **Check on arrival:** the second board needs its A0 jumper soldered so it answers at address 0x41.

## Power

### 18650 Li-ion cell (2, a matched pair)
- **Price:** about ¥14–31 each.
- **Get:** 2500 mAh or more, rated for high current (10 A or more), with solder tabs.
- **Avoid:** fake cells. The market is full of them: anything under about ¥5, or claiming 3000 mAh or more at a low price, is fake.
- **Not settled:** I found no seller I would trust. Treat any cell as "test on arrival, return if it fails". If you want certainty, ask whether your department has a trusted battery source.
- **Check on arrival:** a real 25R-class cell weighs about 45 g, the print is crisp with a date or batch code, and a capacity test lands near 2,500 mAh.
- **Solder tabs:** if the cell has none, don't solder onto it. Have tabs spot-welded, or use a holder.

### 2S USB-C charger and protection board (1)
- **Not researched.** It must charge two cells in series (8.4 V full) over USB-C and cut the power on over-discharge, overcharge or a short, with a cut-out of 10 A or more.

### Servo regulator, 6 V and 5 A or more (1), and logic regulator, 5 V and 1–2 A (1)
- **Not researched.** The servo regulator must be adjustable and handle 5–6 A peaks. Avoid small 3 A boards.

### Power switch, round rocker, 2-pole, 4-pin, 20 mm (1)
- **Price:** about ¥3.
- **Get:** a round 20 mm rocker marked for 6 A or more, with "双组" (two poles) in the name.
- **Avoid:** lit rockers where "4-pin" means one switching pole plus two pins for a mains lamp. The lamp also won't light at battery voltage.

### Capacitors, 1000 µF, 10 V or more (3), and resistors, 100 kΩ (2)
- **Price:** about ¥1.3–1.9 for the capacitors and about ¥1.7 for the resistors.
- **Not checked** beyond the price. For the resistors, choose the 100K option.

## Brain, senses and voice

### MAX98357A I2S amplifier (1)
- **Price:** about ¥5.
- **Get:** the standard blue breakout with the speaker + and − pads and a 7-pin header.

### Speaker, "3525" box, 4 Ω 3 W (1)
- **Price:** about ¥3.
- **Get:** the 4 Ω 3 W option, not 8 Ω 2 W. It is a 35 × 25 mm speaker already sealed in its own box, with a 2-pin plug that gets cut off.
- **Check on arrival:** the thickness is not on the listing. Measure it, because the dome chamber and the model assume 10 mm.

### VL53L0X laser distance sensor (1)
- **Price:** about ¥4–5.
- **Get:** the small board with VIN, GND, SCL, SDA, GPIO1 and XSHUT pins.
- **Watch for:** the same black board "VL53L0/1XV2" is sold with either a VL53L0X or a VL53L1X chip fitted, so check which one arrives.
- **Avoid:** the "GY-53", a different module with its own microcontroller that talks over serial, not I2C.
- **Check on arrival:** both chips answer at I2C address 0x29. On a VL53L0X, register 0xC0 reads 0xEE. A VL53L1X doesn't answer that way.

### Motion sensor, MPU6050 on a GY-521 board (1)
- **Not researched.** About ¥8 is a guess.

## Wiring and hardware (not checked beyond the price)
- **Silicone wire, 26 AWG for power and 28–30 AWG for signals:** about ¥3–20. A boxed assortment is the easiest way to get both gauges.
- **Heat-shrink tubing assortment:** about ¥9.
- **M2 self-tapping screws:** about ¥3. Check that the set is self-tapping and includes 5–10 mm lengths. Some similar sets are countersunk machine screws.
- **Silicone grip pads with adhesive backing:** about ¥3. Cut them to the shape of the claw tips.

## Estimated total

About ¥250–350 for the hexapod, against about ¥190 for the dropped two-legged design. The range is wide because the three power boards and the motion sensor have no prices yet.

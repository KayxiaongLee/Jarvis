# Jarvis's body in Blender (two-legged design, dropped)

> **Dropped on 7 December 2026.** This is the model of the two-legged design. The six-legged design replaced it: see [README-hexapod.md](README-hexapod.md). It is kept as a record.

A 3D model of the walking body described in [docs/BODY.md](../docs/BODY.md): the 14 printed parts, plus stand-ins for every bought part at its listed size. All sizes are in millimetres.

| File | What it is |
|---|---|
| `build_jarvis_body.py` | The script that builds everything. Change a number in it and rebuild; don't edit the meshes by hand |
| `jarvis_body.blend` | The model, ready to open in Blender 5.3 |
| `stl/` | One STL file per printed part, in assembled position |
| `renders/` | Pictures: the outside, a cutaway with the front halves hidden, and a posed view |
| `check_report.json` | Results of the fit and movement checks from the last build |

## Opening and posing it

Open `jarvis_body.blend` in Blender. The collections are:
- **Printed parts:** the 14 parts to print.
- **Electronics:** the boards, battery, speaker, switch and sensor, at their listed sizes.
- **Servos and horns:** the 7 servos and their horns.
- **Joints:** one arrow per servo axis.
- **Reference:** the desk, the edge sensor's beam, and the eyes on the display.

To move a joint, select its arrow in the **Joints** collection and rotate it. For example, select "Joint shoulder R", press R, then X, then type -120 to raise the right arm. Each joint can only turn about its own axis, within the range the checks below cleared. Select "Jarvis (move me)" to move the whole robot.

## Rebuilding

From the project folder:

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background --factory-startup --python cad/build_jarvis_body.py -- --out cad/jarvis_body.blend --check --report cad/check_report.json --stl cad/stl --render cad/renders
```

It takes about 20 seconds. The script stops with a message if a wall gets thinner than 1 mm at a rounded corner.

## What the checks test

Every build can check:
- **Collisions at rest:** every printed part, board, servo and horn against every other.
- **Movement:**
  - the head turned ±70°;
  - each arm from 150° forward-and-up to 30° back;
  - each ankle tilted ±30°;
  - the hips swung ±30°: one leg alone, both legs the same way, and both legs in opposite directions;
  - four walking poses, with the legs swung 25° and the feet tilted 20°.
- **Watertight parts:** each printed part is a closed solid that a slicer will accept.
- **Balance:** the estimated weight and centre of gravity, measured against the area the feet cover.

Results of the last build:
- **No collisions,** at rest or in any tested pose, except one: the feet touch when both legs swing toward each other by 20° or more. Two of XiaoZhi's Otto moves (`Jitter` and `AscendingTurn`) do that, so the firmware has to keep opposite swings within 15°.
- **All 14 printed parts are watertight.**
- **Weight:** about 370 g in total, an estimate.
- **Balance:** the centre of gravity is 89 mm up and well inside the feet, with at least 24 mm to spare in every direction.
- **Ankle load:** standing on one foot puts about 0.8 kg·cm on an ankle servo, against an MG90S's rated 1.8–2.2 kg·cm. That's more than twice the load needed.
- **Edge sensor:** it sits 56 mm up, and its beam lands on the desk 51 mm in front of the toes.

## Before printing

The bought parts are modelled from listings and datasheets, not measurements. When they arrive, measure these and change the numbers at the top of the script:
- **Servos:** body, tab and shaft position. The chosen "MG90S" is the shop's own DCM-90S.
- **Speaker:** its thickness. The listing doesn't give it, and the model assumes 10 mm.
- **Boost board:** its size. The listing doesn't give it, and the model assumes 29 × 18 × 8 mm.
- **Display:** the module's outline, and where its pin tab sits.
- **XIAO and camera:** the XIAO + Sense stack, and which way its camera faces compared with the header pins.
- **Switch and sensor:** the round switch's depth behind the panel, and the sensor board.

Then print a servo-pocket test piece to tune the clearances, which are 0.2 mm in the model.

The STL files are in assembled position, so turn each part to a good printing position in the slicer:
- torso and head halves lying on their flat split face;
- feet, shelf and leg caps flat;
- legs upright;
- arms on their side.

## Not modelled yet

- A bracket for the edge sensor. In the model it floats at its 45° angle.
- Clips for the XIAO. Only the two side rails are modelled.
- A screw post for the boost board and amplifier. They sit on the shelf and are meant to be stuck down with double-sided tape.
- Cable clips and wire routing. Only the holes for the wires are modelled.
- The servo horns are modelled as plain 20 mm discs. Check the screw holes against the real horns.

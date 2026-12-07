# Jarvis's six-legged body in Blender

3D models of the design in [docs/BODY-v2.md](../docs/BODY-v2.md). Each has its printed parts, the 18 servos with their horns, and every bought part at its listed or guessed size. All sizes are in millimetres. The older two-legged model is described in [README.md](README.md).

There are two stages, each with its own script, model, STL folder, renders and report:

| | Stage 1: open frame (test the mechanics) | Stage 2: enclosed (the upgrade) |
|---|---|---|
| Script | `build_jarvis_hexapod_open.py` | `build_jarvis_hexapod_enclosed.py` |
| Model | `jarvis_hexapod_open.blend` | `jarvis_hexapod_enclosed.blend` |
| STL files | `hexapod_open_stl/` (27, assembled position) and `hexapod_open_print/` (27 parts lying flat, ready for Bambu Studio, plus a fit-test coupon) | `hexapod_enclosed_stl/` (22) |
| Renders | `hexapod_open_renders/` | `hexapod_enclosed_renders/` |
| Check report | `hexapod_open_check_report.json` | `hexapod_enclosed_check_report.json` |
| Look | Flat plates, flat-plate legs, every servo exposed | Closed hexagonal tray under a faceted dome, boxy leg housings, thick claws |
| Mass (estimate) | about 663 g | about 806 g |

The text below applies to both; where they differ, the file names above say which is which. In the rebuild command, swap the script and output names to match the stage.

## Axes and numbering

+Z is up, the robot faces +Y (the display is on the dome's front facet) and +X is Jarvis's right. Leg `k` sits at the body corner 60 × k degrees from +X: legs 1 and 2 are the front legs, 0 and 3 the middle legs, and 4 and 5 the rear legs. Tripod A is legs 0, 2 and 4, and tripod B is legs 1, 3 and 5. All six legs lean the same way (the housings sit on the counter-clockwise side of each leg's line).

## Opening and posing it

Open the `.blend` file for the stage you want in Blender. The collections are Printed parts, Electronics, Servos and horns, Joints, and Reference (the desk, the 30 mm textbook, and the laser beam). The textbook is hidden until you show it.

Each leg has three joints in the **Joints** collection: "Joint coxa k", "Joint femur k" and "Joint tibia k". To move one, select its arrow and rotate it about its own Z axis (press R, Z twice for the local axis, and type an angle). The joints are chained, so moving a coxa joint carries the whole leg. Select "Jarvis hexapod (move me)" to move the whole robot.

The script's `set_leg()` takes lift angles with up as positive, and can place a claw tip at a given (radius, height) with `foot=(r, z)`.

## Rebuilding

From the project folder:

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background --factory-startup --python cad/build_jarvis_hexapod_open.py -- --out cad/jarvis_hexapod_open.blend --check --report cad/hexapod_open_check_report.json --stl cad/hexapod_open_stl --render cad/hexapod_open_renders
```

Add `--print cad/hexapod_open_print` to export the print-ready files (stage 1 only). The checks, STL export and renders make the build slower. Leave out `--check`, `--stl` and `--render` for a quick rebuild.

## What the checks test

- **Collisions at rest:** every printed part, board, servo and horn against every other. Parts that are meant to touch (the deck on the tray, the dome on the deck, the camera pod on the dome) are skipped.
- **Movement:** legs 0 and 1 one joint at a time (coxa ±20°, femur −30° to +40°, tibia ±40°); all six coxa joints swinging the same way; and the two tripods swinging in opposition.
- **Step pose:** the two front claws raised onto a 30 mm book.
- **Balance:** the estimated weight and centre of gravity, measured against the triangle of feet for each tripod.
- **Servo load:** the weight share times the lever from each joint's axis to the foot.
- **Fit:** whether any board hangs over the body outline.
- **Printable parts:** each part is a closed solid.

Printed-part mass counts 85 % of the model's volume at PETG's density, because the thin walls print almost solid.

## Before printing

The bought parts are modelled from listings and datasheets, and some sizes are guesses: the servo buck, the logic buck, the 2S charger and the speaker's thickness. When the parts arrive, measure them and change the numbers at the top of the script, then rebuild and read the report again.

## Not modelled yet

- Screws, nuts and the holes for them, and the seams where the housings split into halves for printing.
- Screw posts or foam-tape pads for the boards, and clips for the cells and the display.
- Wiring and cable routing. Only the parts are modelled.
- Vent slots, and a small hole in the camera pod for the microphone.
- The servo mounting holes in the housing walls (there are boss holes only).

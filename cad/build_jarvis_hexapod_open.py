"""Build Jarvis's six-legged body, OPEN-FRAME version (stage 1, the mechanics test build).

Two flat plates with standoffs, and legs made from flat plates: the servos are exposed and bolted
to the body and to each other, so every joint can be seen, tested and adjusted. The enclosed
version (hexagonal dome, boxy housings) is build_jarvis_hexapod_enclosed.py and is stage 2.
Docs: docs/BODY-v2.md.

Run from the project folder:
    blender --background --factory-startup --python cad/build_jarvis_hexapod_open.py -- \
        --out cad/jarvis_hexapod_open.blend [--check] [--report cad/hexapod_open_check_report.json] \
        [--stl cad/hexapod_open_stl] [--render cad/hexapod_open_renders]

Everything is in millimetres (1 Blender unit = 1 mm). Bought parts use nominal datasheet
sizes; measure the real parts and change the numbers in section 1 before printing.

Axes: +Z up, the robot FACES +Y (display, camera and laser are on the +Y side) and +X is
Jarvis's right. Leg k sits at the plate corner at angle 60*k degrees from +X, so legs 1 and 2
are the front legs, 0 and 3 the middle legs, 4 and 5 the rear legs.
"""
import bpy, bmesh, math, sys, os, json, struct, argparse
from math import radians, sin, cos, atan2, acos, hypot, sqrt
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

# ----------------------------------------------------------------------------------
# 1. Bought parts: nominal sizes. MEASURE THESE when the parts arrive.
# ----------------------------------------------------------------------------------
SERVO = dict(L=22.8, W=12.2, H=22.7, shaft_from_end=5.9,
             tab_span=32.2, tab_t=2.5, tab_from_face=4.3,
             boss_r=5.9, boss_h=4.0, spline_r=2.4, spline_h=3.0)
HORN = dict(r=10.0, t=2.0, gap=0.2)
DISPLAY = dict(glass_r=17.8, glass_t=2.4, pcb_r=19.25, pcb_t=1.6)
XIAO = dict(w=17.8, h=21.0, boards_t=8.5, cam=8.5, cam_t=6.4)
PCA = dict(x=62.5, y=25.4, t=1.6, headers_h=8.5)
CELL = dict(r=9.25, len=65.0, nub=2.0)
SPEAKER = dict(w=35.0, h=25.0, t=10.0)          # thickness not on the listing: 10 is a guess
SERVO_BUCK = (51.0, 26.0, 16.0)                 # 6 V 5 A step-down board: size is a guess (not researched)
LOGIC_BUCK = (23.0, 17.0, 8.0)                  # 5 V 1-2 A step-down board: size is a guess
CHARGER_2S = (20.0, 30.0, 8.0)                  # 2S USB-C charger and protection board: size is a guess; it must be no wider than 20 mm to clear the front coxa servos
AMP = (17.8, 19.4, 3.3)
IMU = (20.0, 16.0, 2.0)
SENSOR = (25.0, 10.7, 3.2)                      # VL53L0X (GY-530)
ROCKER = dict(r=9.8, depth=20.0, bezel_r=11.5, bezel_t=3.0)   # round KCD1-8, 20 mm hole

# ----------------------------------------------------------------------------------
# 2. Layout (printed parts). Change these to reshape the robot.
# ----------------------------------------------------------------------------------
R, RC = 62.0, 14.0                  # plate corner radius (across the corners = 2R) and corner rounding
PLATE_T = 3.0
LOW_Z = (45.0, 48.0)                # lower plate; its underside is the belly height
TOP_Z = (78.0, 81.0)                # upper plate; the gap between the plates is 30 mm
STANDOFF_R, STANDOFF_AT = 4.0, 52.0
SHAFT_R = 48.0                      # coxa servo shaft, measured from the body centre (both flange screws must land on the plate)
FEMUR = (80.0, 52.0)                # femur axis (radius, height)
TIBIA = (122.0, 60.0)               # tibia axis (radius, height)
BLADE = ((122.0, 60.0), (152.0, 46.0), (148.0, 0.6))   # curved blade shin: Bezier control points (radius, height)
BLADE_W0, BLADE_W1 = 15.0, 1.2      # blade width at the knee and at the tip
SIDE_IN = 11.65                     # bracket side plates: inner face distance from the leg's centre line
PL_T = 3.0                          # thickness of every flat leg plate
COLLAR = SERVO["tab_from_face"]      # the servo case above its mounting flange (4.3 mm): it passes through the plate cutout
SEAT = 0.03                         # air gap between a flange and the back of its plate
FEM_FACE = SIDE_IN + COLLAR - SEAT  # femur servo output face: its flange sits on the back of the bracket's side plate
F_T0 = FEM_FACE + 7.2 + HORN["t"] + 0.3        # femur link plate: inner face (just past the femur horn)
TIB_FACE = F_T0 + COLLAR - SEAT     # tibia servo output face: its flange sits on the back of the femur link plate
B_T0 = TIB_FACE + 7.2 + HORN["t"] + 0.3        # blade: inner face (just past the tibia horn)
COXA_FACE_Z = LOW_Z[1] - COLLAR + SEAT   # coxa servo face: 1.3 mm below the lower plate
BASE_Z0 = COXA_FACE_Z - 7.2 - HORN["t"] - 0.3 - PL_T  # hip bracket base: just under the coxa horn
CLR = 0.3                           # clearance each side of a servo case in its cutout
HOLE = dict(boss=6.6, screw=0.9, horn_center=1.75, horn_ring=0.9, horn_ring_r=7.0, m3_clear=1.7, m3_tap=1.3)   # hole radii (mm)
TAB_L = (-SERVO["shaft_from_end"] - (SERVO["tab_span"] - SERVO["L"]) / 2 + 2.35,
         SERVO["L"] - SERVO["shaft_from_end"] + (SERVO["tab_span"] - SERVO["L"]) / 2 - 2.35)   # flange screw holes along the case, from the shaft
SWING = 15                          # coxa swing tested each way (degrees); 20 made neighbouring legs meet when the two tripods swing against each other
ROM = dict(coxa=(-SWING, SWING), lift=(-30, 40), tibia=(-40, 40))   # for the motion check

MASS = dict(MG90S=13.4, horn=1.0, xiao=12.0, display=8.0, pca=9.0, cell=46.0, speaker=8.0,
            servo_buck=22.0, logic_buck=5.0, charger=8.0, amp=3.0, imu=3.0, sensor=2.0,
            rocker=4.0, wiring=25.0, antenna=1.0)
PRINT_DENSITY = 1.27e-3 * 0.85      # g per mm^3 of model volume: PETG; thin plates print almost solid, so 85 %

# ----------------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------------
ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--out"); ap.add_argument("--stl"); ap.add_argument("--render"); ap.add_argument("--print", dest="print_dir")
ap.add_argument("--report"); ap.add_argument("--check", action="store_true")
ARGS = ap.parse_args(ARGV)


def reset_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in (bpy.data.collections, bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for d in list(coll):
            coll.remove(d)
    s = bpy.context.scene
    s.unit_settings.system = 'METRIC'
    s.unit_settings.scale_length = 0.001
    s.unit_settings.length_unit = 'MILLIMETERS'


def new_coll(name, parent):
    c = bpy.data.collections.new(name)
    parent.children.link(c)
    return c


MATS = {}


def material(name, rgb, rough=0.55):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    m.roughness = rough
    try:
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
    except Exception:
        pass
    MATS[name] = m
    return m


def V(*a):
    return Vector(a[0]) if len(a) == 1 else Vector(a)


def bm_box(lo, hi, r=0.0, segs=4):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    lo, hi = V(lo), V(hi)
    size, c = hi - lo, (hi + lo) / 2
    for v in bm.verts:
        v.co = Vector((v.co.x * size.x + c.x, v.co.y * size.y + c.y, v.co.z * size.z + c.z))
    if r > 0:
        bmesh.ops.bevel(bm, geom=bm.verts[:] + bm.edges[:], offset=r, offset_type='OFFSET',
                        segments=segs, profile=0.5, affect='EDGES', clamp_overlap=True)
    return bm


def bm_cyl(r, p0, p1, segs=48):
    p0, p1 = V(p0), V(p1)
    d = p1 - p0
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r, radius2=r, depth=d.length)
    rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ rot, verts=bm.verts)
    return bm


def bm_prism(pts, vec):
    """A flat plate: the polygon `pts` (3D points, any shape) pushed along `vec`."""
    bm = bmesh.new()
    n = len(pts)
    vb = [bm.verts.new(Vector(p)) for p in pts]
    vt = [bm.verts.new(Vector(p) + Vector(vec)) for p in pts]
    bm.faces.new(vb[::-1])
    bm.faces.new(vt)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return bm


def to_obj(name, bms, coll, mat=None, matrix=None):
    if not isinstance(bms, (list, tuple)):
        bms = [bms]
    me = bpy.data.meshes.new(name)
    tmp = bpy.data.meshes.new(name + "_tmp")
    out = bmesh.new()
    for b in bms:
        if matrix is not None:
            bmesh.ops.transform(b, matrix=matrix, verts=b.verts)
        b.to_mesh(tmp)
        out.from_mesh(tmp)
        b.free()
    out.to_mesh(me)
    out.free()
    bpy.data.meshes.remove(tmp)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if mat:
        ob.data.materials.append(mat)
    return ob


def frame(P, D, Ldir):
    """Matrix whose local +Z is D (shaft direction) and local +X is Ldir, origin at P."""
    z, x = V(D).normalized(), V(Ldir).normalized()
    y = z.cross(x)
    return Matrix(((x.x, y.x, z.x, P[0]), (x.y, y.y, z.y, P[1]), (x.z, y.z, z.z, P[2]), (0, 0, 0, 1)))


def boolean(ob, name, op, target):
    m = ob.modifiers.new(name, 'BOOLEAN')
    m.operation = op
    m.solver = 'MANIFOLD'
    if isinstance(target, bpy.types.Collection):
        m.operand_type = 'COLLECTION'
        m.collection = target
    else:
        m.operand_type = 'OBJECT'
        m.object = target
    return m


# ----------------------------------------------------------------------------------
# 3. Scene, materials, bookkeeping
# ----------------------------------------------------------------------------------
reset_scene()
SC = bpy.context.scene.collection
C_ROOT = new_coll("Jarvis hexapod (open frame)", SC)
C_PRINT = new_coll("Printed parts", C_ROOT)
C_ELEC = new_coll("Electronics", C_ROOT)
C_SERVO = new_coll("Servos and horns", C_ROOT)
C_JOINT = new_coll("Joints", C_ROOT)
C_REF = new_coll("Reference", SC)
C_BUILD = new_coll("Build helpers", SC)

M_SHELL = material("PETG black", (0.10, 0.11, 0.14), 0.5)
M_PLATE = material("PETG navy", (0.09, 0.13, 0.24), 0.5)
M_BLADE = material("PETG dark blue", (0.12, 0.17, 0.30), 0.45)
M_MG90 = material("MG90S black", (0.05, 0.05, 0.06), 0.4)
M_HORN = material("Horn white", (0.95, 0.95, 0.92), 0.5)
M_PCB = material("PCB green", (0.10, 0.42, 0.22), 0.45)
M_PCB2 = material("PCB blue", (0.08, 0.20, 0.55), 0.45)
M_DARK = material("Black plastic", (0.03, 0.03, 0.035), 0.5)
M_METAL = material("Metal", (0.70, 0.71, 0.73), 0.25)
M_CELL = material("Cell wrap", (0.05, 0.45, 0.55), 0.35)
M_GLASS = material("Display glass", (0.02, 0.35, 0.45), 0.1)
M_RED = material("Red", (0.76, 0.07, 0.12), 0.5)
M_DESK = material("Desk", (0.93, 0.91, 0.86), 0.8)
M_BOOK = material("Textbook", (0.90, 0.70, 0.20), 0.7)

PRINTED, COMPONENTS, SERVOS, HORNS = [], [], [], []
INFO = {}
HELPERS = []
K = range(6)


def leg_axes(k):
    """u: out from the body centre; t: the side the blade is on; sgn mirrors the left and right legs."""
    th = radians(60 * k)
    u = Vector((cos(th), sin(th), 0))
    t = Vector((-sin(th), cos(th), 0))
    # leg sides: the blade, knee plate and coxa servo's long side all point the same way along each leg.
    # Front and rear legs point away from the body's centre line; middle legs point forward.
    # That keeps the robot mirror-symmetric left to right and stops neighbouring legs meeting.
    if abs(sin(th)) < 0.1:
        sgn = 1 if t.y > 0 else -1
    else:
        sgn = 1 if t.x * cos(th) > 0 else -1
    return u, t * sgn, sgn


def LP(k, r, z, tt=0.0):
    u, t, _ = leg_axes(k)
    return u * r + t * tt + Vector((0, 0, z))


def comp(name, bms, mat, mass_key, matrix=None):
    ob = to_obj(name, bms, C_ELEC, mat, matrix)
    COMPONENTS.append(ob)
    INFO[ob.name] = dict(kind="component", mass=MASS[mass_key])
    return ob


# ----------------------------------------------------------------------------------
# 4. Servos
# ----------------------------------------------------------------------------------
def servo(name, P, D, Ldir):
    s = SERVO
    a, b = -s["shaft_from_end"], s["L"] - s["shaft_from_end"]
    t = (s["tab_span"] - s["L"]) / 2
    w = s["W"] / 2
    parts = [bm_box((a, -w, -s["H"]), (b, w, 0)),
             bm_box((a - t, -w, -s["tab_from_face"] - s["tab_t"]), (b + t, w, -s["tab_from_face"])),
             bm_cyl(s["boss_r"], (0, 0, -0.5), (0, 0, s["boss_h"])),
             bm_cyl(s["spline_r"], (0, 0, s["boss_h"] - 0.1), (0, 0, s["boss_h"] + s["spline_h"]), 24)]
    M = frame(P, D, Ldir)
    ob = to_obj(name, parts, C_SERVO, M_MG90, M)
    SERVOS.append(ob)
    INFO[ob.name] = dict(kind="servo", mass=MASS["MG90S"])
    z0 = s["boss_h"] + s["spline_h"] + HORN["gap"]
    horn = to_obj(name.replace("servo", "horn"), bm_cyl(HORN["r"], (0, 0, z0), (0, 0, z0 + HORN["t"]), 40), C_SERVO, M_HORN, M)
    HORNS.append(horn)
    INFO[horn.name] = dict(kind="horn", mass=MASS["horn"])
    return ob, horn


cox, fem, tib = {}, {}, {}
for k in K:
    u, t, _ = leg_axes(k)
    cox[k] = servo(f"Coxa servo {k}", Vector((0, 0, COXA_FACE_Z)) + u * SHAFT_R, (0, 0, -1), t)
    fem[k] = servo(f"Femur servo {k}", LP(k, FEMUR[0], FEMUR[1], FEM_FACE), t, u)
    tib[k] = servo(f"Tibia servo {k}", LP(k, TIBIA[0], TIBIA[1], TIB_FACE), t, u)

# ----------------------------------------------------------------------------------
# 5. Electronics (envelopes at nominal sizes)
# ----------------------------------------------------------------------------------
TOPZ = TOP_Z[1] + 0.1
for i, y in enumerate((-9.45, 9.45)):                     # two 18650 cells lying along X, between the plates
    z = LOW_Z[1] + 0.6 + CELL["r"]
    comp(f"18650 cell {i + 1}", [bm_cyl(CELL["r"], (-CELL["len"] / 2, y, z), (CELL["len"] / 2, y, z), 40),
                                 bm_box((CELL["len"] / 2 - 0.1, y - 5, z - 5), (CELL["len"] / 2 + CELL["nub"], y + 5, z + 5)),
                                 bm_box((-CELL["len"] / 2 - CELL["nub"], y - 5, z - 5), (-CELL["len"] / 2 + 0.1, y + 5, z + 5))],
         M_CELL, "cell")
zp = 67.8                                                  # two PCA9685 boards above the cells, headers up
for i, (y0, y1) in enumerate(((-25.6, -0.2), (0.2, 25.6))):
    comp(f"PCA9685 board {i + 1}", [bm_box((-PCA["x"] / 2, y0, zp), (PCA["x"] / 2, y1, zp + PCA["t"])),
                                    bm_box((-24, y0 + 0.5, zp + PCA["t"]), (24, y0 + 8, zp + PCA["t"] + PCA["headers_h"] - 1.0))],
         M_PCB2, "pca")
z0 = LOW_Z[1] + 0.6
comp("2S USB-C charger board", bm_box((-CHARGER_2S[0] / 2, 19, z0), (CHARGER_2S[0] / 2, 19 + CHARGER_2S[1], z0 + CHARGER_2S[2])), M_PCB2, "charger")
comp("Logic buck 5V", bm_box((-LOGIC_BUCK[0] / 2, -48, z0), (LOGIC_BUCK[0] / 2, -48 + LOGIC_BUCK[1], z0 + LOGIC_BUCK[2])), M_PCB, "logic_buck")
comp("MAX98357A amplifier", bm_box((-AMP[0] / 2, -48.5, z0 + LOGIC_BUCK[2] + 0.3), (AMP[0] / 2, -48.5 + AMP[1], z0 + LOGIC_BUCK[2] + 0.3 + AMP[2])), M_PCB2, "amp")
zi = z0 + LOGIC_BUCK[2] + 0.3 + AMP[2] + 0.3
comp("Motion sensor MPU6050", bm_box((-IMU[0] / 2, -47.0, zi), (IMU[0] / 2, -47.0 + IMU[1], zi + IMU[2])), M_PCB2, "imu")
comp("Laser sensor VL53L0X", [bm_box((-SENSOR[0] / 2, -SENSOR[1] / 2, -SENSOR[2] / 2), (SENSOR[0] / 2, SENSOR[1] / 2, SENSOR[2] / 2)),
                              bm_box((-1.6, -1.2, SENSOR[2] / 2 - 0.1), (1.6, 1.2, SENSOR[2] / 2 + 0.9))], M_RED, "sensor",
     matrix=Matrix.Translation((0, 53.0, 62.0)) @ Matrix.Rotation(radians(-115), 4, 'X'))   # board face points forward and 25 deg down
comp("Speaker 3525 box", bm_box((-SPEAKER["w"] / 2, -50.0, TOPZ), (SPEAKER["w"] / 2, -50.0 + SPEAKER["h"], TOPZ + SPEAKER["t"]), 1.0, 2), M_DARK, "speaker")
comp("Servo buck 6V 5A", bm_box((-SERVO_BUCK[0] / 2, -19.0, TOPZ), (SERVO_BUCK[0] / 2, -19.0 + SERVO_BUCK[1], TOPZ + SERVO_BUCK[2])), M_PCB, "servo_buck")
comp("Power switch (round rocker)", [bm_cyl(ROCKER["r"], (-44, -6, TOPZ), (-44, -6, TOPZ + ROCKER["depth"]), 40),
                                     bm_cyl(ROCKER["bezel_r"], (-44, -6, TOPZ + ROCKER["depth"]), (-44, -6, TOPZ + ROCKER["depth"] + ROCKER["bezel_t"]), 40)], M_DARK, "rocker")
DISP_C = Vector((0.0, 47.0, 104.0))                        # round display tilted back 15 degrees, camera above it
TILT = radians(15)
N_D = Vector((0, cos(TILT), sin(TILT)))
DF = frame(DISP_C, N_D, (1, 0, 0))
comp("Round display", [bm_cyl(DISPLAY["glass_r"], (0, 0, 0), (0, 0, DISPLAY["glass_t"]), 64),
                       bm_cyl(DISPLAY["pcb_r"], (0, 0, -DISPLAY["pcb_t"]), (0, 0, 0), 64)], M_GLASS, "display", matrix=DF)
XZ = 121.6
comp("XIAO ESP32-S3 Sense stack", [bm_box((-XIAO["w"] / 2, 27.5, XZ), (XIAO["w"] / 2, 27.5 + XIAO["boards_t"], XZ + XIAO["h"])),
                                   bm_box((-XIAO["cam"] / 2, 27.5 + XIAO["boards_t"], XZ + 6), (XIAO["cam"] / 2, 27.5 + XIAO["boards_t"] + XIAO["cam_t"], XZ + 6 + XIAO["cam"])),
                                   bm_box((-4.5, 29, XZ + XIAO["h"]), (4.5, 33, XZ + XIAO["h"] + 3.0))], M_PCB, "xiao")
comp("Wi-Fi antenna", bm_box((-9, 27.0, XZ + 4), (9, 27.4, XZ + 13)), M_METAL, "antenna")

# ----------------------------------------------------------------------------------
# 6. Printed parts. Each is a source solid plus optional unions and cuts, baked into a plain mesh later.
# ----------------------------------------------------------------------------------
def helper_coll(name, objs):
    c = new_coll(name, C_BUILD)
    for o in objs:
        for uc in list(o.users_collection):
            uc.objects.unlink(o)
        c.objects.link(o)
        HELPERS.append(o)
    return c


def H(name, bms):
    return to_obj(name, bms, C_BUILD)


def part(name, outer, mat, adds=(), cuts=()):
    ob = to_obj(name, outer, C_PRINT, mat)
    if adds:
        boolean(ob, "Add", 'UNION', helper_coll(name + " adds", [H(f"{name} add {i}", b) for i, b in enumerate(adds)]))
    if cuts:
        boolean(ob, "Cut", 'DIFFERENCE', helper_coll(name + " cuts", [H(f"{name} cut {i}", b) for i, b in enumerate(cuts)]))
    PRINTED.append(ob)
    INFO[ob.name] = dict(kind="printed")
    return ob


def rounded_hex_pts(rad, rc, z, n=6):
    d = rad - rc / sin(radians(60))
    pts = []
    for k in K:
        th = 60 * k
        cx, cy = d * cos(radians(th)), d * sin(radians(th))
        for i in range(n + 1):
            phi = radians(th - 30 + 60 * i / n)
            pts.append((cx + rc * cos(phi), cy + rc * sin(phi), z))
    return pts


def tri_cut(cx, cy, rad, rot_deg, z0, z1):
    pts = [(cx + rad * cos(radians(rot_deg + o)), cy + rad * sin(radians(rot_deg + o)), z0) for o in (0, 120, 240)]
    return bm_prism(pts, (0, 0, z1 - z0))


def hole_pts(cx, cy, z0, z1, rad, segs=20):
    return bm_cyl(rad, (cx, cy, z0), (cx, cy, z1), segs)


def horn_pattern_plane(k, r, z, t0, t1):
    """Horn screw holes (centre + four) through a plate in leg k's radius-height plane, between t0 and t1."""
    out = [lcyl_t(k, r, z, t0, t1, HOLE["horn_center"], 20)]
    for a in (45, 135, 225, 315):
        out.append(lcyl_t(k, r + HOLE["horn_ring_r"] * cos(radians(a)), z + HOLE["horn_ring_r"] * sin(radians(a)), t0, t1, HOLE["horn_ring"], 12))
    return out


def lcyl_t(k, r, z, t0, t1, rad, segs=32):
    return bm_cyl(rad, tuple(LP(k, r, z, t0)), tuple(LP(k, r, z, t1)), segs)


def rz_prism(k, r0, r1, z0, z1, t0, thick):
    pts = [tuple(LP(k, r, z, t0)) for r, z in ((r0, z0), (r1, z0), (r1, z1), (r0, z1))]
    _, t, _ = leg_axes(k)
    return bm_prism(pts, t * thick)


# plates
low_cuts = []
for k in K:
    u, t, _ = leg_axes(k)
    c = u * SHAFT_R
    a0, a1 = -SERVO["shaft_from_end"] - CLR, SERVO["L"] - SERVO["shaft_from_end"] + CLR        # cutout for the servo case, along t
    w = SERVO["W"] / 2 + CLR                                                                    # and across it, along u
    corners = [c + t * a0 - u * w, c + t * a1 - u * w, c + t * a1 + u * w, c + t * a0 + u * w]
    low_cuts.append(bm_prism([(q.x, q.y, LOW_Z[0] - 1) for q in corners], (0, 0, PLATE_T + 2)))
    for L in TAB_L:                                                                             # the two flange screws
        q = c + t * L
        low_cuts.append(hole_pts(q.x, q.y, LOW_Z[0] - 1, LOW_Z[1] + 1, HOLE["screw"]))
for i, deg in enumerate((30, 150, 210, 330)):                                                   # M3 clearance holes for the standoff screws
    a = radians(deg)
    low_cuts.append(hole_pts(STANDOFF_AT * cos(a), STANDOFF_AT * sin(a), LOW_Z[0] - 1, LOW_Z[1] + 1, HOLE["m3_clear"]))
lower = part("Lower plate", bm_prism(rounded_hex_pts(R, RC, LOW_Z[0]), (0, 0, PLATE_T)), M_PLATE, cuts=low_cuts)
top_cuts = [tri_cut(cx, cy, 10, rot, TOP_Z[0] - 1, TOP_Z[1] + 1) for cx, cy, rot in ((-42, 28, 90), (42, 28, 90), (-42, -28, 270), (42, -28, 270))]
for deg in (30, 150, 210, 330):
    top_cuts.append(hole_pts(STANDOFF_AT * cos(radians(deg)), STANDOFF_AT * sin(radians(deg)), TOP_Z[0] - 1, TOP_Z[1] + 1, HOLE["m3_clear"]))
top = part("Top plate", bm_prism(rounded_hex_pts(R, RC, TOP_Z[0]), (0, 0, PLATE_T)), M_PLATE, cuts=top_cuts)
for i, deg in enumerate((30, 150, 210, 330)):           # none at the front and rear: the laser and the cells need that room
    a = radians(deg)
    c = Vector((STANDOFF_AT * cos(a), STANDOFF_AT * sin(a), 0))
    part(f"Standoff {i + 1}", bm_cyl(STANDOFF_R, (c.x, c.y, LOW_Z[1] - 1), (c.x, c.y, TOP_Z[0] + 1), 24), M_SHELL,
         cuts=[hole_pts(c.x, c.y, LOW_Z[1] - 2, TOP_Z[0] + 2, HOLE["m3_tap"], 16)])

# display bezel (ring in front of the display) and its stand, XIAO tower
bezel_ob = to_obj("Display bezel", bm_cyl(21.0, (0, 0, 0.1), (0, 0, 3.1), 64), C_PRINT, M_SHELL, DF)
bezel_cut = H("bezel window", bm_cyl(17.9, (0, 0, -1.0), (0, 0, 4.5), 64))
bezel_cut.matrix_world = DF
HELPERS.append(bezel_cut)
boolean(bezel_ob, "Window", 'DIFFERENCE', bezel_cut)
PRINTED.append(bezel_ob)
INFO[bezel_ob.name] = dict(kind="printed")
part("Display stand", bm_box((-15, 43, TOP_Z[1] - 0.5), (15, 51, TOP_Z[1] + 3.5)), M_SHELL)
part("XIAO tower", bm_box((-9.4, 26.5, TOP_Z[1] - 0.5), (9.4, 37.0, XZ + 0.2)), M_SHELL)


# legs: hip bracket (U channel), femur link plate with a hooked ear, curved blade shin
def plate_rz(k, poly, t0, thick):
    """A flat plate whose outline `poly` is in (radius, height) of leg k, between t0 and t0 + thick."""
    pts = [tuple(LP(k, r, z, t0)) for r, z in poly]
    _, t, _ = leg_axes(k)
    return bm_prism(pts, t * thick)


def blade_outline():
    (r0, z0_), (r1, z1_), (r2, z2_) = BLADE
    N = 18
    left, right = [], []
    for i in range(N + 1):
        s = i / N
        r = (1 - s) ** 2 * r0 + 2 * (1 - s) * s * r1 + s * s * r2
        z = (1 - s) ** 2 * z0_ + 2 * (1 - s) * s * z1_ + s * s * z2_
        dr = 2 * (1 - s) * (r1 - r0) + 2 * s * (r2 - r1)
        dz = 2 * (1 - s) * (z1_ - z0_) + 2 * s * (z2_ - z1_)
        l = hypot(dr, dz)
        nr, nz = -dz / l, dr / l
        w = BLADE_W0 * (1 - s) ** 0.8 + BLADE_W1
        left.append((r + nr * w / 2, z + nz * w / 2))
        right.append((r - nr * w / 2, z - nz * w / 2))
    return left + right[::-1]


BLADE_POLY = blade_outline()
FEMUR_POLY = [(66, 42), (148, 50), (148, 76), (120, 76), (116, 106), (106, 76), (66, 72)]    # link plate with its ear
LEG_PARTS = {}
for k in K:
    u, t, _ = leg_axes(k)
    pc = Vector((0, 0, 0)) + u * SHAFT_R
    base = bm_prism([(pc + u * a + t * b).to_tuple()[:2] + (BASE_Z0,) for a, b in ((-14, -14.65), (53, -14.65), (53, 14.65), (-14, 14.65))], (0, 0, PL_T))
    side_poly = [(66, BASE_Z0), (104, BASE_Z0), (104, 72), (66, 72)]
    sides = [plate_rz(k, side_poly, SIDE_IN * s_ if s_ > 0 else -SIDE_IN - PL_T, PL_T) for s_ in (1, -1)]
    # cuts: the coxa horn's screws through the base, and the femur servo's cutout and flange screws in the +t side plate
    cuts = [hole_pts(pc.x, pc.y, BASE_Z0 - 1, BASE_Z0 + PL_T + 1, HOLE["horn_center"])]
    for a in (45, 135, 225, 315):
        q = pc + (u * cos(radians(a)) + t * sin(radians(a))) * HOLE["horn_ring_r"]
        cuts.append(hole_pts(q.x, q.y, BASE_Z0 - 1, BASE_Z0 + PL_T + 1, HOLE["horn_ring"], 12))
    fz = FEMUR[1]
    cuts.append(rz_prism(k, FEMUR[0] - SERVO["shaft_from_end"] - CLR, FEMUR[0] + SERVO["L"] - SERVO["shaft_from_end"] + CLR,
                         fz - SERVO["W"] / 2 - CLR, fz + SERVO["W"] / 2 + CLR, SIDE_IN - 1, PL_T + 2))
    for L in TAB_L:
        cuts.append(lcyl_t(k, FEMUR[0] + L, fz, SIDE_IN - 1, SIDE_IN + PL_T + 1, HOLE["screw"], 12))
    bracket = part(f"Hip bracket {k}", base, M_SHELL, adds=sides, cuts=cuts)
    # femur link plate: the femur horn's screws, the tibia servo's cutout and flange screws
    fcuts = horn_pattern_plane(k, FEMUR[0], FEMUR[1], F_T0 - 1, F_T0 + PL_T + 1)
    tz = TIBIA[1]
    fcuts.append(rz_prism(k, TIBIA[0] - SERVO["shaft_from_end"] - CLR, TIBIA[0] + SERVO["L"] - SERVO["shaft_from_end"] + CLR,
                          tz - SERVO["W"] / 2 - CLR, tz + SERVO["W"] / 2 + CLR, F_T0 - 1, PL_T + 2))
    for L in TAB_L:
        fcuts.append(lcyl_t(k, TIBIA[0] + L, tz, F_T0 - 1, F_T0 + PL_T + 1, HOLE["screw"], 12))
    flink = part(f"Femur plate {k}", plate_rz(k, FEMUR_POLY, F_T0, PL_T), M_PLATE, cuts=fcuts)
    blade = part(f"Blade {k}", plate_rz(k, BLADE_POLY, B_T0, PL_T), M_BLADE,
                 cuts=horn_pattern_plane(k, TIBIA[0], TIBIA[1], B_T0 - 1, B_T0 + PL_T + 1))
    LEG_PARTS[k] = (bracket, flink, blade)

# ----------------------------------------------------------------------------------
# 7. Bake the booleans into plain meshes, then delete the helpers
# ----------------------------------------------------------------------------------
for lc in bpy.context.view_layer.layer_collection.children:
    if lc.collection == C_BUILD:
        lc.hide_viewport = True
dg = bpy.context.evaluated_depsgraph_get()
dg.update()
for ob in PRINTED:
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    me.name = ob.name
    bpy.data.meshes.remove(old)
    if not ob.data.materials:
        ob.data.materials.append(M_SHELL)
for o in list(C_BUILD.all_objects):
    bpy.data.objects.remove(o, do_unlink=True)
for c in list(C_BUILD.children_recursive):
    bpy.data.collections.remove(c)
bpy.data.collections.remove(C_BUILD)
for m in list(bpy.data.meshes):
    if m.users == 0:
        bpy.data.meshes.remove(m)

# ----------------------------------------------------------------------------------
# 8. Joints. Each joint is a fixed "pivot" empty (carries the axis direction) with a "hinge" empty
#    under it that turns about its own Z. Order per leg: coxa -> femur -> tibia.
# ----------------------------------------------------------------------------------
def empty(name, matrix, parent=None, size=8, kind='ARROWS'):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = kind
    e.empty_display_size = size
    C_JOINT.objects.link(e)
    bpy.context.view_layer.update()
    e.matrix_world = matrix
    if parent is not None:
        e.parent = parent
        e.matrix_parent_inverse = parent.matrix_world.inverted()
    return e


def hinge(name, matrix, parent):
    piv = empty(name + " pivot", matrix, parent, 5, 'PLAIN_AXES')
    hg = bpy.data.objects.new(name, None)
    hg.empty_display_type = 'SINGLE_ARROW'
    hg.empty_display_size = 14
    C_JOINT.objects.link(hg)
    hg.parent = piv
    hg.rotation_mode = 'XYZ'
    return hg


def attach(objs, parent):
    bpy.context.view_layer.update()
    for o in objs:
        o.parent = parent
        o.matrix_parent_inverse = parent.matrix_world.inverted()


root = empty("Jarvis hexapod (move me)", Matrix.Identity(4), None, 20, 'PLAIN_AXES')
JC, JF, JT, FOOT = {}, {}, {}, {}
MOVING = {}
for k in K:
    u, t, sgn = leg_axes(k)
    JC[k] = hinge(f"Joint coxa {k}", frame(Vector((0, 0, LOW_Z[1])) + u * SHAFT_R, (0, 0, 1), u), root)
    JF[k] = hinge(f"Joint femur {k}", frame(LP(k, FEMUR[0], FEMUR[1], 0), t, u), JC[k])
    JT[k] = hinge(f"Joint tibia {k}", frame(LP(k, TIBIA[0], TIBIA[1], 0), t, u), JF[k])
bpy.context.view_layer.update()
for k in K:
    brk, flink, blade = LEG_PARTS[k]
    set_c = [brk, fem[k][0], cox[k][1]]
    set_f = [flink, tib[k][0], fem[k][1]]
    set_t = [blade, tib[k][1]]
    attach(set_t, JT[k]); attach(set_f, JF[k]); attach(set_c, JC[k])
    tip = LP(k, BLADE[2][0], BLADE[2][1], B_T0 + PL_T / 2)
    FOOT[k] = empty(f"Foot {k}", Matrix.Translation(tip), JT[k], 3, 'SPHERE')
    MOVING[k] = dict(coxa=set_c + set_f + set_t + [FOOT[k]], femur=set_f + set_t + [FOOT[k]], tibia=set_t + [FOOT[k]])
static = [o for o in bpy.data.objects if o.type == 'MESH' and o.parent is None]
attach(static, root)

# planar two-link IK for a leg: the foot target (r, z) in the leg's own plane -> lift angles (CCW = raise)
A0 = Vector(FEMUR)
T0 = Vector(TIBIA)
a_vec = T0 - A0
b_vec = Vector((BLADE[2][0] - TIBIA[0], BLADE[2][1] - TIBIA[1]))


def ik(G):
    d = Vector(G) - A0
    La, Lb, D = a_vec.length, b_vec.length, d.length
    c = max(-1.0, min(1.0, (D * D - La * La - Lb * Lb) / (2 * La * Lb)))
    gam = -acos(c)
    beta = atan2(a_vec.y, a_vec.x) + gam - atan2(b_vec.y, b_vec.x)
    v = Vector((a_vec.x + cos(beta) * b_vec.x - sin(beta) * b_vec.y, a_vec.y + sin(beta) * b_vec.x + cos(beta) * b_vec.y))
    alpha = atan2(d.y, d.x) - atan2(v.y, v.x)
    return alpha, beta


def set_leg(k, swing_deg=0.0, foot=None, lift=None):
    """foot=(r, z): put the blade tip there. lift=(femur_deg, tibia_deg): raw lift angles instead (up positive)."""
    _, _, sgn = leg_axes(k)
    if foot is not None:
        al, be = ik(foot)
    elif lift is not None:
        al, be = radians(lift[0]), radians(lift[1])
    else:
        al, be = 0.0, 0.0
    JC[k].rotation_euler.z = radians(swing_deg)
    JF[k].rotation_euler.z = -sgn * al
    JT[k].rotation_euler.z = -sgn * be


def set_pose(legs=None):
    for k in K:
        set_leg(k)
    for k, kw in (legs or {}).items():
        set_leg(k, **kw)
    bpy.context.view_layer.update()


to_obj("Desk", bm_box((-330, -330, -2.0), (330, 330, -0.02)), C_REF, M_DESK)
book = to_obj("Textbook 30 mm", bm_box((-95, 112, 0), (95, 232, 30.0), 1.0, 2), C_REF, M_BOOK)
book.hide_render = True
book.hide_viewport = True
sensor_dir = Vector((0, cos(radians(25)), -sin(radians(25))))
b0 = Vector((0, 53.0, 62.0)) + sensor_dir * 2.5
t_hit = -b0.z / sensor_dir.z
to_obj("Laser beam", bm_cyl(0.4, b0, b0 + sensor_dir * t_hit, 12), C_REF, M_RED)

# ----------------------------------------------------------------------------------
# 9. Checks
# ----------------------------------------------------------------------------------
def world_bvh(ob, dg):
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    M = ob.matrix_world
    verts = [M @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys, epsilon=0.0)


def touching(a, b):
    """Pairs that are meant to be in contact (fused or bolted) and are not reported."""
    n = {a.name, b.name}
    def has(prefix):
        return [x for x in n if x.startswith(prefix)]
    pairs = (("Standoff", "Lower plate"), ("Standoff", "Top plate"), ("Display stand", "Top plate"), ("XIAO tower", "Top plate"),
             ("Display stand", "Display bezel"), ("Display stand", "Round display"), ("XIAO tower", "XIAO"), ("Display bezel", "Round display"),
             ("Speaker", "Top plate"), ("Servo buck", "Top plate"), ("Power switch", "Top plate"))
    for p, q in pairs:
        if has(p) and has(q) and len(n) == 2:
            return True
    return False


def collisions(objs_a, objs_b=None):
    dg = bpy.context.evaluated_depsgraph_get()
    cache = {}
    def bvh(o):
        if o.name not in cache:
            cache[o.name] = world_bvh(o, dg)
        return cache[o.name]
    if objs_b is None:
        pairs = [(a, b) for i, a in enumerate(objs_a) for b in objs_a[i + 1:]]
    else:
        pairs = [(a, b) for a in objs_a for b in objs_b if a != b]
    hits = []
    for a, b in pairs:
        if touching(a, b):
            continue
        if bvh(a).overlap(bvh(b)):
            hits.append(sorted((a.name, b.name)))
    return hits


def mesh_stats(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    vol = bm.calc_volume(signed=False)
    bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    size = [round(max(v[i] for v in bb) - min(v[i] for v in bb), 1) for i in range(3)]
    cen = sum((ob.matrix_world @ v.co for v in me.vertices), Vector()) / max(1, len(me.vertices))
    bm.free()
    ev.to_mesh_clear()
    return dict(nonmanifold_edges=nonman, volume_mm3=round(vol), size_mm=size), cen


def point_in_poly(p, poly):
    x, y = p
    inside = False
    for i in range(len(poly)):
        x1, y1 = poly[i][:2]
        x2, y2 = poly[(i + 1) % len(poly)][:2]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def run_checks():
    rep = {}
    set_pose()
    everything = PRINTED + COMPONENTS + SERVOS + HORNS
    rep["rest_collisions"] = collisions(everything)
    parts, cogs, total_print = {}, [], 0.0
    for ob in PRINTED:
        st, cen = mesh_stats(ob)
        st["mass_g_est"] = round(st["volume_mm3"] * PRINT_DENSITY, 1)
        total_print += st["mass_g_est"]
        parts[ob.name] = st
        cogs.append((st["mass_g_est"], cen))
    rep["printed_parts"] = parts
    rep["printed_count"] = len(PRINTED)
    rep["printed_mass_g_est"] = round(total_print)
    for ob in COMPONENTS + SERVOS + HORNS:
        bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        cogs.append((INFO[ob.name]["mass"], sum(bb, Vector()) / 8))
    cogs.append((MASS["wiring"], Vector((0, 0, 62))))
    m_tot = sum(m for m, _ in cogs)
    cog = sum((c * m for m, c in cogs), Vector()) / m_tot
    rep["mass_g_est"] = round(m_tot)
    rep["cog_mm"] = [round(v, 1) for v in cog]
    feet = {k: FOOT[k].matrix_world.translation.copy() for k in K}
    rep["feet_mm"] = {k: [round(v, 1) for v in feet[k]] for k in K}
    def tri_margin(ids):
        pts = [feet[i] for i in ids]
        best = 1e9
        for i in range(3):
            p, q = pts[i], pts[(i + 1) % 3]
            e = Vector((q.x - p.x, q.y - p.y))
            n = Vector((-e.y, e.x)).normalized()
            best = min(best, abs((cog.x - p.x) * n.x + (cog.y - p.y) * n.y))
        return round(best, 1)
    rep["cog_margin_to_tripod_edge_mm"] = dict(tripod_A=tri_margin((0, 2, 4)), tripod_B=tri_margin((1, 3, 5)))
    xs = [feet[k].x for k in K]; ys = [feet[k].y for k in K]
    rep["span_mm"] = dict(x=round(max(xs) - min(xs), 1), y=round(max(ys) - min(ys), 1))
    allz = [(o.matrix_world @ Vector(c)).z for o in PRINTED + COMPONENTS for c in o.bound_box]
    rep["height_mm"] = round(max(allz), 1)
    foot_r = BLADE[2][0] - FEMUR[0]
    tib_r = BLADE[2][0] - TIBIA[0]
    w3 = m_tot / 1000.0 / 3.0
    rep["servo_load_kgcm_standing_3_legs"] = dict(femur=round(w3 * foot_r / 10, 2), tibia=round(w3 * tib_r / 10, 2))
    w2 = m_tot / 1000.0 / 2.0
    rep["servo_load_kgcm_if_2_legs_carry"] = dict(femur=round(w2 * foot_r / 10, 2), tibia=round(w2 * tib_r / 10, 2))
    outline = [p[:2] for p in rounded_hex_pts(R, RC, 0)]
    over = []
    for ob in COMPONENTS:
        if ob.name.startswith(("Power switch", "Wi-Fi antenna")):
            continue
        pts = [(ob.matrix_world @ Vector(c)) for c in ob.bound_box]
        if not all(point_in_poly((p.x, p.y), outline) for p in pts):
            over.append(ob.name)
    rep["components_overhanging_the_plate_outline"] = over
    rep["belly_clearance_over_30mm_book_mm"] = LOW_Z[0] - 30.0
    rom = {}
    fixed_all = lambda moving: [o for o in everything if o not in moving]
    for k in (0, 1):
        for joint, vals in (("coxa", range(-SWING, SWING + 1, 5)), ("femur", range(ROM["lift"][0], ROM["lift"][1] + 1, 10)),
                            ("tibia", range(ROM["tibia"][0], ROM["tibia"][1] + 1, 10))):
            bad = []
            for v in vals:
                if joint == "coxa":
                    set_pose({k: dict(swing_deg=v)})
                elif joint == "femur":
                    set_pose({k: dict(lift=(v, 0))})
                else:
                    set_pose({k: dict(lift=(0, v))})
                mv = [o for o in MOVING[k][joint] if o.type == 'MESH']
                h = collisions(mv, fixed_all(mv))
                if h:
                    bad.append(dict(angle=v, hits=h[:6]))
            set_pose()
            rom[f"leg{k}_{joint}"] = dict(tested=[vals[0], vals[-1]], bad_angles=bad)
    for desc in ("all_same_way", "tripods_opposed"):
        bad = []
        for v in range(-SWING, SWING + 1, 5):
            set_pose({k: dict(swing_deg=(v if desc == "all_same_way" else (v if k % 2 == 0 else -v))) for k in K})
            mv = [o for k in K for o in MOVING[k]["coxa"] if o.type == 'MESH']
            h = collisions(mv)
            if h:
                bad.append(dict(angle=v, hits=h[:6]))
        set_pose()
        rom["coxa_" + desc] = dict(tested=[-SWING, SWING], bad_angles=bad)
    rep["range_of_motion"] = rom
    book.hide_viewport = False
    set_pose(step_pose_legs())
    rep["step_pose"] = dict(front_feet_mm=[[round(v, 1) for v in FOOT[k].matrix_world.translation] for k in (1, 2)],
                            collisions=collisions(everything))
    book.hide_viewport = True
    set_pose()
    return rep


def step_pose_legs():
    return {k: dict(swing_deg=20 if k == 1 else -20, foot=(150.0, 32.0)) for k in (1, 2)}


def tripod_pose_legs():
    return {k: (dict(swing_deg=14, foot=(150.0, 26.0)) if k % 2 == 0 else dict(swing_deg=-14, foot=(150.0, 0.6))) for k in K}


# ----------------------------------------------------------------------------------
# 10. Output: save, STL, renders
# ----------------------------------------------------------------------------------
def write_stl(path, ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    M = ob.matrix_world
    Rm = M.to_3x3()
    with open(path, "wb") as f:
        hdr = (b"Jarvis hexapod open frame - " + ob.name.encode()[:45])
        f.write(hdr + b" " * (80 - len(hdr)))
        f.write(struct.pack("<I", len(me.loop_triangles)))
        for t in me.loop_triangles:
            n = (Rm @ t.normal).normalized()
            f.write(struct.pack("<3f", n.x, n.y, n.z))
            for vi in t.vertices:
                p = M @ me.vertices[vi].co
                f.write(struct.pack("<3f", p.x, p.y, p.z))
            f.write(b"\0\0")
    ev.to_mesh_clear()


def look(cam, target):
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def render_views(folder):
    folder = os.path.abspath(folder)
    os.makedirs(folder, exist_ok=True)
    s = bpy.context.scene
    try:
        s.render.engine = 'BLENDER_WORKBENCH'
    except Exception:
        s.render.engine = 'BLENDER_EEVEE'
    sh = s.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'MATERIAL'
    sh.show_cavity = True
    sh.cavity_type = 'BOTH'
    sh.show_shadows = True
    sh.shadow_intensity = 0.35
    sh.show_object_outline = True
    try:
        s.display.render_aa = '16'
    except Exception:
        pass
    s.view_settings.view_transform = 'Standard'
    if s.world is None:
        s.world = bpy.data.worlds.new("World")
    s.world.color = (1.0, 1.0, 1.0)
    cam_d = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_d)
    C_REF.objects.link(cam)
    s.camera = cam
    cam_d.clip_start, cam_d.clip_end = 1, 5000
    O = bpy.data.objects
    topside = [top, O["Speaker 3525 box"], O["Servo buck 6V 5A"], O["Power switch (round rocker)"], O["Round display"],
               O["Display bezel"], O["Display stand"], O["XIAO tower"], O["XIAO ESP32-S3 Sense stack"], O["Wi-Fi antenna"]]
    shots = [
        ("hexapod_open_3q.png", 'PERSP', (-330, 520, 330), (0, 20, 60), 1500, 1200, None, [], False),
        ("hexapod_open_front.png", 'ORTHO', (0, 900, 80), (0, 0, 80), 1300, 1000, None, [], False),
        ("hexapod_open_side.png", 'ORTHO', (900, 0, 80), (0, 0, 80), 1300, 1000, None, [], False),
        ("hexapod_open_top.png", 'ORTHO', (0, 0, 900), (0, 0, 0), 1100, 1100, None, [], False),
        ("hexapod_open_inside.png", 'PERSP', (-300, 460, 360), (0, 0, 55), 1500, 1200, None, topside, False),
        ("hexapod_open_step_pose.png", 'PERSP', (-420, 520, 300), (0, 80, 40), 1500, 1200, "step", [], True),
        ("hexapod_open_walk_pose.png", 'PERSP', (-330, 520, 330), (0, 20, 60), 1500, 1200, "walk", [], False),
    ]
    out = []
    for fn, kind, loc, tgt, w, h, pose, hide, show_book in shots:
        set_pose(step_pose_legs() if pose == "step" else tripod_pose_legs() if pose == "walk" else None)
        book.hide_render = not show_book
        for o in hide:
            o.hide_render = True
        cam.location = loc
        look(cam, tgt)
        cam_d.type = kind
        if kind == 'ORTHO':
            cam_d.ortho_scale = 380
        else:
            cam_d.lens = 50
        s.render.resolution_x, s.render.resolution_y = w, h
        s.render.filepath = os.path.join(folder, fn)
        bpy.ops.render.render(write_still=True)
        for o in hide:
            o.hide_render = False
        out.append(fn)
    book.hide_render = True
    s.render.filepath = "//"   # keep the saved .blend free of this machine's absolute paths
    set_pose()
    return out


def set_viewports():
    from mathutils import Euler
    for scr in bpy.data.screens:
        for area in scr.areas:
            if area.type != 'VIEW_3D':
                continue
            for sp in area.spaces:
                if sp.type != 'VIEW_3D':
                    continue
                sp.clip_start, sp.clip_end = 0.5, 20000.0
                sp.shading.type = 'SOLID'
                sp.shading.color_type = 'MATERIAL'
                r = sp.region_3d
                r.view_perspective = 'PERSP'
                r.view_location = (0.0, 0.0, 60.0)
                r.view_distance = 650.0
                r.view_rotation = Euler((radians(65), 0.0, radians(215))).to_quaternion()
    bpy.context.scene.frame_current = 1
    for o in bpy.data.objects:
        o.select_set(False)



# ----------------------------------------------------------------------------------
# 11. Print-ready export: every part lying in its best printing position, plus a fit-test coupon
# ----------------------------------------------------------------------------------
BED = (340.0, 320.0, 340.0)        # Bambu Lab H2S build volume


def tri_mesh(ob):
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    me.calc_loop_triangles()
    M = ob.matrix_world
    verts = [tuple(M @ v.co) for v in me.vertices]
    tris = [tuple(t.vertices) for t in me.loop_triangles]
    ev.to_mesh_clear()
    return verts, tris


def orient_for_print(verts):
    """Thin plates lie flat (thinnest direction up, longest along X); thick parts stay as assembled. Returns verts, note."""
    import numpy as np
    A = np.array(verts)
    c = A.mean(axis=0)
    w, vecs = np.linalg.eigh(np.cov((A - c).T))
    ax = vecs[:, ::-1].T                      # rows: longest, middle, shortest principal direction
    ext = [float(((A - c) @ a).max() - ((A - c) @ a).min()) for a in ax]
    if ext[2] <= 6.0:
        R = np.array([ax[0], ax[1], ax[2]])
        if np.linalg.det(R) < 0:
            R[1] = -R[1]
        B = (A - c) @ R.T
        note = "laid flat (thin direction up)"
    else:
        B = A - c
        note = "as assembled (base down)"
    B -= B.min(axis=0)
    return [tuple(v) for v in B], note, [round(float(x), 1) for x in B.max(axis=0)]


def write_stl_raw(path, verts, tris, label):
    with open(path, "wb") as f:
        hdr = label.encode()[:79]
        f.write(hdr + b" " * (80 - len(hdr)))
        f.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            va, vb, vc = Vector(verts[a]), Vector(verts[b]), Vector(verts[c])
            n = (vb - va).cross(vc - va)
            n = n.normalized() if n.length > 0 else n
            f.write(struct.pack("<3f", *n))
            for v in (va, vb, vc):
                f.write(struct.pack("<3f", *v))
            f.write(b"\0\0")


def fit_coupon():
    """A 3 mm plate with the same cutouts and holes as the real parts, each in several sizes, to print and test first."""
    W_, D_ = 132.0, 76.0
    base = bm_box((0, 0, 0), (W_, D_, PLATE_T))
    cuts = []
    for i, c in enumerate((0.2, 0.3, 0.4, 0.5)):                          # servo case cutouts, clearance per side
        x0 = 8 + i * 31.0
        l, w = SERVO["L"] + 2 * c, SERVO["W"] + 2 * c
        cuts.append(bm_box((x0, 55 - w / 2, -1), (x0 + l, 55 + w / 2, PLATE_T + 1)))
        for d in range(i + 1):                                            # i + 1 marker dots above each cutout
            cuts.append(bm_cyl(0.8, (x0 + 3 + d * 3.5, 67, -1), (x0 + 3 + d * 3.5, 67, PLATE_T + 1), 12))
    for i, r in enumerate((6.2, 6.6, 7.0)):                               # servo boss holes: radius 6.6 is the design value
        cuts.append(bm_cyl(r, (20 + i * 32, 32, -1), (20 + i * 32, 32, PLATE_T + 1), 32))
    for gi, radii in enumerate(((0.8, 0.9, 1.0), (1.6, 1.7, 1.8), (1.2, 1.3, 1.4), (1.6, 1.75, 1.9))):   # flange pilots, M3 clearance, M3 tap, horn centre
        for i, r in enumerate(radii):
            x = 12 + gi * 30 + i * 8
            cuts.append(bm_cyl(r, (x, 10, -1), (x, 10, PLATE_T + 1), 20))
    return base, cuts


def export_print_ready(folder):
    folder = os.path.abspath(folder)
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):
        if f.endswith(".stl"):
            os.remove(os.path.join(folder, f))
    info = {}
    for ob in PRINTED:
        verts, tris = tri_mesh(ob)
        v2, note, size = orient_for_print(verts)
        name = ob.name.lower().replace(" ", "_") + ".stl"
        write_stl_raw(os.path.join(folder, name), v2, tris, "Jarvis hexapod " + ob.name)
        info[name] = dict(size_mm=size, orientation=note, fits_h2s_bed=bool(size[0] <= BED[0] and size[1] <= BED[1] and size[2] <= BED[2]))
    base, cuts = fit_coupon()
    ob = to_obj("Fit test coupon", base, C_REF)
    cutters = [to_obj(f"coupon cut {i}", b, C_REF) for i, b in enumerate(cuts)]
    for ct in cutters:
        boolean(ob, f"cut {ct.name}", 'DIFFERENCE', ct)
    verts, tris = tri_mesh(ob)
    write_stl_raw(os.path.join(folder, "00_servo_fit_test_coupon.stl"), verts, tris, "Jarvis hexapod fit test coupon")
    info["00_servo_fit_test_coupon.stl"] = dict(size_mm=[round(max(v[i] for v in verts), 1) for i in range(3)], orientation="flat", fits_h2s_bed=True)
    for o in cutters + [ob]:
        bpy.data.objects.remove(o, do_unlink=True)
    return info


report = {}
if ARGS.check:
    report = run_checks()
if ARGS.stl:
    os.makedirs(ARGS.stl, exist_ok=True)
    for f in os.listdir(ARGS.stl):
        if f.endswith(".stl"):
            os.remove(os.path.join(ARGS.stl, f))
    for ob in PRINTED:
        write_stl(os.path.join(ARGS.stl, ob.name.lower().replace(" ", "_") + ".stl"), ob)
    report["stl_files"] = len(os.listdir(ARGS.stl))
if ARGS.print_dir:
    report["print_ready"] = export_print_ready(ARGS.print_dir)
if ARGS.render:
    report["renders"] = render_views(ARGS.render)
set_pose()
set_viewports()
if ARGS.out:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(ARGS.out))
    report["saved"] = os.path.basename(ARGS.out)   # file name only, never the full path on this machine
if ARGS.report:
    with open(ARGS.report, "w") as f:
        json.dump(report, f, indent=1)
print("HEXAPOD_REPORT " + json.dumps(report)[:6000])

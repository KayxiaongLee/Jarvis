"""Build Jarvis's walking body (design v1, docs/BODY.md) in Blender.

Run from the project folder:
    blender --background --factory-startup --python cad/build_jarvis_body.py -- \
        --out cad/jarvis_body.blend [--check] [--report cad/check_report.json] \
        [--stl cad/stl] [--render cad/renders]

Everything is in millimetres (1 Blender unit = 1 mm). The bought parts use nominal
datasheet sizes: measure the real parts and change the numbers in the first section
before printing anything.

Axes: +Z up, the robot faces -Y, and +X is Jarvis's own LEFT (so "_L" parts sit at +X).
"""
import bpy, bmesh, math, sys, os, json, struct, argparse
from math import radians
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

# ----------------------------------------------------------------------------------
# 1. Bought parts: nominal sizes. MEASURE THESE when the parts arrive.
# ----------------------------------------------------------------------------------
SERVO = dict(L=22.8, W=12.2, H=22.7,        # body length, width, height (shaft face to bottom)
             shaft_from_end=5.9,            # shaft centre to the nearest end of the body
             tab_span=32.2, tab_t=2.5, tab_from_face=4.3,  # mounting tabs
             boss_r=5.9, boss_h=4.0, spline_r=2.4, spline_h=3.0)
HORN = dict(r=10.0, t=2.0, gap=0.2)          # round horn, modelled as a disc past the spline
DISPLAY = dict(glass_r=17.8, glass_t=2.4, pcb_r=19.25, pcb_t=1.6, window_r=16.5, tab=(12.0, 5.0))
XIAO = dict(w=17.8, h=21.0, boards_t=8.5, cam=8.5, cam_t=6.4)   # XIAO + Sense board stack
PCA = dict(x=62.5, y=25.4, t=1.6, hole_inset=3.5)
CELL = dict(r=9.25, len=65.0, y=14.5, z=58.25)  # 18650
SPEAKER = dict(w=35.0, h=25.0, t=10.0)      # "3525" box speaker on its side. Thickness not listed: 10 is a guess
BOOST = (18.0, 29.0, 8.0)                    # TPS61088 boost board: x, y, height. Size not listed: a guess
AMP = (17.8, 19.4, 3.3)                      # MAX98357A board
TP4056 = (17.0, 28.0)                        # charger board footprint
SENSOR = (25.0, 10.7, 3.2)                   # VL53L0X (GY-530) board
ROCKER = dict(hole_r=10.0, body_r=9.8, depth=20.0, bezel_r=11.5, bezel_t=3.0)  # round KCD1-8, 20 mm hole

# ----------------------------------------------------------------------------------
# 2. Body layout (printed parts). Change these to reshape the robot.
# ----------------------------------------------------------------------------------
WALL = 2.0
TORSO = dict(lo=(-42, -30, 46), hi=(42, 30, 126), r=4.0, r_in=1.0)
HEAD = dict(lo=(-33, -24, 131.4), hi=(33, 24, 201.4), r=6.0, r_in=3.0)
LEG_X = 21.0                 # leg centre (hip and ankle axes), each side
HIP = dict(y=-6.0, face_z=50.0)
ANKLE = dict(z=19.0, face_y=-17.8)
LEG = dict(half_w=8.3, y=(-20.0, 7.1), z=(10.0, 40.6), cap_z=38.6, r=3.0, r_in=0.0)
FOOT = dict(half_w=14.0, y=(-30.0, 23.0), t=5.0)
SHOULDER = dict(y=-7.9, z=112.5, face_x=39.8)
ARM = dict(x0=49.4, w=14.0, z=(62.0, 120.0), r=5.0)
NECK_FACE_Z = 122.0
DISPLAY_Z = 158.0
SPEAKER_Z = 98.0
SHELF_Z = (74.0, 76.0)
SENSOR_C = (0.0, -22.6, 58.0)  # centre of the edge sensor board, tilted 45 deg down

# Joint ranges used for the motion check and as limits on the joints (degrees).
ROM = dict(neck=(-70, 70), shoulder=(-150, 30), hip=(-30, 30), ankle=(-30, 30))

# Rough masses (g) for the balance and torque estimate.
MASS = dict(MG90S=13.4, SG90=9.0, horn=1.0, xiao=12.0, display=8.0, antenna=1.0, plug=1.0,
            pca=9.0, cap=3.0, tp4056=3.0, boost=6.0, amp=3.0, speaker=8.0, cell=46.0,
            rocker=4.0, sensor=2.0, wiring=15.0)
PLA = 1.24e-3  # g per mm^3

# ----------------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------------
ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--out"); ap.add_argument("--stl"); ap.add_argument("--render")
ap.add_argument("--report"); ap.add_argument("--check", action="store_true")
ARGS = ap.parse_args(ARGV)


def reset_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in (bpy.data.collections, bpy.data.meshes, bpy.data.materials,
                 bpy.data.cameras, bpy.data.lights):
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
    except Exception:
        pass
    try:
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
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs,
                          radius1=r, radius2=r, depth=d.length)
    rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ rot, verts=bm.verts)
    return bm


def to_obj(name, bms, coll, mat=None, matrix=None):
    """Turn one or more bmeshes into a single mesh object."""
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
    return Matrix(((x.x, y.x, z.x, P[0]), (x.y, y.y, z.y, P[1]),
                   (x.z, y.z, z.z, P[2]), (0, 0, 0, 1)))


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


def wall_at_corners(r_out, wall, r_in):
    """Thinnest wall at a rounded edge and at a rounded corner of a hollow box (mm)."""
    d = max(r_out - wall - r_in, 0.0)
    return round(r_out - (d * math.sqrt(2) + r_in), 2), round(r_out - (d * math.sqrt(3) + r_in), 2)


for _name, _r, _ri in (("torso", TORSO["r"], TORSO["r_in"]), ("head", HEAD["r"], HEAD["r_in"]), ("leg", LEG["r"], LEG["r_in"])):
    _edge, _corner = wall_at_corners(_r, WALL, _ri)
    if min(_edge, _corner) < 1.0:
        raise SystemExit(f"{_name}: wall only {min(_edge, _corner)} mm at the rounded corners; change r or r_in")


# ----------------------------------------------------------------------------------
# 3. Scene
# ----------------------------------------------------------------------------------
reset_scene()
SC = bpy.context.scene.collection
C_ROOT = new_coll("Jarvis", SC)
C_PRINT = new_coll("Printed parts", C_ROOT)
C_ELEC = new_coll("Electronics", C_ROOT)
C_SERVO = new_coll("Servos and horns", C_ROOT)
C_JOINT = new_coll("Joints", C_ROOT)
C_REF = new_coll("Reference", SC)
C_BUILD = new_coll("Build helpers", SC)

M_SHELL = material("PLA white", (0.88, 0.89, 0.91), 0.5)
M_ACCENT = material("PLA blue", (0.04, 0.31, 0.54), 0.5)
M_SG90 = material("SG90 blue", (0.16, 0.33, 0.78), 0.4)
M_MG90 = material("MG90S black", (0.06, 0.06, 0.07), 0.4)
M_HORN = material("Horn white", (0.97, 0.97, 0.95), 0.5)
M_PCB = material("PCB green", (0.10, 0.42, 0.22), 0.45)
M_PCB2 = material("PCB blue", (0.08, 0.20, 0.55), 0.45)
M_DARK = material("Black plastic", (0.03, 0.03, 0.035), 0.5)
M_METAL = material("Metal", (0.70, 0.71, 0.73), 0.25)
M_CELL = material("Cell wrap", (0.05, 0.45, 0.55), 0.35)
M_GLASS = material("Display glass", (0.01, 0.02, 0.03), 0.1)
M_CAP = material("Capacitor", (0.05, 0.10, 0.35), 0.4)
M_REF = material("Reference red", (0.76, 0.07, 0.12), 0.5)
M_DESK = material("Desk", (0.93, 0.93, 0.92), 0.8)
M_EYES = material("Eyes", (0.30, 0.85, 0.92), 0.3)

PRINTED, COMPONENTS, SERVOS, HORNS = [], [], [], []
INFO = {}   # object name -> dict(kind, mass)


def comp(name, bms, mat, mass_key, coll=C_ELEC, matrix=None):
    ob = to_obj(name, bms, coll, mat, matrix)
    COMPONENTS.append(ob)
    INFO[ob.name] = dict(kind="component", mass=MASS[mass_key])
    return ob


# ----------------------------------------------------------------------------------
# 4. Servos and horns
# ----------------------------------------------------------------------------------
def servo(name, kind, P, D, Ldir):
    s = SERVO
    a, b = -s["shaft_from_end"], s["L"] - s["shaft_from_end"]
    t = (s["tab_span"] - s["L"]) / 2
    w = s["W"] / 2
    parts = [
        bm_box((a, -w, -s["H"]), (b, w, 0)),
        bm_box((a - t, -w, -s["tab_from_face"] - s["tab_t"]), (b + t, w, -s["tab_from_face"])),
        bm_cyl(s["boss_r"], (0, 0, -0.5), (0, 0, s["boss_h"])),
        bm_cyl(s["spline_r"], (0, 0, s["boss_h"] - 0.1), (0, 0, s["boss_h"] + s["spline_h"]), 24),
    ]
    M = frame(P, D, Ldir)
    ob = to_obj(name, parts, C_SERVO, M_MG90 if kind == "MG90S" else M_SG90, M)
    SERVOS.append(ob)
    INFO[ob.name] = dict(kind="servo", mass=MASS[kind], model=kind)
    z0 = s["boss_h"] + s["spline_h"] + HORN["gap"]
    horn = to_obj(name.replace("servo", "horn"),
                  bm_cyl(HORN["r"], (0, 0, z0), (0, 0, z0 + HORN["t"]), 40), C_SERVO, M_HORN, M)
    HORNS.append(horn)
    INFO[horn.name] = dict(kind="horn", mass=MASS["horn"])
    return ob, horn


hip_srv, ank_srv, sho_srv = {}, {}, {}
for side, s in (("L", 1), ("R", -1)):
    hip_srv[side] = servo(f"Hip servo {side}", "MG90S", (s * LEG_X, HIP["y"], HIP["face_z"]), (0, 0, -1), (0, -1, 0))
    ank_srv[side] = servo(f"Ankle servo {side}", "MG90S", (s * LEG_X, ANKLE["face_y"], ANKLE["z"]), (0, -1, 0), (0, 0, 1))
    sho_srv[side] = servo(f"Shoulder servo {side}", "SG90", (s * SHOULDER["face_x"], SHOULDER["y"], SHOULDER["z"]), (s, 0, 0), (0, 0, -1))
neck_srv = servo("Neck servo", "SG90", (0, 0, NECK_FACE_Z), (0, 0, 1), (0, 1, 0))

# ----------------------------------------------------------------------------------
# 5. Electronics (envelopes)
# ----------------------------------------------------------------------------------
D = DISPLAY
comp("Round display", [
    bm_cyl(D["glass_r"], (0, -21.8, DISPLAY_Z), (0, -21.8 + D["glass_t"], DISPLAY_Z), 64),
    bm_cyl(D["pcb_r"], (0, -19.4, DISPLAY_Z), (0, -19.4 + D["pcb_t"], DISPLAY_Z), 64),
    bm_box((-D["tab"][0] / 2, -19.4, DISPLAY_Z - D["pcb_r"] - D["tab"][1]),
           (D["tab"][0] / 2, -17.8, DISPLAY_Z - D["pcb_r"] + 1.0)),
], M_GLASS, "display")

xz0 = 177.7
comp("XIAO ESP32-S3 Sense stack", [
    bm_box((-XIAO["w"] / 2, -15.0, xz0), (XIAO["w"] / 2, -6.5, xz0 + XIAO["h"])),                # boards
    bm_box((-XIAO["cam"] / 2, -21.4, 188.2 - XIAO["cam"] / 2), (XIAO["cam"] / 2, -15.0, 188.2 + XIAO["cam"] / 2)),
    bm_cyl(3.0, (0, -21.7, 188.2), (0, -21.3, 188.2), 32),                                       # lens
    bm_box((-4.5, -6.5, 191.4), (4.5, -3.3, 199.2)),                                               # USB-C
    bm_box((-5.0, -6.5, 181.0), (5.0, -2.5, 190.5)),                                               # heatsink
], M_PCB, "xiao")
comp("Wi-Fi antenna", bm_box((-18, 21.5, 160), (18, 21.8, 169)), M_METAL, "antenna")
comp("Neck plug (head side)", bm_box((-9, 8, 133.6), (9, 12.5, 139.6)), M_DARK, "plug")

px, py = PCA["x"] / 2, (2.5, 2.5 + PCA["y"])
comp("PCA9685 servo board", [
    bm_box((-px, py[0], 79.0), (px, py[1], 79.0 + PCA["t"])),
    bm_box((-24, 2.9, 80.7), (24, 10.5, 97.1)),          # 16 servo headers with plugs fitted
    bm_box((-5, 21, 80.7), (5, 27.6, 90.7)),             # V+ screw terminal
    bm_box((28.0, 8, 80.7), (37.2, 23, 83.4)),           # I2C header, right end (edge sensor plugs in here)
    bm_box((-37.2, 8, 80.7), (-28.0, 23, 83.4)),         # I2C header, left end (from the XIAO)
], M_PCB2, "pca")
comp("Capacitor 1000uF", bm_cyl(5.0, (13, 20, 80.7), (13, 20, 100.7), 32), M_CAP, "cap")
comp("USB-C charger TP4056", [
    bm_box((20.5, 2.0, 99.0), (20.5 + TP4056[0], 2.0 + TP4056[1], 100.0)),
    bm_box((24.5, 22.0, 100.0), (33.5, 30.0, 103.2)),
    bm_box((22.0, 4.0, 100.0), (36.0, 20.0, 101.5)),
], M_PCB2, "tp4056")
comp("5V boost board", bm_box((-38.0, -27.5, 76.2), (-38.0 + BOOST[0], -27.5 + BOOST[1], 76.2 + BOOST[2])), M_PCB, "boost")
comp("MAX98357A amplifier", bm_box((21.5, -27.0, 76.2), (21.5 + AMP[0], -27.0 + AMP[1], 76.2 + AMP[2])), M_PCB2, "amp")
SP = SPEAKER
comp("Speaker 3525 box", bm_box((-SP["w"] / 2, -27.8, SPEAKER_Z - SP["h"] / 2),
                                (SP["w"] / 2, -27.8 + SP["t"], SPEAKER_Z + SP["h"] / 2), 1.0, 2), M_DARK, "speaker")
comp("18650 cell", [
    bm_cyl(CELL["r"], (-CELL["len"] / 2, CELL["y"], CELL["z"]), (CELL["len"] / 2, CELL["y"], CELL["z"]), 48),
    bm_box((CELL["len"] / 2 - 0.1, CELL["y"] - 5, CELL["z"] - 5), (CELL["len"] / 2 + 2.0, CELL["y"] + 5, CELL["z"] + 5)),
    bm_box((-CELL["len"] / 2 - 2.0, CELL["y"] - 5, CELL["z"] - 5), (-CELL["len"] / 2 + 0.1, CELL["y"] + 5, CELL["z"] + 5)),
], M_CELL, "cell")
rk = ROCKER
RK = (-27.5, 109.0)   # switch centre on the back panel (x, z)
comp("Power switch (round rocker)", [
    bm_cyl(rk["body_r"], (RK[0], 30.0 - 2.0 - rk["depth"], RK[1]), (RK[0], 30.0, RK[1]), 48),
    bm_cyl(rk["bezel_r"], (RK[0], 30.1, RK[1]), (RK[0], 30.1 + rk["bezel_t"], RK[1]), 48),
], M_DARK, "rocker")
S_ROT = Matrix.Translation(SENSOR_C) @ Matrix.Rotation(radians(135), 4, 'X')
comp("Edge sensor VL53L0X", [
    bm_box((-SENSOR[0] / 2, -SENSOR[1] / 2, -SENSOR[2] / 2), (SENSOR[0] / 2, SENSOR[1] / 2, SENSOR[2] / 2)),
    bm_box((-1.6, -1.2, SENSOR[2] / 2 - 0.1), (1.6, 1.2, SENSOR[2] / 2 + 0.9)),   # the sensor chip
], M_PCB2, "sensor", matrix=S_ROT)

# ----------------------------------------------------------------------------------
# 6. Printed parts
# ----------------------------------------------------------------------------------
HELPERS = []


def helper_coll(name, objs):
    c = new_coll(name, C_BUILD)
    for o in objs:
        for uc in list(o.users_collection):
            uc.objects.unlink(o)
        c.objects.link(o)
        HELPERS.append(o)
    return c


def H(name, bms):
    """A throw-away helper object (cutter or added feature)."""
    return to_obj(name, bms, C_BUILD)


def shell(name, outer, inner=None, adds=(), cuts=()):
    """A source solid: outer minus inner, plus features, minus openings. Lives in Build helpers."""
    ob = to_obj(name, outer, C_BUILD)
    HELPERS.append(ob)
    if inner is not None:
        boolean(ob, "Hollow", 'DIFFERENCE', H(name + " inner", inner))
        HELPERS.append(ob.modifiers["Hollow"].object)
    if adds:
        boolean(ob, "Add features", 'UNION', helper_coll(name + " adds", [H(f"{name} add {i}", b) for i, b in enumerate(adds)]))
    if cuts:
        boolean(ob, "Cut openings", 'DIFFERENCE', helper_coll(name + " cuts", [H(f"{name} cut {i}", b) for i, b in enumerate(cuts)]))
    return ob


def piece(name, src, lo, hi, mat):
    """The part of a source solid that lies inside the box lo..hi."""
    ob = to_obj(name, bm_box(lo, hi), C_PRINT, mat)
    boolean(ob, "Take", 'INTERSECT', src)
    PRINTED.append(ob)
    INFO[ob.name] = dict(kind="printed")
    return ob


def solid(name, outer, mat, adds=(), cuts=()):
    src = shell(name + " (source)", outer, None, adds, cuts)
    return piece(name, src, (-500, -500, -500), (500, 500, 500), mat)


def ycyl(r, x, z, y0, y1, segs=32):
    return bm_cyl(r, (x, y0, z), (x, y1, z), segs)


def zcyl(r, x, y, z0, z1, segs=32):
    return bm_cyl(r, (x, y, z0), (x, y, z1), segs)


def xcyl(r, y, z, x0, x1, segs=32):
    return bm_cyl(r, (x0, y, z), (x1, y, z), segs)


# ---- torso -------------------------------------------------------------------------
T = TORSO
tlo, thi = V(T["lo"]), V(T["hi"])
t_adds, t_cuts = [], []
def tab_holes(P, D, Ldir):
    """World centres of a servo's two mounting-tab holes (2.35 mm in from each tab end)."""
    sv, t = SERVO, (SERVO["tab_span"] - SERVO["L"]) / 2
    P, D, Ldir = V(P), V(D), V(Ldir)
    mid = P - D * (sv["tab_from_face"] + sv["tab_t"] / 2)
    return [mid + Ldir * (-sv["shaft_from_end"] - t + 2.35), mid + Ldir * (sv["L"] - sv["shaft_from_end"] + t - 2.35)]


POST_R = 2.2
for s in (1, -1):
    x = s * LEG_X
    for hc in tab_holes((x, HIP["y"], HIP["face_z"]), (0, 0, -1), (0, -1, 0)):   # hip servo tab posts
        top = HIP["face_z"] + SERVO["tab_from_face"] - 0.2
        t_adds.append(zcyl(POST_R, hc.x, hc.y, 47.5, top))
        t_cuts.append(zcyl(0.8, hc.x, hc.y, 49.0, top + 1, 16))
    t_adds.append(bm_box((27.5 if s > 0 else -32, CELL["y"] - 9.5, 47.5), (32 if s > 0 else -27.5, CELL["y"] + 9.5, 57.0)))  # battery saddles
    t_adds.append(bm_box((s * 37.5 if s > 0 else -40.5, -26, 71.8), (40.5 if s > 0 else -37.5, 26, 73.8)))  # shelf ribs
    tab_out = SHOULDER["face_x"] - SERVO["tab_from_face"] + 0.2
    for hc in tab_holes((s * SHOULDER["face_x"], SHOULDER["y"], SHOULDER["z"]), (s, 0, 0), (0, 0, -1)):  # shoulder posts
        t_adds.append(xcyl(POST_R, hc.y, hc.z, s * tab_out, s * 40.5))
        t_cuts.append(xcyl(0.8, hc.y, hc.z, s * (tab_out - 1), s * 39.0, 16))
    t_adds.append(ycyl(3.0, s * 12.5, 120.0, -10.0, 28.5))          # upper joining bosses
    t_adds.append(ycyl(3.0, s * 37.8, 70.0, -28.5, 28.5))           # lower joining bosses
    for bx, bz, y0 in ((s * 12.5, 120.0, -9.0), (s * 37.8, 70.0, -27.0)):
        t_cuts.append(ycyl(0.8, bx, bz, y0, 0.5, 16))               # M2 pilot hole (front half)
        t_cuts.append(ycyl(1.1, bx, bz, 0.0, 31, 16))               # M2 clearance hole (back half)
        t_cuts.append(ycyl(2.1, bx, bz, 26.5, 31, 24))              # screw head recess
    t_cuts.append(xcyl(6.5, SHOULDER["y"], SHOULDER["z"], s * 38.5, s * 43.5, 48))   # shoulder boss holes
    t_cuts.append(zcyl(6.5, x, HIP["y"], 44.0, 49.0, 48))           # hip boss holes
    t_cuts.append(zcyl(3.0, s * 10.0, 2.0, 44.0, 49.0))             # ankle-cable holes
for hc in tab_holes((0, 0, NECK_FACE_Z), (0, 0, 1), (0, 1, 0)):      # neck tab posts
    bottom = NECK_FACE_Z - SERVO["tab_from_face"] + 0.2
    t_adds.append(zcyl(POST_R, hc.x, hc.y, bottom, 124.5))
    t_cuts.append(zcyl(0.8, hc.x, hc.y, bottom - 1, 123.0, 16))
t_adds.append(bm_box((20.0, 11.0, 97.0), (38.5, 28.5, 98.8)))       # charger support
t_adds.append(zcyl(12.0, 0, 0, 125.5, 128.5, 64))                   # neck collar
t_cuts.append(bm_cyl(CELL["r"] + 0.25, (-36, CELL["y"], CELL["z"]), (36, CELL["y"], CELL["z"]), 48))  # battery seat in the saddles
t_cuts.append(zcyl(7.0, 0, 0, 122.0, 130.0, 48))                    # neck boss hole + collar bore
t_cuts.append(zcyl(3.5, 0, 24.0, 122.0, 127.0))                     # neck wire hole
t_cuts.append(bm_box((-7, -31, 49), (7, -27, 60)))                  # edge sensor window
t_cuts.append(bm_box((20.3, 27.0, 98.8), (37.7, 31.0, 103.6)))      # charger end + USB-C port
t_cuts.append(ycyl(1.25, 25.0, 106.5, 27, 31, 16))                  # charge light window
t_cuts.append(ycyl(rk["hole_r"] + 0.1, RK[0], RK[1], 27.0, 31.0, 48))   # 20 mm switch hole
for i in range(-4, 5):                                              # speaker grille over the 35 x 25 front
    for j in range(-3, 4):
        gx, gz = i * 4.6 + (2.3 if j % 2 else 0.0), j * 4.0
        if abs(gx) <= SP["w"] / 2 - 3.0 and abs(gz) <= SP["h"] / 2 - 2.5:
            t_cuts.append(ycyl(1.4, gx, SPEAKER_Z + gz, -31, -27, 16))
fw_, fh_, fc = SP["w"] / 2 + 0.3, SP["h"] / 2 + 0.3, 1.6                     # speaker frame on the front wall
for lo_, hi_ in (((-fw_ - fc, -28.5, SPEAKER_Z - fh_ - fc), (fw_ + fc, -21.0, SPEAKER_Z - fh_)),
                 ((-fw_ - fc, -28.5, SPEAKER_Z + fh_), (fw_ + fc, -21.0, SPEAKER_Z + fh_ + fc)),
                 ((-fw_ - fc, -28.5, SPEAKER_Z - fh_), (-fw_, -21.0, SPEAKER_Z + fh_)),
                 ((fw_, -28.5, SPEAKER_Z - fh_), (fw_ + fc, -21.0, SPEAKER_Z + fh_))):
    t_adds.append(bm_box(lo_, hi_))
torso_src = shell("Torso (source)", bm_box(tlo, thi, T["r"]),
                  bm_box(tlo + V(WALL, WALL, WALL), thi - V(WALL, WALL, WALL), T["r_in"], 2),
                  t_adds, t_cuts)
torso_front = piece("Torso front", torso_src, (-60, -60, 30), (60, 0, 140), M_SHELL)
torso_back = piece("Torso back", torso_src, (-60, 0, 30), (60, 60, 140), M_SHELL)

shelf = solid("Shelf", bm_box((-39.6, -27.6, SHELF_Z[0]), (39.6, 27.6, SHELF_Z[1]), 1.0, 2), M_SHELL,
              adds=[zcyl(2.5, sx * (px - PCA["hole_inset"]), sy, SHELF_Z[1] - 0.5, 78.8)
                    for sx in (1, -1) for sy in (py[0] + PCA["hole_inset"], py[1] - PCA["hole_inset"])],
              cuts=[bm_box((-10, -10, 73), (10, -2, 77))] +
                   [zcyl(0.8, sx * (px - PCA["hole_inset"]), sy, 75, 80, 16)
                    for sx in (1, -1) for sy in (py[0] + PCA["hole_inset"], py[1] - PCA["hole_inset"])])


# ---- head --------------------------------------------------------------------------
Hd = HEAD
hlo, hhi = V(Hd["lo"]), V(Hd["hi"])
h_adds = [zcyl(14.5, 0, 0, 127.0, hlo.z + 0.5, 64)]                 # skirt round the neck collar
h_cuts = [zcyl(12.5, 0, 0, 126.0, hlo.z - 0.1, 64),
          ycyl(DISPLAY["window_r"], 0, DISPLAY_Z, -25.5, -21.0, 64),  # face window
          ycyl(4.0, 0, 188.2, -25.5, -21.0),                        # camera window
          ycyl(0.75, 6.0, 182.0, -25.5, -21.0, 12),                 # microphone hole
          bm_box((-6.5, -8.2, 198.0), (6.5, -1.6, 203.0)),          # USB-C slot on top
          zcyl(3.5, 0, 16.0, 125.0, 134.0),                         # neck wires
          zcyl(2.5, 0, 0, 125.0, 134.0)]                            # horn screw access
for s in (1, -1):
    h_adds.append(ycyl(2.5, s * 22.0, DISPLAY_Z, -22.5, -17.8))     # display ring bosses
    h_cuts.append(ycyl(0.8, s * 22.0, DISPLAY_Z, -21.0, -17.0, 16))
    h_adds.append(bm_box((min(s * 9.1, s * 11.1), -22.2, 177.0), (max(s * 9.1, s * 11.1), -10.0, 193.0)))  # XIAO rails
    h_cuts.append(zcyl(0.8, s * 7.0, 0, 128.0, 133.0, 16))          # horn screws
    for bz in (140.0, 191.0):                                       # joining bosses
        h_adds.append(ycyl(3.0, s * 26.5, bz, -12.0, 22.5))
        h_cuts.append(ycyl(0.8, s * 26.5, bz, -11.0, 0.5, 16))      # M2 pilot (front half)
        h_cuts.append(ycyl(1.1, s * 26.5, bz, 0.0, 25.0, 16))       # M2 clearance (back half)
        h_cuts.append(ycyl(2.1, s * 26.5, bz, 20.5, 25.0, 24))
for vz in (172.0, 178.0, 184.0):                                    # vents, back
    h_cuts.append(bm_box((-13, 20.5, vz - 1.25), (13, 25, vz + 1.25)))
for vy in (10.0, 15.0):                                             # vents, top
    h_cuts.append(bm_box((-12, vy - 1.25, 198.0), (12, vy + 1.25, 203.0)))
head_src = shell("Head (source)", bm_box(hlo, hhi, Hd["r"]),
                 bm_box(hlo + V(WALL, WALL, WALL), hhi - V(WALL, WALL, WALL), Hd["r_in"], 3), h_adds, h_cuts)
head_front = piece("Head front", head_src, (-60, -60, 120), (60, 0, 210), M_SHELL)
head_back = piece("Head back", head_src, (-60, 0, 120), (60, 60, 210), M_SHELL)

ring = solid("Display ring", ycyl(20.0, 0, DISPLAY_Z, -17.6, -15.6, 64), M_ACCENT,
             adds=[bm_box((-25.0, -17.6, DISPLAY_Z - 3.0), (25.0, -15.6, DISPLAY_Z + 3.0))],
             cuts=[ycyl(15.5, 0, DISPLAY_Z, -18, -15, 64)] + [ycyl(1.1, s * 22.0, DISPLAY_Z, -18, -15, 16) for s in (1, -1)])

# ---- arms --------------------------------------------------------------------------
arms = {}
for side, s in (("L", 1), ("R", -1)):
    x0, x1 = s * ARM["x0"], s * (ARM["x0"] + ARM["w"])
    lo, hi = (min(x0, x1), SHOULDER["y"] - 7.0, ARM["z"][0]), (max(x0, x1), SHOULDER["y"] + 7.0, ARM["z"][1])
    arms[side] = solid(f"Arm {side}", bm_box(lo, hi, ARM["r"]), M_ACCENT,
                       cuts=[xcyl(2.5, SHOULDER["y"], SHOULDER["z"], s * 48, s * 70)] +
                            [xcyl(0.8, SHOULDER["y"], SHOULDER["z"] + dz, s * 48, s * 56, 16) for dz in (-6.0, 6.0)])

# ---- legs and feet -----------------------------------------------------------------
legs, caps, feet = {}, {}, {}
for side, s in (("L", 1), ("R", -1)):
    x = s * LEG_X
    hw = LEG["half_w"]
    lo, hi = V(x - hw, LEG["y"][0], LEG["z"][0]), V(x + hw, LEG["y"][1], LEG["z"][1])
    w_in = SERVO["W"] / 2 + 0.2
    tab_y = (ANKLE["face_y"] + SERVO["tab_from_face"] - 0.2, ANKLE["face_y"] + SERVO["tab_from_face"] + SERVO["tab_t"] + 0.2)
    cuts = [ycyl(6.5, x, ANKLE["z"], LEG["y"][0] - 1, LEG["y"][0] + 3, 48),           # ankle boss hole
            bm_box((x - w_in, tab_y[0], LEG["z"][0] - 1), (x + w_in, tab_y[1], LEG["z"][0] + 2.6)),  # lower tab slot
            bm_box((x - w_in, tab_y[0], LEG["cap_z"] - 0.5), (x + w_in, tab_y[1], LEG["z"][1] + 1)),  # upper tab slot
            ycyl(1.6, x, ANKLE["z"], LEG["y"][1] - 3, LEG["y"][1] + 1, 24),            # ankle pivot pin
            zcyl(2.5, x, HIP["y"], LEG["cap_z"] - 1, LEG["z"][1] + 1),                 # hip horn screw access
            bm_box((x - 3.0, 2.0, LEG["cap_z"] - 1), (x + 3.0, LEG["y"][1] - 1.5, LEG["z"][1] + 1))]  # cable notch
    cuts += [zcyl(0.8, x + dx, HIP["y"], LEG["cap_z"] - 1, LEG["z"][1] + 1, 16) for dx in (-7.0, 7.0)]
    src = shell(f"Leg {side} (source)", bm_box(lo, hi, LEG["r"]),
                bm_box(lo + V(2, 2, 2), hi - V(2, 2, 2)), (), cuts)
    legs[side] = piece(f"Leg {side}", src, (x - 30, -60, 0), (x + 30, 60, LEG["cap_z"]), M_SHELL)
    caps[side] = piece(f"Leg cap {side}", src, (x - 30, -60, LEG["cap_z"]), (x + 30, 60, 60), M_SHELL)

    fw = FOOT["half_w"]
    up_w = 10.0
    horn_y = ANKLE["face_y"] - (SERVO["boss_h"] + SERVO["spline_h"] + HORN["gap"] + HORN["t"])
    feet[side] = solid(f"Foot {side}", bm_box((x - fw, FOOT["y"][0], 0), (x + fw, FOOT["y"][1], FOOT["t"]), 2.0, 3),
                       M_ACCENT,
                       adds=[bm_box((x - up_w, horn_y - 2.2, FOOT["t"] - 1), (x + up_w, horn_y - 0.2, ANKLE["z"] + 11), 1.0, 2),
                             bm_box((x - up_w, LEG["y"][1] + 0.2, FOOT["t"] - 1), (x + up_w, LEG["y"][1] + 2.2, ANKLE["z"] + 11), 1.0, 2)],
                       cuts=[ycyl(2.5, x, ANKLE["z"], horn_y - 3, horn_y + 1),
                             ycyl(1.6, x, ANKLE["z"], LEG["y"][1] - 1, LEG["y"][1] + 3, 24)] +
                            [ycyl(0.8, x + dx, ANKLE["z"], horn_y - 3, horn_y + 1, 16) for dx in (-7.0, 7.0)])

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
# 8. Joints: empties at each servo axis, with the moving parts parented to them
# ----------------------------------------------------------------------------------
def joint(name, loc, axis, rng, parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = 'SINGLE_ARROW' if axis else 'PLAIN_AXES'
    e.empty_display_size = 18
    e.location = loc
    C_JOINT.objects.link(e)
    if parent:
        bpy.context.view_layer.update()
        e.parent = parent
        e.matrix_parent_inverse = parent.matrix_world.inverted()
    if axis:
        idx = "XYZ".index(axis)
        e.rotation_euler = (0, 0, 0)
        if axis == 'X':
            e.rotation_mode = 'XYZ'
        lock = [True, True, True]
        lock[idx] = False
        e.lock_rotation = lock
        c = e.constraints.new('LIMIT_ROTATION')
        setattr(c, f"use_limit_{axis.lower()}", True)
        setattr(c, f"min_{axis.lower()}", radians(rng[0]))
        setattr(c, f"max_{axis.lower()}", radians(rng[1]))
        c.owner_space = 'LOCAL'
        e["axis"] = axis
        e["range_deg"] = list(rng)
    return e


def attach(objs, parent):
    bpy.context.view_layer.update()
    for o in objs:
        o.parent = parent
        o.matrix_parent_inverse = parent.matrix_world.inverted()


root = joint("Jarvis (move me)", (0, 0, 0), None, None)
J = {}
J["neck"] = joint("Joint neck", (0, 0, NECK_FACE_Z + 7), 'Z', ROM["neck"], root)
for side, s in (("L", 1), ("R", -1)):
    J["shoulder" + side] = joint(f"Joint shoulder {side}", (s * SHOULDER["face_x"], SHOULDER["y"], SHOULDER["z"]), 'X', ROM["shoulder"], root)
    J["hip" + side] = joint(f"Joint hip {side}", (s * LEG_X, HIP["y"], HIP["face_z"] - 4), 'Z', ROM["hip"], root)
    J["ankle" + side] = joint(f"Joint ankle {side}", (s * LEG_X, ANKLE["face_y"] - 4, ANKLE["z"]), 'Y', ROM["ankle"], J["hip" + side])
bpy.context.view_layer.update()
head_set = [head_front, head_back, ring, bpy.data.objects["Round display"], bpy.data.objects["XIAO ESP32-S3 Sense stack"],
            bpy.data.objects["Wi-Fi antenna"], bpy.data.objects["Neck plug (head side)"], neck_srv[1]]
attach(head_set, J["neck"])
MOVING = {"neck": head_set}
for side in ("L", "R"):
    arm_set = [arms[side], sho_srv[side][1]]
    attach(arm_set, J["shoulder" + side])
    foot_set = [feet[side], ank_srv[side][1]]
    attach(foot_set, J["ankle" + side])
    leg_set = [legs[side], caps[side], ank_srv[side][0], hip_srv[side][1]]
    attach(leg_set, J["hip" + side])
    MOVING["shoulder" + side] = arm_set
    MOVING["ankle" + side] = foot_set
    MOVING["hip" + side] = leg_set + foot_set
static = [o for o in bpy.data.objects if o.type == 'MESH' and o.parent is None]
attach(static, root)

# Reference: the edge sensor's beam and the desk
beam_dir = (S_ROT.to_3x3() @ Vector((0, 0, 1))).normalized()
beam_start = Vector(SENSOR_C) + beam_dir * (SENSOR[2] / 2 + 0.9)
t_hit = -beam_start.z / beam_dir.z
beam_end = beam_start + beam_dir * t_hit
to_obj("Edge sensor beam", bm_cyl(0.35, beam_start, beam_end, 12), C_REF, M_REF)
to_obj("Beam spot", bm_cyl(2.5, beam_end + Vector((0, 0, 0.05)), beam_end + Vector((0, 0, 0.25)), 24), C_REF, M_REF)
to_obj("Desk", bm_box((-220, -220, -2.0), (220, 220, -0.02)), C_REF, M_DESK)
eyes = to_obj("Eyes (what the display shows)", [bm_box((ex - 3.5, -21.95, DISPLAY_Z - 6), (ex + 3.5, -21.85, DISPLAY_Z + 6), 0.04, 1)
                                                for ex in (-7.0, 7.0)], C_REF, M_EYES)
attach([eyes], J["neck"])

# ----------------------------------------------------------------------------------
# 9. Checks: collisions at rest and through each joint's range, balance, part sizes
# ----------------------------------------------------------------------------------
def world_bvh(ob, dg):
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    M = ob.matrix_world
    verts = [M @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys, epsilon=0.0)


def collisions(objs_a, objs_b=None, skip=()):
    dg = bpy.context.evaluated_depsgraph_get()
    cache = {}
    def bvh(o):
        if o.name not in cache:
            cache[o.name] = world_bvh(o, dg)
        return cache[o.name]
    hits = []
    pairs = []
    if objs_b is None:
        for i, a in enumerate(objs_a):
            for b in objs_a[i + 1:]:
                pairs.append((a, b))
    else:
        pairs = [(a, b) for a in objs_a for b in objs_b if a != b]
    for a, b in pairs:
        if frozenset((a.name, b.name)) in skip:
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
    bm.free()
    ev.to_mesh_clear()
    return dict(tris=len(me.polygons) if False else None, nonmanifold_edges=nonman, volume_mm3=round(vol), size_mm=size)


def set_pose(**deg):
    for k, e in J.items():
        e.rotation_euler = (0, 0, 0)
    for k, v in deg.items():
        e = J[k]
        e.rotation_euler["XYZ".index(e["axis"])] = radians(v)
    bpy.context.view_layer.update()


def run_checks():
    rep = {}
    set_pose()
    everything = PRINTED + COMPONENTS + SERVOS + HORNS
    touching = {frozenset(("Torso front", "Torso back")), frozenset(("Head front", "Head back")),
                frozenset(("Leg L", "Leg cap L")), frozenset(("Leg R", "Leg cap R"))}
    rep["rest_collisions"] = collisions(everything, skip=touching)
    # parts
    parts = {}
    total_print = 0.0
    for ob in PRINTED:
        st = mesh_stats(ob)
        solid_like = ob.name.startswith(("Arm", "Foot"))
        st["mass_g_est"] = round(st["volume_mm3"] * PLA * (0.45 if solid_like else 0.9), 1)
        total_print += st["mass_g_est"]
        parts[ob.name] = st
    rep["printed_parts"] = parts
    # balance
    masses = []
    for ob in COMPONENTS + SERVOS + HORNS:
        bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        masses.append((INFO[ob.name]["mass"], sum(bb, Vector()) / 8))
    for ob in PRINTED:
        me = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        c = sum((ob.matrix_world @ v.co for v in me.vertices), Vector()) / max(1, len(me.vertices))
        masses.append((parts[ob.name]["mass_g_est"], c))
    masses.append((MASS["wiring"], Vector((0, 5, 90))))
    m_tot = sum(m for m, _ in masses)
    cog = sum((c * m for m, c in masses), Vector()) / m_tot
    rep["mass_g_est"] = round(m_tot)
    rep["cog_mm"] = [round(v, 1) for v in cog]
    fy = FOOT["y"]
    fx = LEG_X + FOOT["half_w"]
    rep["support_area_mm"] = dict(x=[-fx, fx], y=list(fy))
    rep["cog_margin_mm"] = dict(front=round(cog.y - fy[0], 1), back=round(fy[1] - cog.y, 1),
                                side=round(fx - abs(cog.x), 1))
    # ankle torque when Jarvis stands on one foot: weight times sideways lever to the ankle axis
    lever_cm = LEG_X / 10.0
    rep["ankle_torque_kgcm_one_foot"] = round(m_tot / 1000.0 * lever_cm, 2)
    # range of motion
    rom = {}
    torso_static = [torso_front, torso_back, shelf] + [o for o in COMPONENTS if o.parent == root] + \
                   [o for o in SERVOS if o.parent == root]
    def sweep(key, joint_key, values, moving, others, pose_extra=None):
        bad = []
        for v in values:
            pose = {joint_key: v}
            if pose_extra:
                pose.update(pose_extra)
            set_pose(**pose)
            h = collisions(moving, others)
            if h:
                bad.append(dict(angle=v, hits=h))
        set_pose()
        rom[key] = dict(tested=[values[0], values[-1]], collisions=bad)
    rng = lambda a, b, st: list(range(a, b + 1, st))
    sweep("neck", "neck", rng(*ROM["neck"], 10), MOVING["neck"], torso_static + [arms["L"], arms["R"]])
    for side in ("L", "R"):
        sweep("shoulder" + side, "shoulder" + side, rng(*ROM["shoulder"], 15), MOVING["shoulder" + side],
              torso_static + [head_front, head_back] + MOVING["hipL"] + MOVING["hipR"])
        sweep("ankle" + side, "ankle" + side, rng(*ROM["ankle"], 5), MOVING["ankle" + side],
              [legs[side], caps[side], ank_srv[side][0], hip_srv[side][1]])
    # hips: one leg turning (the other still), both legs together, and legs in opposition
    hip_bad = []
    other = {"L": "R", "R": "L"}
    for v in rng(*ROM["hip"], 5):
        for desc, pose in (("left only", dict(hipL=v)), ("right only", dict(hipR=v)),
                           ("both same way", dict(hipL=v, hipR=v)), ("opposite", dict(hipL=v, hipR=-v))):
            set_pose(**pose)
            h = collisions(MOVING["hipL"], MOVING["hipR"]) + collisions(MOVING["hipL"] + MOVING["hipR"], torso_static)
            if h:
                hip_bad.append(dict(angle=v, mode=desc, hits=h))
    set_pose()
    rom["hips"] = dict(tested=list(ROM["hip"]), collisions=hip_bad)
    # a walking pose: legs swung 25 deg, feet tilted 20 deg
    walk_bad = []
    for hv in (-25, 25):
        for av in (-20, 20):
            set_pose(hipL=hv, hipR=hv, ankleL=av, ankleR=av)
            h = collisions(MOVING["hipL"], MOVING["hipR"]) + collisions(MOVING["hipL"] + MOVING["hipR"], torso_static)
            if h:
                walk_bad.append(dict(hip=hv, ankle=av, hits=h))
    set_pose()
    rom["walking_poses"] = dict(collisions=walk_bad)
    rep["range_of_motion"] = rom
    # sensor beam
    rep["edge_sensor"] = dict(height_mm=round(beam_start.z, 1), beam_hits_desk_y=round(beam_end.y, 1),
                              ahead_of_torso_mm=round(-(beam_end.y - TORSO["lo"][1]), 1),
                              ahead_of_toes_mm=round(-(beam_end.y - FOOT["y"][0]), 1),
                              beam_length_mm=round((beam_end - beam_start).length, 1))
    rep["overall_mm"] = dict(height=HEAD["hi"][2], torso=[84, 60, 80])
    return rep


# ----------------------------------------------------------------------------------
# 10. Output: save, STL, renders
# ----------------------------------------------------------------------------------
def write_stl(path, ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    M = ob.matrix_world
    R = M.to_3x3()
    with open(path, "wb") as f:
        f.write(b"Jarvis body v1 - " + ob.name.encode()[:60] + b" " * (80 - 17 - len(ob.name.encode()[:60])))
        f.write(struct.pack("<I", len(me.loop_triangles)))
        for t in me.loop_triangles:
            n = (R @ t.normal).normalized()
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
    folder = os.path.abspath(folder)   # Blender reads a relative render path from the drive root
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
    s.render.film_transparent = False
    cam_d = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_d)
    C_REF.objects.link(cam)
    s.camera = cam
    cam_d.clip_start, cam_d.clip_end = 1, 5000
    fronts = [torso_front, head_front, ring]
    shots = [
        ("jarvis_3q.png", 'PERSP', (-235, -335, 255), (0, 0, 98), 1400, 1400, {}, []),
        ("jarvis_front.png", 'ORTHO', (0, -900, 100), (0, 0, 100), 1100, 1300, {}, []),
        ("jarvis_side.png", 'ORTHO', (900, 0, 100), (0, 0, 100), 1100, 1300, {}, []),
        ("jarvis_inside.png", 'PERSP', (-235, -335, 255), (0, 0, 98), 1400, 1400, {}, fronts),
        ("jarvis_inside_front.png", 'ORTHO', (0, -900, 100), (0, 0, 100), 1100, 1300, {}, fronts),
        ("jarvis_pose.png", 'PERSP', (-215, -345, 240), (0, 0, 100), 1400, 1400,
         dict(neck=30, shoulderR=-150, shoulderL=-20, hipL=20, hipR=20, ankleL=15, ankleR=15), []),
    ]
    out = []
    for fn, kind, loc, tgt, w, h, pose, hide in shots:
        set_pose(**pose)
        for o in hide:
            o.hide_render = True
        cam.location = loc
        look(cam, tgt)
        cam_d.type = kind
        if kind == 'ORTHO':
            cam_d.ortho_scale = 240
        else:
            cam_d.lens = 55
        s.render.resolution_x, s.render.resolution_y = w, h
        s.render.filepath = os.path.join(folder, fn)
        bpy.ops.render.render(write_still=True)
        for o in hide:
            o.hide_render = False
        out.append(fn)
    set_pose()
    return out


def set_viewports():
    """Make the file open on a sensible view: millimetre-scale clipping and a 3/4 view of Jarvis."""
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
                r.view_location = (0.0, 0.0, 100.0)
                r.view_distance = 520.0
                r.view_rotation = Euler((radians(70), 0.0, radians(-35))).to_quaternion()
    bpy.context.scene.frame_current = 1
    for o in bpy.data.objects:
        o.select_set(False)


report = {}
if ARGS.check:
    report = run_checks()
if ARGS.stl:
    os.makedirs(ARGS.stl, exist_ok=True)
    for ob in PRINTED:
        write_stl(os.path.join(ARGS.stl, ob.name.lower().replace(" ", "_") + ".stl"), ob)
    report["stl"] = sorted(os.listdir(ARGS.stl))
if ARGS.render:
    report["renders"] = render_views(ARGS.render)
set_pose()
set_viewports()
if ARGS.out:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(ARGS.out))
    report["saved"] = os.path.abspath(ARGS.out)
if ARGS.report:
    with open(ARGS.report, "w") as f:
        json.dump(report, f, indent=1)
print("JARVIS_REPORT " + json.dumps(report))

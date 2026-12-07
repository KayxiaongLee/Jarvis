"""Build Jarvis's six-legged body (design v2, enclosed shell) in Blender.

Style reference: a printed hexapod with a closed hexagonal body under a faceted dome, boxy
enclosed leg housings at the six corners, and long curved claw-blades. Docs: docs/BODY-v2.md.

Run from the project folder:
    blender --background --factory-startup --python cad/build_jarvis_hexapod.py -- \
        --out cad/jarvis_hexapod.blend [--check] [--report cad/hexapod_check_report.json] \
        [--stl cad/hexapod_stl] [--render cad/hexapod_renders]

Everything is in millimetres (1 Blender unit = 1 mm). Bought parts use nominal datasheet
sizes; measure the real parts and change the numbers in section 1 before printing.

Axes: +Z up, the robot FACES +Y (the display is on the front facet of the dome) and +X is
Jarvis's right. Leg k sits at the body corner 60*k degrees from +X: legs 1 and 2 are the front
legs, 0 and 3 the middle legs, 4 and 5 the rear legs. Tripod A is legs 0, 2, 4; tripod B 1, 3, 5.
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
DISPLAY = dict(glass_r=17.8, glass_t=2.4, pcb_r=19.25, pcb_t=1.6, window_r=16.4)
XIAO = dict(w=17.8, h=21.0, boards_t=8.5, cam=8.5, cam_t=6.4)
PCA = dict(x=62.5, y=25.4, t=1.6, headers_h=7.5)
CELL = dict(r=9.25, len=65.0, nub=2.0)
SPEAKER = dict(w=35.0, h=25.0, t=10.0)          # thickness not on the listing: 10 is a guess
SERVO_BUCK = (51.0, 26.0, 16.0)                 # 6 V 5 A step-down board: size is a guess (not researched)
LOGIC_BUCK = (23.0, 17.0, 8.0)                  # 5 V 1-2 A step-down board: size is a guess
CHARGER_2S = (24.0, 30.0, 8.0)                  # 2S USB-C charger and protection board: size is a guess
AMP = (17.8, 19.4, 3.3)
IMU = (20.0, 16.0, 2.0)
SENSOR = (25.0, 10.7, 3.2)                      # VL53L0X (GY-530)
ROCKER = dict(r=9.8, depth=20.0, bezel_r=11.5, bezel_t=3.0)   # round KCD1-8, 20 mm hole

# ----------------------------------------------------------------------------------
# 2. Layout (printed parts). Change these to reshape the robot.
# ----------------------------------------------------------------------------------
R, RC = 66.0, 5.0                   # body corner radius (across the corners = 2R) and corner rounding
WALL = 1.6                          # shell wall: about four 0.4 mm perimeters
FLOOR_Z = (45.0, 48.0)              # tray floor; its underside is the belly height
WALL_TOP = 75.0                     # tray walls and coxa pockets end here
DECK_Z = (75.0, 77.0)               # inner deck: roof of the lower chamber, floor of the dome chamber
DOME_Z = (77.0, 116.0)              # faceted dome
R_TOP, RC_TOP = 48.0, 2.0           # corner radius of the dome's flat top
SHAFT_R = 57.0                      # coxa servo shaft, measured from the body centre
POCKET = dict(r=(40.0, 72.0), t=10.6)     # coxa pocket: the boxy housing at each body corner
HIP = dict(r=(78.0, 119.0), t=13.6, z=(35.6, 68.0), tongue_r0=44.0)     # hip housing (swings with the coxa servo)
FEMUR = (95.0, 52.0)                # femur axis (radius, height)
TIBIA = (137.0, 60.0)               # tibia axis (radius, height)
KNEE = dict(r=(88.0, 152.0), t=(20.85, 47.4), z=(44.0, 78.0))            # knee housing (swings with the femur servo)
BLADE = ((137.0, 60.0), (167.0, 46.0), (163.0, 0.6))   # curved claw: Bezier control points (radius, height)
BLADE_W0, BLADE_W1 = 24.0, 1.4      # claw width at the knee and at the tip
BLADE_T = (5.2, 13.2)               # claw: inner and outer face (distance from the leg's centre line)
FEM_FACE = SERVO["H"] / 2           # femur servo output face (distance from the centre line)
TIB_FACE = KNEE["t"][0] + WALL + 0.05   # tibia servo output face: just inside the knee housing's inner wall
SWING = 20                          # coxa swing tested each way (degrees); lowered below if the check finds clashes
ROM = dict(lift=(-30, 40), tibia=(-40, 40))

MASS = dict(MG90S=13.4, horn=1.0, xiao=12.0, display=8.0, pca=9.0, cell=46.0, speaker=8.0,
            servo_buck=22.0, logic_buck=5.0, charger=8.0, amp=3.0, imu=3.0, sensor=2.0,
            rocker=4.0, wiring=25.0, antenna=1.0)
PRINT_DENSITY = 1.27e-3 * 0.85      # g per mm^3 of model volume: PETG; thin walls print almost solid, so 85 %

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


def bm_box(lo, hi, r=0.0, segs=3):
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
    """A solid: the polygon `pts` (3D points, any shape) pushed along `vec`."""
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


def bm_loft(rings):
    """A closed solid through several same-length point rings (bottom to top)."""
    bm = bmesh.new()
    vs = [[bm.verts.new(Vector(p)) for p in ring] for ring in rings]
    n = len(rings[0])
    bm.faces.new(vs[0][::-1])
    bm.faces.new(vs[-1])
    for a, b in zip(vs[:-1], vs[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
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
C_ROOT = new_coll("Jarvis hexapod", SC)
C_PRINT = new_coll("Printed parts", C_ROOT)
C_ELEC = new_coll("Electronics", C_ROOT)
C_SERVO = new_coll("Servos and horns", C_ROOT)
C_JOINT = new_coll("Joints", C_ROOT)
C_REF = new_coll("Reference", SC)
C_BUILD = new_coll("Build helpers", SC)

M_SHELL = material("PETG black", (0.055, 0.058, 0.07), 0.55)
M_DOME = material("PETG black dome", (0.075, 0.08, 0.095), 0.45)
M_MG90 = material("MG90S black", (0.03, 0.03, 0.035), 0.4)
M_HORN = material("Horn white", (0.95, 0.95, 0.92), 0.5)
M_PCB = material("PCB green", (0.10, 0.42, 0.22), 0.45)
M_PCB2 = material("PCB blue", (0.08, 0.20, 0.55), 0.45)
M_DARK = material("Black plastic", (0.02, 0.02, 0.025), 0.5)
M_METAL = material("Metal", (0.70, 0.71, 0.73), 0.25)
M_CELL = material("Cell wrap", (0.05, 0.45, 0.55), 0.35)
M_GLASS = material("Display glass", (0.10, 0.65, 0.85), 0.1)
M_RED = material("Red", (0.76, 0.07, 0.12), 0.5)
M_DESK = material("Desk", (0.80, 0.62, 0.40), 0.8)
M_BOOK = material("Textbook", (0.90, 0.70, 0.20), 0.7)

PRINTED, COMPONENTS, SERVOS, HORNS = [], [], [], []
INFO = {}
HELPERS = []
K = range(6)
TOP_APOTHEM = R_TOP * cos(radians(30))
BASE_APOTHEM = R * cos(radians(30))


def leg_axes(k):
    th = radians(60 * k)
    return Vector((cos(th), sin(th), 0)), Vector((-sin(th), cos(th), 0))


def LP(k, r, z, tt=0.0):
    u, t = leg_axes(k)
    return u * r + t * tt + Vector((0, 0, z))


def leg_matrix(k):
    u, t = leg_axes(k)
    return Matrix(((u.x, t.x, 0, 0), (u.y, t.y, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))


def lbox(k, r0, r1, t0, t1, z0, z1, bevel=0.0):
    """A box in leg k's own frame (radius, sideways, height)."""
    bm = bm_box((r0, t0, z0), (r1, t1, z1), bevel)
    bmesh.ops.transform(bm, matrix=leg_matrix(k), verts=bm.verts)
    return bm


def lcyl_t(k, r, z, t0, t1, rad, segs=32):
    """A cylinder along a leg's sideways axis."""
    return bm_cyl(rad, tuple(LP(k, r, z, t0)), tuple(LP(k, r, z, t1)), segs)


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
    u, t = leg_axes(k)
    cox[k] = servo(f"Coxa servo {k}", Vector((0, 0, FLOOR_Z[1] + 0.05)) + u * SHAFT_R, (0, 0, -1), -u)
    fem[k] = servo(f"Femur servo {k}", LP(k, FEMUR[0], FEMUR[1], FEM_FACE), t, u)
    tib[k] = servo(f"Tibia servo {k}", LP(k, TIBIA[0], TIBIA[1], TIB_FACE), -t, -u)

# ----------------------------------------------------------------------------------
# 5. Electronics (envelopes at nominal sizes)
# ----------------------------------------------------------------------------------
z0 = FLOOR_Z[1] + 0.6                  # floor of the lower chamber
zd = DECK_Z[1] + 0.4                   # deck top
# lower chamber: two 18650 cells along X, the charger at the front, the logic buck stack at the rear
for i, y in enumerate((-9.45, 9.45)):
    zc = z0 + CELL["r"]
    comp(f"18650 cell {i + 1}", [bm_cyl(CELL["r"], (-CELL["len"] / 2, y, zc), (CELL["len"] / 2, y, zc), 40),
                                 bm_box((CELL["len"] / 2 - 0.1, y - 5, zc - 5), (CELL["len"] / 2 + CELL["nub"], y + 5, zc + 5)),
                                 bm_box((-CELL["len"] / 2 - CELL["nub"], y - 5, zc - 5), (-CELL["len"] / 2 + 0.1, y + 5, zc + 5))],
         M_CELL, "cell")
comp("2S USB-C charger board", bm_box((-CHARGER_2S[0] / 2, 19, z0), (CHARGER_2S[0] / 2, 19 + CHARGER_2S[1], z0 + CHARGER_2S[2])), M_PCB2, "charger")
comp("Logic buck 5V", bm_box((-LOGIC_BUCK[0] / 2, -48, z0), (LOGIC_BUCK[0] / 2, -48 + LOGIC_BUCK[1], z0 + LOGIC_BUCK[2])), M_PCB, "logic_buck")
za = z0 + LOGIC_BUCK[2] + 0.3
comp("MAX98357A amplifier", bm_box((-AMP[0] / 2, -48.5, za), (AMP[0] / 2, -48.5 + AMP[1], za + AMP[2])), M_PCB2, "amp")
zi = za + AMP[2] + 0.3
comp("Motion sensor MPU6050", bm_box((-IMU[0] / 2, -47.0, zi), (IMU[0] / 2, -47.0 + IMU[1], zi + IMU[2])), M_PCB2, "imu")
# laser sensor behind a slot in the front wall, tilted 25 degrees down
comp("Laser sensor VL53L0X", [bm_box((-SENSOR[0] / 2, -SENSOR[1] / 2, -SENSOR[2] / 2), (SENSOR[0] / 2, SENSOR[1] / 2, SENSOR[2] / 2)),
                              bm_box((-1.6, -1.2, SENSOR[2] / 2 - 0.1), (1.6, 1.2, SENSOR[2] / 2 + 0.9))], M_RED, "sensor",
     matrix=Matrix.Translation((0, 50.5, 62.0)) @ Matrix.Rotation(radians(-115), 4, 'X'))
# dome chamber: two PCA9685 boards and the servo buck on the deck, the speaker under the top
for i, (y0, y1) in enumerate(((15.0, 40.4), (-11.0, 14.4))):
    comp(f"PCA9685 board {i + 1}", [bm_box((-PCA["x"] / 2, y0, zd), (PCA["x"] / 2, y1, zd + PCA["t"])),
                                    bm_box((-24, y0 + 0.5, zd + PCA["t"]), (24, y0 + 8, zd + PCA["t"] + PCA["headers_h"]))],
         M_PCB2, "pca")
comp("Servo buck 6V 5A", bm_box((-31.5, -38.0, zd), (-31.5 + SERVO_BUCK[0], -38.0 + SERVO_BUCK[1], zd + SERVO_BUCK[2])), M_PCB, "servo_buck")
zs_top = DOME_Z[1] - WALL - 0.5
comp("Speaker 3525 box", bm_box((-SPEAKER["w"] / 2, -15.5, zs_top - SPEAKER["t"]), (SPEAKER["w"] / 2, -15.5 + SPEAKER["h"], zs_top), 1.0, 2), M_DARK, "speaker")
# round power switch on the rear-right facet of the dome
FACET_Z = 0.55                         # how far up the facet the switch sits (0 = bottom edge, 1 = top edge)
RB, RT = BASE_APOTHEM, TOP_APOTHEM


def facet_frame(deg, s):
    """Centre point on the outside of a dome facet at fraction s up it, and its outward normal."""
    h = Vector((cos(radians(deg)), sin(radians(deg)), 0))
    a = RB + (RT - RB) * s
    P = h * a + Vector((0, 0, DOME_Z[0] + (DOME_Z[1] - DOME_Z[0]) * s))
    slope = Vector((RT - RB, 0, DOME_Z[1] - DOME_Z[0]))             # in (outward, up)
    n = (h * (DOME_Z[1] - DOME_Z[0]) + Vector((0, 0, RB - RT))).normalized()
    return P, n


SW_P, SW_N = facet_frame(330, FACET_Z)
SW_M = frame(SW_P, SW_N, (0, 0, 1))
comp("Power switch (round rocker)", [bm_cyl(ROCKER["r"], (0, 0, -ROCKER["depth"] + 2.5), (0, 0, 2.5), 40),
                                     bm_cyl(ROCKER["bezel_r"], (0, 0, 2.5), (0, 0, 2.5 + ROCKER["bezel_t"]), 40)], M_DARK, "rocker", matrix=SW_M)
# round display on the front facet, glass just behind the window
DISP_P, DISP_N = facet_frame(90, 0.55)
DF = frame(DISP_P - DISP_N * (2.5 + DISPLAY["glass_t"] + 0.2), DISP_N, (1, 0, 0))
comp("Round display", [bm_cyl(DISPLAY["glass_r"], (0, 0, 0), (0, 0, DISPLAY["glass_t"]), 64),
                       bm_cyl(DISPLAY["pcb_r"], (0, 0, -DISPLAY["pcb_t"]), (0, 0, 0), 64)], M_GLASS, "display", matrix=DF)
# camera pod on the top of the dome: the XIAO stands inside it, lens looking forward through a window
POD = dict(x=14.0, y=(8.0, 32.0), z=(DOME_Z[1], DOME_Z[1] + 29.0))
XZ = POD["z"][0] + 3.0
CAM_Z = XZ + 6 + XIAO["cam"] / 2
comp("XIAO ESP32-S3 Sense stack", [bm_box((-XIAO["w"] / 2, 10.5, XZ), (XIAO["w"] / 2, 10.5 + XIAO["boards_t"], XZ + XIAO["h"])),
                                   bm_box((-XIAO["cam"] / 2, 10.5 + XIAO["boards_t"], XZ + 6), (XIAO["cam"] / 2, 10.5 + XIAO["boards_t"] + XIAO["cam_t"], XZ + 6 + XIAO["cam"])),
                                   bm_box((-4.5, 12, XZ + XIAO["h"]), (4.5, 16, XZ + XIAO["h"] + 3.0))], M_PCB, "xiao")
comp("Wi-Fi antenna", bm_cyl(1.5, (0, 12.0, POD["z"][1]), (0, 12.0, POD["z"][1] + 30.0), 12), M_DARK, "antenna")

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


def ring_pts(rad, rc, z, n=3):
    """Hexagon outline with rounded corners (corner radius `rad`); a flat side faces +Y."""
    d = rad - rc / sin(radians(60))
    pts = []
    for k in K:
        th = 60 * k
        cx, cy = d * cos(radians(th)), d * sin(radians(th))
        for i in range(n + 1):
            phi = radians(th - 30 + 60 * i / n)
            pts.append((cx + rc * cos(phi), cy + rc * sin(phi), z))
    return pts


def hex_off(w):
    """Radius change that moves each flat side inward by w."""
    return w / cos(radians(30))


# ---- base tray: floor, walls and the six boxy coxa pockets --------------------------
pk = POCKET
tray_outer = bm_prism(ring_pts(R, RC, FLOOR_Z[0]), (0, 0, WALL_TOP - FLOOR_Z[0]))
tray_adds = [lbox(k, pk["r"][0], pk["r"][1], -pk["t"], pk["t"], FLOOR_Z[0], WALL_TOP, 2.0) for k in K]
tray_cuts = [bm_prism(ring_pts(R - hex_off(WALL), RC, FLOOR_Z[1]), (0, 0, WALL_TOP + 2 - FLOOR_Z[1]))]
for k in K:
    tray_cuts.append(lbox(k, 36.0, pk["r"][1] - WALL, -(pk["t"] - WALL), pk["t"] - WALL, FLOOR_Z[1], WALL_TOP - WALL, 0.0))
    u, _ = leg_axes(k)
    c = u * SHAFT_R
    tray_cuts.append(bm_cyl(6.6, (c.x, c.y, FLOOR_Z[0] - 1), (c.x, c.y, FLOOR_Z[1] + 1), 32))
tray_cuts.append(bm_box((-13.5, BASE_APOTHEM - 6, 56), (13.5, BASE_APOTHEM + 2, 69)))          # laser sensor slot, front wall
tray_cuts.append(bm_box((-5.5, BASE_APOTHEM - 6, FLOOR_Z[1] + 0.8), (5.5, BASE_APOTHEM + 2, FLOOR_Z[1] + 6.2)))   # USB-C charge port slot
tray = part("Base tray", tray_outer, M_SHELL, adds=tray_adds, cuts=tray_cuts)

# ---- inner deck ---------------------------------------------------------------------
deck_cuts = []
for k in K:
    u, _ = leg_axes(k)
    c = u * 50.0
    deck_cuts.append(bm_cyl(5.0, (c.x, c.y, DECK_Z[0] - 1), (c.x, c.y, DECK_Z[1] + 1), 24))
deck = part("Inner deck", bm_prism(ring_pts(R - 2.5, 4.0, DECK_Z[0]), (0, 0, DECK_Z[1] - DECK_Z[0])), M_SHELL, cuts=deck_cuts)

# ---- faceted dome with the display window, speaker slots and the openings for the pod and the switch ----
r_in_b = R - hex_off(WALL)
r_in_t = R_TOP - hex_off(WALL)
dome_outer = bm_loft([ring_pts(R, RC, DOME_Z[0]), ring_pts(R_TOP, RC_TOP, DOME_Z[1])])
dome_inner = bm_loft([ring_pts(r_in_b, RC - 1.5, DOME_Z[0] - 3), ring_pts(r_in_b, RC - 1.5, DOME_Z[0]),
                      ring_pts(r_in_t, max(RC_TOP - 1.0, 0.5), DOME_Z[1] - WALL)])
dome_cuts = [dome_inner]
win = bm_cyl(DISPLAY["window_r"], tuple(DISP_P - DISP_N * 9.0), tuple(DISP_P + DISP_N * 5.0), 64)
dome_cuts.append(win)
for i in range(5):
    y = -12.0 + i * 4.6
    dome_cuts.append(bm_box((-10, y - 1.3, DOME_Z[1] - WALL - 2), (10, y + 1.3, DOME_Z[1] + 2)))
dome_cuts.append(bm_box((-9, 12.0, DOME_Z[1] - WALL - 2), (9, 24.0, DOME_Z[1] + 2)))           # opening under the camera pod
dome_cuts.append(bm_cyl(10.0, tuple(SW_P - SW_N * 8.0), tuple(SW_P + SW_N * 4.0), 40))           # switch hole
dome = part("Dome", dome_outer, M_DOME, cuts=dome_cuts)

# ---- camera pod ---------------------------------------------------------------------
pod_outer = bm_box((-POD["x"], POD["y"][0], POD["z"][0]), (POD["x"], POD["y"][1], POD["z"][1]), 3.0)
pod_cuts = [bm_box((-POD["x"] + WALL, POD["y"][0] + WALL, POD["z"][0] - 1), (POD["x"] - WALL, POD["y"][1] - WALL, POD["z"][1] - WALL)),
            bm_cyl(4.4, (0, POD["y"][1] - 10, CAM_Z), (0, POD["y"][1] + 2, CAM_Z), 32),                  # lens window
            bm_box((-5.5, 11.0, POD["z"][1] - WALL - 1), (5.5, 20.0, POD["z"][1] + 1))]                  # USB-C access in the roof
pod = part("Camera pod", pod_outer, M_DOME, cuts=pod_cuts)

# ---- the six legs: hip housing, knee housing, claw ----------------------------------
def blade_outline():
    (r0, z0_), (r1, z1_), (r2, z2_) = BLADE
    N = 20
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
LEG_PARTS = {}
for k in K:
    u, t = leg_axes(k)
    h = HIP
    hip_outer = lbox(k, h["r"][0], h["r"][1], -h["t"], h["t"], h["z"][0], h["z"][1], 5.0)
    hip_inner = lbox(k, h["r"][0] + WALL, h["r"][1] - WALL, -(h["t"] - WALL), h["t"] - WALL, h["z"][0] + WALL, h["z"][1] - WALL, 5.0 - WALL)
    tongue = lbox(k, h["tongue_r0"], h["r"][0] + 3, -h["t"], h["t"], h["z"][0], h["z"][0] + 3.0, 0.0)
    boss_hole = lcyl_t(k, FEMUR[0], FEMUR[1], h["t"] - WALL - 1, h["t"] + 1, 6.6)
    hip = part(f"Hip housing {k}", hip_outer, M_SHELL, adds=[tongue], cuts=[hip_inner, boss_hole])
    kn = KNEE
    knee_outer = lbox(k, kn["r"][0], kn["r"][1], kn["t"][0], kn["t"][1], kn["z"][0], kn["z"][1], 5.0)
    knee_inner = lbox(k, kn["r"][0] + WALL, kn["r"][1] - WALL, kn["t"][0] + WALL, kn["t"][1] - WALL, kn["z"][0] + WALL, kn["z"][1] - WALL, 5.0 - WALL)
    knee_hole = lcyl_t(k, TIBIA[0], TIBIA[1], kn["t"][0] - 1, kn["t"][0] + WALL + 1, 6.6)
    knee = part(f"Knee housing {k}", knee_outer, M_SHELL, cuts=[knee_inner, knee_hole])
    blade_pts = [tuple(LP(k, r, z, BLADE_T[0])) for r, z in BLADE_POLY]
    blade_main = bm_prism(blade_pts, t * (BLADE_T[1] - BLADE_T[0]))
    blade_head = lcyl_t(k, TIBIA[0], TIBIA[1], BLADE_T[0], BLADE_T[1], 13.0, 40)
    blade = part(f"Claw {k}", blade_main, M_DOME, adds=[blade_head])
    LEG_PARTS[k] = (hip, knee, blade)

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
    u, t = leg_axes(k)
    JC[k] = hinge(f"Joint coxa {k}", frame(Vector((0, 0, FLOOR_Z[1])) + u * SHAFT_R, (0, 0, 1), u), root)
    JF[k] = hinge(f"Joint femur {k}", frame(LP(k, FEMUR[0], FEMUR[1], 0), t, u), JC[k])
    JT[k] = hinge(f"Joint tibia {k}", frame(LP(k, TIBIA[0], TIBIA[1], 0), t, u), JF[k])
bpy.context.view_layer.update()
for k in K:
    hip, knee, blade = LEG_PARTS[k]
    set_c = [hip, fem[k][0], cox[k][1]]
    set_f = [knee, tib[k][0], fem[k][1]]
    set_t = [blade, tib[k][1]]
    attach(set_t, JT[k]); attach(set_f, JF[k]); attach(set_c, JC[k])
    tip = LP(k, BLADE[2][0], BLADE[2][1], (BLADE_T[0] + BLADE_T[1]) / 2)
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
    """foot=(r, z): put the claw tip there. lift=(femur_deg, tibia_deg): raw lift angles, up positive."""
    if foot is not None:
        al, be = ik(foot)
    elif lift is not None:
        al, be = radians(lift[0]), radians(lift[1])
    else:
        al, be = 0.0, 0.0
    JC[k].rotation_euler.z = radians(swing_deg)
    JF[k].rotation_euler.z = -al
    JT[k].rotation_euler.z = -be


def set_pose(legs=None):
    for k in K:
        set_leg(k)
    for k, kw in (legs or {}).items():
        set_leg(k, **kw)
    bpy.context.view_layer.update()


# Reference: desk, a textbook for the step pose, and the laser beam
to_obj("Desk", bm_box((-420, -420, -2.0), (420, 420, -0.02)), C_REF, M_DESK)
book = to_obj("Textbook 30 mm", bm_box((-110, 140, 0), (110, 270, 30.0), 1.0, 2), C_REF, M_BOOK)
book.hide_render = True
book.hide_viewport = True
sensor_dir = Vector((0, cos(radians(25)), -sin(radians(25))))
b0 = Vector((0, 50.5, 62.0)) + sensor_dir * 2.5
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
    pairs = (("Base tray", "Inner deck"), ("Inner deck", "Dome"), ("Camera pod", "Dome"), ("Camera pod", "XIAO"),
             ("Camera pod", "Wi-Fi antenna"), ("Power switch", "Dome"), ("Speaker", "Dome"), ("Round display", "Dome"))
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
    allx = [(o.matrix_world @ Vector(c)).x for o in PRINTED for c in o.bound_box]
    ally = [(o.matrix_world @ Vector(c)).y for o in PRINTED for c in o.bound_box]
    rep["height_mm"] = round(max(allz), 1)
    rep["height_without_antenna_mm"] = round(POD["z"][1], 1)
    rep["overall_printed_footprint_mm"] = dict(x=round(max(allx) - min(allx), 1), y=round(max(ally) - min(ally), 1))
    foot_r = BLADE[2][0] - FEMUR[0]
    tib_r = BLADE[2][0] - TIBIA[0]
    w3 = m_tot / 1000.0 / 3.0
    rep["servo_load_kgcm_standing_3_legs"] = dict(femur=round(w3 * foot_r / 10, 2), tibia=round(w3 * tib_r / 10, 2))
    w2 = m_tot / 1000.0 / 2.0
    rep["servo_load_kgcm_if_2_legs_carry"] = dict(femur=round(w2 * foot_r / 10, 2), tibia=round(w2 * tib_r / 10, 2))
    outline = [p[:2] for p in ring_pts(R, RC, 0)]
    over = []
    for ob in COMPONENTS:
        if ob.name.startswith(("Power switch", "Wi-Fi antenna")):
            continue
        pts = [(ob.matrix_world @ Vector(c)) for c in ob.bound_box]
        if not all(point_in_poly((p.x, p.y), outline) for p in pts):
            over.append(ob.name)
    rep["components_overhanging_the_body_outline"] = over
    rep["belly_clearance_over_30mm_book_mm"] = FLOOR_Z[0] - 30.0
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
    return {1: dict(swing_deg=min(SWING, 15), foot=(165.0, 32.0)), 2: dict(swing_deg=-min(SWING, 15), foot=(165.0, 32.0))}


def tripod_pose_legs():
    s = min(SWING, 12)
    return {k: (dict(swing_deg=s, foot=(165.0, 26.0)) if k % 2 == 0 else dict(swing_deg=-s, foot=(163.0, 0.6))) for k in K}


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
        hdr = (b"Jarvis hexapod v2 - " + ob.name.encode()[:50])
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
    sh.shadow_intensity = 0.4
    sh.show_object_outline = False
    try:
        s.display.render_aa = '16'
    except Exception:
        pass
    s.view_settings.view_transform = 'Standard'
    if s.world is None:
        s.world = bpy.data.worlds.new("World")
    s.world.color = (0.93, 0.94, 0.96)
    cam_d = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_d)
    C_REF.objects.link(cam)
    s.camera = cam
    cam_d.clip_start, cam_d.clip_end = 1, 6000
    O = bpy.data.objects
    chamber = [O["PCA9685 board 1"], O["PCA9685 board 2"], O["Servo buck 6V 5A"], O["Speaker 3525 box"], O["Round display"],
               O["Power switch (round rocker)"], O["XIAO ESP32-S3 Sense stack"], O["Wi-Fi antenna"]]
    shots = [
        ("hexapod_3q.png", 'PERSP', (-420, 600, 300), (0, 20, 60), 1500, 1100, None, [], False),
        ("hexapod_low.png", 'PERSP', (-120, 560, 90), (0, 0, 70), 1500, 1100, None, [], False),
        ("hexapod_front.png", 'ORTHO', (0, 1000, 90), (0, 0, 90), 1300, 1000, None, [], False),
        ("hexapod_side.png", 'ORTHO', (1000, 0, 90), (0, 0, 90), 1300, 1000, None, [], False),
        ("hexapod_top.png", 'ORTHO', (0, 0, 1000), (0, 0, 0), 1100, 1100, None, [], False),
        ("hexapod_inside_dome.png", 'PERSP', (-420, 600, 360), (0, 0, 70), 1500, 1100, None, [dome, pod], False),
        ("hexapod_inside_tray.png", 'PERSP', (-420, 600, 360), (0, 0, 55), 1500, 1100, None, [dome, pod, deck] + chamber, False),
        ("hexapod_step_pose.png", 'PERSP', (-480, 640, 300), (0, 100, 40), 1500, 1100, "step", [], True),
        ("hexapod_walk_pose.png", 'PERSP', (-420, 600, 300), (0, 20, 60), 1500, 1100, "walk", [], False),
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
            cam_d.ortho_scale = 420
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
                r.view_location = (0.0, 0.0, 70.0)
                r.view_distance = 700.0
                r.view_rotation = Euler((radians(68), 0.0, radians(215))).to_quaternion()
    bpy.context.scene.frame_current = 1
    for o in bpy.data.objects:
        o.select_set(False)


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

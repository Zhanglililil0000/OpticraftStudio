"""Nominal Opticraft layout solids in mm. X is the optical or travel axis."""
from math import sin, cos, tau

from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeSphere
from OCP.gp import gp_Pnt
from upgrade_mounts_16 import disk, slab, wheel
from upgrade_platform_15 import cylinder, cut, extrude, plate


def box(x, y, z, length, width, height):
    return BRepPrimAPI_MakeBox(gp_Pnt(x, y, z), length, width, height).Shape()


def ring(x, z, outer, bore, depth):
    return cut(disk(x, 0, z, outer, depth), disk(x-1, 0, z, bore, depth+2))


def frame(x, depth, half, bevel, height):
    a, b = half, half-bevel
    return slab(x, depth, [(y, height+z) for y, z in
                [(-b,-a),(b,-a),(a,-b),(a,b),(b,a),(-b,a),(-a,b),(-a,-b)]])


def mount():
    back = cut(frame(-6, 12, 25.4, 6, 25.4), disk(-7, 0, 25.4, 16, 15))
    yield cut(back, cylinder(0, 0, -1, 2, 9))
    face = cut(frame(9, 8.1, 25.4, 6, 25.4), disk(8, 0, 25.4, 12.1, 11))
    yield cut(face, disk(10.2, 0, 25.4, 12.8, 8))
    for y, z in [(-17, 8.4), (17, 8.4), (-17, 42.4)]:
        yield disk(6, y, z, 2.5, 3)
        yield disk(-13, y, z, 1.8, 7)
        yield wheel(-13, y, z, 5, 5, 24)


def xy_mount():
    body = cut(frame(-6, 14, 22.5, 5, 22.5), disk(-7, -.44, 25.91, 11.7, 16))
    body = cut(body, disk(1.4, -.44, 25.91, 12.8, 7))
    yield cut(body, cylinder(0, 0, -1, 2, 9))
    yield cylinder(0, 0, 45, 2, 10)
    yield cylinder(0, 0, 55, 5, 10.41)
    yield box(-2, 22.5, 23.91, 4, 7, 4)
    yield box(-4, 29.5, 21.91, 8, 9.56, 8)


def fixed_mount():
    yield ring(-5, 25.4, 14.7, 11.7, 2)
    yield ring(-3, 25.4, 14.7, 12.8, 8)
    foot = cut(box(-5, -7, 0, 10, 14, 15), disk(-6, 0, 25.4, 14.7, 12))
    yield cut(foot, cylinder(0, 0, -1, 2, 9))


def rotation():
    yield ring(-8, 28, 19, 11.7, 2.7)
    yield ring(-5.3, 28, 19, 12.8, 14.1)
    yield ring(-8, 28, 27.75, 19.1, 13)
    yield ring(5, 28, 24, 19, 3)
    for i in range(36):
        a = tau*i/36
        yield disk(5, 26*cos(a), 28+26*sin(a), .75 if i % 3 == 0 else .35, .3)
    yield cut(box(-7, -8, 0, 11, 16, 3), disk(-8, 0, 28, 27.75, 14))


def iris():
    yield cut(ring(-4, 21.5, 22, 16, 8), box(-5, -24, -2, 10, 48, 2))
    yield ring(-1, 21.5, 16, 12.5, 2)
    yield cylinder(0, 0, 43.5, 1, 6)
    yield cylinder(0, 0, 49.5, 2.2, 4)


def retarder(count):
    rim = ring(-3, 0, 12.7, 5, 3)
    for i in range(count):
        rim = cut(rim, disk(-1, 2*i-count+1, 10, .55, 2))
    yield rim
    yield disk(-2, 0, 0, 5, 1)


def cube():
    h = 7.5
    for corner in [(h, -h), (-h, h)]:
        yield extrude([(-h, -h), corner, (h, h)], 0, 15)


def laser():
    yield disk(-40, 0, 8, 8, 62)
    yield disk(22, 0, 8, 7, 4)
    yield ring(26, 8, 8, 1.5, 14)


def detector():
    yield ring(-14.3, 10, 10, 4, 4)
    yield disk(-14.3, 0, 10, 4, 4)
    yield disk(-10.3, 0, 10, 10, 26)
    yield ring(15.7, 10, 5, 2, 8)


def low_platform():
    body = plate(24.3, 3.2, 0, 12)
    for x, y in [(0, 0)] + [(x, y) for x in (-12.5, 12.5) for y in (-12.5, 12.5)]:
        body = cut(body, cylinder(x, y, -1, 2.25, 14))
        body = cut(body, cylinder(x, y, 7.5, 4, 5))
    yield body


def stage(sign):
    """Two rails, side drive and follower. Deck top stays at Z=23 throughout travel."""
    base = extrude([(-40,-21),(-36,-25),(36,-25),(40,-21),
                    (40,21),(36,25),(-36,25),(-40,21)], 0, 7)
    for x in (-32, 32):
        for y in (-12.5, 12.5):
            base = cut(base, cylinder(x, y, -1, 2.4, 9))
            base = cut(base, cylinder(x, y, 4, 4, 4))
    fixed = [base] + [box(-37, y-3, 7, 74, 6, 6) for y in (-9, 9)]
    y = sign*32
    fixed.extend([disk(-47, y, 16, 1.8, 85), wheel(-47, y, 16, 6, 8, 32)])
    for x in (-35, 31):
        bracket = box(x, min(sign*25, sign*38), 2, 4, 13, 19)
        fixed.append(cut(bracket, disk(x-1, y, 16, 2, 6)))
    deck = plate(24, 4, 13, 10)
    for x in (-12.5, 0, 12.5):
        for v in (-12.5, 0, 12.5):
            deck = cut(deck, cylinder(x, v, 15, 2, 10))
    follower = box(-5, min(sign*24, sign*36), 12, 10, 12, 9)
    return fixed, [deck, cut(follower, disk(-6, y, 16, 2, 12))]


SOLIDS = {
    'mirror-1inch': lambda: [disk(-5, 0, 0, 12.7, 5)],
    'mirror-mount-1inch': mount,
    'xy-lens-mount-1inch': xy_mount,
    'fixed-lens-mount-1inch': fixed_mount,
    'rotation-mount-1inch': rotation,
    'iris-25mm': iris,
    'half-wave-plate-1inch': lambda: retarder(1),
    'quarter-wave-plate-1inch': lambda: retarder(2),
    'beam-splitter-cube-15mm': cube,
    'pbs-cube-15mm': cube,
    'diode-laser-source': laser,
    'beam-entry': lambda: [disk(-.5, 0, 0, 1, 1)],
    'optical-crystal-10mm': lambda: [box(-5, -5, 0, 10, 10, 10)],
    'beam-dump': lambda: [cut(frame(-2, 4, 10, 2, 10), disk(-3, 0, 10, 7, 3))],
    'detector-probe': detector,
    'plano-convex-lens-1inch': lambda: [BRepAlgoAPI_Common(
        disk(0, 0, 0, 12.7, 6), BRepPrimAPI_MakeSphere(gp_Pnt(-40, 0, 0), 45).Shape()).Shape()],
    'square-platform-486-low': low_platform,
}

"""Optical references and mounting transforms shared by the layout views."""

from dataclasses import replace
from math import cos, radians, sin

from project import OPTICAL_REFERENCE
from schematic_symbols import component_symbol


PLACEHOLDER_OPTICAL_POINT = (0.0, 0.0, 15.0)
POST_RADIUS_MM = 6.25


def rotate_xy(x, y, yaw_deg):
    angle = radians(yaw_deg)
    c, s = cos(angle), sin(angle)
    return c * x - s * y, s * x + c * y


def carriage_center(stage):
    dx, dy = rotate_xy(stage.stage_position_mm, 0, stage.yaw_deg)
    return stage.x_mm + dx, stage.y_mm + dy


def carried_placement(previous, target, payload):
    old_x, old_y = carriage_center(previous)
    new_x, new_y = carriage_center(target)
    angle = target.yaw_deg - previous.yaw_deg
    dx, dy = rotate_xy(payload.x_mm - old_x, payload.y_mm - old_y, angle)
    yaw = (payload.yaw_deg + angle + 180) % 360 - 180 if angle else payload.yaw_deg
    return replace(payload, x_mm=new_x + dx, y_mm=new_y + dy, yaw_deg=yaw)


def carry_stage_payloads(placements, links, updates):
    updated = updates.copy()
    for stage, payloads in links.items():
        if stage not in updates:
            continue
        target = updates[stage]
        if target is None:
            updated.update(dict.fromkeys(payloads))
        else:
            previous = placements[stage]
            for payload in payloads:
                # A group move may supply the payload's destination directly.
                if payload not in updates:
                    updated[payload] = carried_placement(previous, target, placements[payload])
    return updated


def beam_height_for(part, height):
    return None if component_symbol(part) == "translation_stage" else height


def has_post(part):
    return component_symbol(part) not in {"beam_entry", "translation_stage"}


def minimum_beam_height(optical_point, lowest_z=0.0):
    point = PLACEHOLDER_OPTICAL_POINT if optical_point is None else optical_point
    return float(point[2] - min(lowest_z, 0.0))


def mounting_origin(placement, optical_point, beam_height=None):
    point = PLACEHOLDER_OPTICAL_POINT if optical_point is None else optical_point
    x, y = placement.x_mm, placement.y_mm
    if placement.reference == OPTICAL_REFERENCE:
        dx, dy = rotate_xy(point[0], point[1], placement.yaw_deg)
        x, y = x - dx, y - dy
    z = 0.0 if beam_height is None else beam_height - point[2]
    return x, y, z


def table_point(point, placement, optical_point, beam_height=None):
    origin = mounting_origin(placement, optical_point, beam_height)
    x, y = rotate_xy(point[0], point[1], placement.yaw_deg)
    return x + origin[0], y + origin[1], point[2] + origin[2]


def optical_placement(placement, optical_point):
    if placement.reference == OPTICAL_REFERENCE:
        return placement
    point = PLACEHOLDER_OPTICAL_POINT if optical_point is None else optical_point
    x, y, _ = table_point(point, placement, point)
    return replace(placement, x_mm=float(x), y_mm=float(y), reference=OPTICAL_REFERENCE)

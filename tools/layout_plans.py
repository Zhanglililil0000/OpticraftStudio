"""Draw OCS-TS25 stages and their accessory plates in local mm for Layout."""
from pathlib import Path
import json
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from cad_assets import Alignment, decode_mesh, plan_footprint
from stage_motion import stage_body

STAGES = ("ocs-ts25-l", "ocs-ts25-r")
PLATES = ("square-platform-486", "square-platform-486-low")


def plan_svg(slug, section):
    # Local +Y points up on the board. Reflect just the drive for the other hand.
    side = -1 if slug.endswith("-r") else 1
    paths = []

    def rect(x, y, w, h, color, radius=0.5):
        paths.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{color}"/>')

    def holes(xs, ys, radius, bore):
        for x in xs:
            for y in ys:
                paths.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="#e4ecf2"/>')
                paths.append(f'<circle cx="{x}" cy="{y}" r="{bore}" fill="#627b90" stroke="none"/>')

    if section == "fixed":
        box = "-48 -26 89 65" if side == 1 else "-48 -39 89 65"
        paths.append('<path d="M-40 -21L-36 -25H36L40 -21V21L36 25H-36L-40 21Z" fill="#94a9ba"/>')
        rect(-39, -20, 78, 40, "#b4c4d1", 2)
        for y in (-9, 9):
            rect(-27, y-3, 54, 6, "#819aaf")
            rect(-27, y-1.6, 54, 3.2, "#d6e1e8")
        holes((-32, 32), (-12.5, 12.5), 4, 2.4)
        paths.append(f'<g transform="scale(1,{side})">')
        rect(-40, 30.2, 78, 3.6, "#738ca0")
        rect(-40, 30.7, 78, 1, "#d2dee6")
        for x in (-35, 31):
            rect(x, 25, 4, 13, "#94abbd", 1)
        rect(-47, 26, 8, 12, "#526e85", 1)
        for x in (-45, -43, -41):
            paths.append(f'<path d="M{x} 27V37" stroke="#aec2d1" stroke-width=".65"/>')
        paths.append('</g>')
    elif section == "moving":
        box = "-25 -25 50 62" if side == 1 else "-25 -37 50 62"
        paths.append(f'<g transform="scale(1,{side})">')
        rect(-5, 23, 10, 13, "#91b6ca", 1)
        rect(-3, 31, 6, 2, "#d5e8ef")
        paths.append('</g>')
        paths.append('<path d="M-24 -20L-20 -24H20L24 -20V20L20 24H-20L-24 20Z" fill="#b6d3df"/>')
        rect(-21, -21, 42, 42, "#cce1e9", 2)
        holes((-12.5, 0, 12.5), (-12.5, 0, 12.5), 2, 1.4)
    elif section == "body" and slug in PLATES:
        box = "-25 -25 50 50"
        paths.append('<path d="M-24.3 -21.1L-21.1 -24.3H21.1L24.3 -21.1V21.1L21.1 24.3H-21.1L-24.3 21.1Z" fill="#afc1d0"/>')
        rect(-22.5, -22.5, 45, 45, "#d3dfe7", 3)
        pitch, rim, bore = (12.5, 4, 2.25) if slug.endswith("-low") else (12, 2.1, 1.65)
        holes((-pitch, pitch), (-pitch, pitch), rim, bore)
        holes((0,), (0,), rim, bore)
    else:
        raise ValueError((slug, section))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">\n'
            '<g id="opticraft-filled-plan" stroke="#506b81" stroke-width=".48" stroke-linejoin="round">\n'
            + "\n".join(paths) + "\n</g>\n</svg>\n")


def write_plans(pack, drawings):
    drawings.mkdir(parents=True, exist_ok=True)
    path = drawings / "plan_views.json"
    saved = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
    owned = STAGES + PLATES
    plans = {key: value for key, value in saved.items()
             if not any(v["svg"].startswith(owned) for v in value["views"].values())}
    with ZipFile(pack) as archive:
        for part in json.loads(archive.read("parts.json")):
            slug = part["part_id"].split(".")[-1]
            if slug not in owned:
                continue
            assets = part["assets"]
            mesh = decode_mesh(archive.read(assets["mesh"]["path"]))
            frame = Alignment.from_json(json.dumps(part["alignment"]))
            views = {}
            groups = [(0, "fixed"), (1, "moving")] if slug in STAGES else [(None, "body")]
            for index, section in groups:
                piece = stage_body(mesh, index)
                name = f"{slug}-{section}.svg"
                (drawings/name).write_text(plan_svg(slug, section), encoding="utf8", newline="\n")
                views[section] = dict(svg=name, outline=plan_footprint(piece, frame),
                                      lowest_z=float(frame.transform(piece.points)[:, 2].min()))
            plans[assets["source"]["sha256"]] = dict(alignment=part["alignment"], views=views,
                                                     mesh_sha256=assets["mesh"]["sha256"])
    path.write_text(json.dumps(plans, indent=2)+"\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    write_plans(ROOT/"dlc/builtin/OpticraftStudio-Defaults.opticraft-dlc", ROOT/"assets/layout")

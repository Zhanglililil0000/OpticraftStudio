"""Read and validate a component DLC before it reaches the local catalog."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import PurePosixPath
from xml.etree import ElementTree
from zipfile import ZipFile

from asset_library import identity
from library_types import MAX_REVISION, pack_categories, pack_component_types
from mirror_assembly import validate_assembly_interfaces
from stage_motion import StageTravel


APP_API = 1
GEOMETRY_FORMATS = {"source": (".step", ".stp", ".ply", ".stl"), "mesh": (".vtp",), "top_view": (".svg",)}
ARTWORK_FORMATS = {"thumbnail": (".png", ".jpg", ".jpeg", ".webp")}
DOCUMENT_LIMITS = {"manifest.json": 1024 * 1024, "parts.json": 4 * 1024 * 1024}
ASSET_LIMIT = 128 * 1024 * 1024


@dataclass(frozen=True)
class PackPart:
    metadata: dict
    alignment: str
    original: bytes
    mesh: bytes
    top_view: bytes
    thumbnail: bytes | None = None


@dataclass(frozen=True)
class ComponentPack:
    manifest: dict
    digest: str
    parts: tuple[PackPart, ...]


def require_text(data, keys):
    for key in keys:
        value = data[key]
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            raise ValueError(f"Enter a value for {key} without leading or trailing spaces.")


def member_path(name):
    if not isinstance(name, str) or not name:
        raise ValueError("Enter a relative pack path.")
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name or path.as_posix() != name:
        raise ValueError(f"Invalid pack path: {name}")
    return path


def archive_members(archive):
    names = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
    if len(names) != len({name.casefold() for name in names}):
        raise ValueError("The pack contains duplicate file paths.")
    return names


def read_member(archive, name, size_limit):
    member_path(name)
    entry = archive.getinfo(name)
    if entry.is_dir() or not 0 < entry.file_size <= size_limit:
        raise ValueError(f"Invalid pack file size: {name}")
    return archive.read(entry)


def validate_artwork(role, name, contents):
    formats = GEOMETRY_FORMATS["top_view"] if role == "top_view" else ARTWORK_FORMATS[role]
    if member_path(name).suffix.casefold() not in formats:
        raise ValueError(f"Unexpected file format for {role}: {name}")
    if role == "thumbnail":
        from PySide6.QtGui import QImage

        if QImage.fromData(contents).isNull():
            raise ValueError(f"Invalid thumbnail image: {name}")
        return
    svg = ElementTree.fromstring(contents)
    if svg.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError(f"Invalid SVG top view: {name}")
    for element in svg.iter():
        if (element.tag.rsplit("}", 1)[-1] in ("script", "foreignObject")
                or any(key.rsplit("}", 1)[-1] == "href" and not value.startswith("#")
                       for key, value in element.attrib.items())):
            raise ValueError(f"The top view needs inline SVG geometry: {name}")


def read_part(read_file, part):
    from cad_assets import Alignment, decode_mesh

    assets = part["assets"]
    for role in GEOMETRY_FORMATS:
        if role not in assets:
            raise ValueError(f"The model needs a {role} asset.")
    files = {}
    for role, asset in assets.items():
        name = asset["path"]
        filename = member_path(name)
        extensions = GEOMETRY_FORMATS.get(role)
        if extensions is not None and filename.suffix.casefold() not in extensions:
            raise ValueError(f"Unexpected file format for {role}: {name}")
        contents = read_file(name, ASSET_LIMIT)
        if hashlib.sha256(contents).hexdigest() != asset["sha256"]:
            raise ValueError(f"Asset checksum differs: {name}")
        if role == "top_view" or role in ARTWORK_FORMATS:
            validate_artwork(role, name, contents)
        files[role] = contents
    alignment = Alignment.from_json(json.dumps(part["alignment"], allow_nan=False))
    travel = StageTravel.from_metadata(part)
    mesh = decode_mesh(files["mesh"])
    if travel is not None:
        travel.validate_mesh(mesh)
    return PackPart(part, alignment.to_json(), files["source"], files["mesh"], files["top_view"], files.get("thumbnail"))


def invalid_number(value):
    raise ValueError(f"Use finite JSON numbers. Found {value}.")


def validate_pack(read_file):
    """Validate manifest, parts and assets from a ZIP or an editor draft."""
    manifest_bytes = read_file("manifest.json", DOCUMENT_LIMITS["manifest.json"])
    manifest = json.loads(manifest_bytes, parse_constant=invalid_number)
    if (manifest["format"] != "opticraft.component-pack" or type(manifest["schema_version"]) is not int
            or manifest["schema_version"] != 1):
        raise ValueError("Unsupported component pack format or schema version.")
    require_text(manifest, ("pack_id", "publisher"))
    manifest.setdefault("version", "1.0.0")
    require_text(manifest, ("version",))
    if "name" in manifest:
        require_text(manifest, ("name",))
    minimum, maximum = (manifest["app_api"][key] for key in ("min", "max_exclusive"))
    if type(minimum) is not int or type(maximum) is not int or not minimum <= APP_API < maximum:
        raise ValueError("The pack requires a different application API.")
    units = manifest.get("units", {})
    if not isinstance(units, dict) or any(units.get(key, expected) != expected
                                         for key, expected in (("length", "mm"), ("angle", "deg"), ("wavelength", "nm"))):
        raise ValueError("Use mm, deg and nm in the component pack.")
    categories = pack_categories(manifest)
    types = pack_component_types(manifest)

    part_bytes = read_file("parts.json", DOCUMENT_LIMITS["parts.json"])
    parts = json.loads(part_bytes, parse_constant=invalid_number)
    if not isinstance(parts, list) or not parts:
        raise ValueError("The pack requires a nonempty part list.")
    validated = []
    part_ids = set()
    for index, part in enumerate(parts, 1):
        try:
            require_text(part, ("part_id", "type_id", "name"))
            require_text(part, tuple(key for key in ("brand_id", "brand", "number") if key in part))
            revision = part.setdefault("revision", 1)
            if type(revision) is not int or not 1 <= revision <= MAX_REVISION:
                raise ValueError("Invalid legacy model metadata.")
            if "category_hint" in part:
                require_text(part, ("category_hint",))
            if "category_id" in part:
                require_text(part, ("category_id",))
                if part["category_id"] not in categories:
                    raise ValueError(f"Define category {part['category_id']} in the DLC manifest.")
            for key in ("geometry_parameters", "parameters", "provenance", "interfaces"):
                if not isinstance(part.get(key, {}), dict):
                    raise ValueError(f"Expected an object for {part['part_id']} {key}.")
            part.pop("_base_type", None)
            part.pop("_type_name", None)
            definition = types.get(part["type_id"])
            if definition:
                part["_base_type"], part["_type_name"] = definition["base_type"], definition["name"]
            validate_assembly_interfaces(dict(part, type_id=part.get("_base_type", part["type_id"])))
            part_id = identity(part["part_id"])
            if part_id in part_ids:
                raise ValueError(f"Duplicate part identity: {part['part_id']}")
            part_ids.add(part_id)
            validated.append(read_part(read_file, part))
        except (OSError, ValueError, TypeError, KeyError, ElementTree.ParseError) as error:
            label = part.get("part_id", index) if isinstance(part, dict) else index
            raise ValueError(f"Part {label} · {error}") from error
    digest = hashlib.sha256(manifest_bytes + b"\0" + part_bytes).hexdigest()
    return ComponentPack(manifest, digest, tuple(validated))


def load_pack(path):
    with ZipFile(path) as archive:
        archive_members(archive)
        return validate_pack(lambda name, limit: read_member(archive, name, limit))

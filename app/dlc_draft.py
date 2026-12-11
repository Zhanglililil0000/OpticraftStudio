"""Editable component pack documents and export through the installer validator."""

import hashlib
import json
import os
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from asset_library import identity
from component_pack import (APP_API, ARTWORK_FORMATS, ASSET_LIMIT, DOCUMENT_LIMITS, GEOMETRY_FORMATS, archive_members,
                            member_path, read_member, validate_artwork, validate_pack)
from library_types import MAX_REVISION, UNCLASSIFIED
from mirror_assembly import PENDING_FRAME


@contextmanager
def source_files(path):
    if path is None:
        def read_file(name, limit):
            raise ValueError(f"The draft needs this asset: {name}")

        yield read_file, ()
    elif path.is_dir():
        def read_file(name, limit):
            file = (path / member_path(name)).resolve()
            if not file.is_relative_to(path) or not file.is_file():
                raise ValueError(f"Asset is missing from the draft folder: {name}")
            with file.open("rb") as stream:
                data = stream.read(limit + 1)
            if not 0 < len(data) <= limit:
                raise ValueError(f"Invalid pack file size: {name}")
            return data

        licenses = tuple(name for name in ("LICENSE", "LICENSE.txt", "LICENSE.md") if (path / name).is_file())
        yield read_file, licenses
    else:
        with ZipFile(path) as archive:
            names = archive_members(archive)
            yield lambda name, limit: read_member(archive, name, limit), names


def part_assets(part):
    assets = part.get("assets")
    if not isinstance(assets, dict):
        raise ValueError("The model needs an assets object.")
    for role in GEOMETRY_FORMATS:
        if not isinstance(assets.get(role), dict) or not assets[role].get("path"):
            raise ValueError(f"Enter a path for the {role} asset.")
    return {role: asset for role, asset in assets.items()
            if role in GEOMETRY_FORMATS | ARTWORK_FORMATS
            or (isinstance(asset, dict) and "path" in asset and "sha256" in asset)}


def part_key(part):
    value = part.get("part_id")
    return identity(value) if isinstance(value, str) and value else None


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


@dataclass
class PackDraft:
    path: Path | None
    manifest: dict
    parts: list[dict]
    original: dict[str, bytes]
    released: bool
    staged: dict[str, bytes] = field(default_factory=dict)

    @classmethod
    def create(cls, pack_id="", publisher=""):
        manifest = {
            "format": "opticraft.component-pack", "schema_version": 1, "pack_id": pack_id,
            "version": "1.0.0", "publisher": publisher, "app_api": {"min": APP_API, "max_exclusive": APP_API + 1},
            "units": {"length": "mm", "angle": "deg", "wavelength": "nm"},
        }
        return cls(None, manifest, [], {"manifest.json": json_bytes(manifest), "parts.json": json_bytes([])}, False)

    @classmethod
    def open(cls, path):
        path = Path(path).resolve()
        with source_files(path) as (read_file, _):
            original = {name: read_file(name, limit) for name, limit in DOCUMENT_LIMITS.items()}
        manifest = json.loads(original["manifest.json"])
        parts = json.loads(original["parts.json"])
        if not isinstance(manifest, dict) or not isinstance(parts, list) or any(not isinstance(part, dict) for part in parts):
            raise ValueError("The draft needs a manifest object and a list of model objects in parts.json.")
        return cls(path, manifest, parts, original, path.is_file())

    @contextmanager
    def files(self):
        with source_files(self.path) as (read_source, extras):
            def read_file(name, limit):
                if name not in self.staged:
                    return read_source(name, limit)
                data = self.staged[name]
                if not 0 < len(data) <= limit:
                    raise ValueError(f"Invalid pack file size: {name}")
                return data

            yield read_file, extras

    def add_model(self):
        self.parts.append({"name": "", "part_id": "", "revision": 1, "type_id": UNCLASSIFIED, "assets": {}})
        return len(self.parts) - 1

    def read_asset(self, index, role):
        asset = self.parts[index].get("assets", {}).get(role, {})
        name = asset.get("path")
        if not name:
            return None
        with self.files() as (read_file, _):
            return read_file(name, ASSET_LIMIT)

    def stage_assets(self, index, files):
        assets = {}
        staged = {}
        for role, (filename, data) in files.items():
            if not 0 < len(data) <= ASSET_LIMIT:
                raise ValueError(f"Invalid pack file size: {filename}")
            digest = hashlib.sha256(data).hexdigest()
            name = f"geometry/{digest}/{Path(filename).name}"
            member_path(name)
            assets[role] = {"path": name, "sha256": digest}
            staged[name] = data
        part = self.parts[index]
        part["assets"] = {**part.get("assets", {}), **assets}
        self.staged.update(staged)

    def set_geometry(self, index, alignment, files, *, verified):
        part = self.parts[index]
        previous_source = part.get("assets", {}).get("source", {}).get("sha256")
        coordinates = json.loads(alignment.to_json())
        provenance = part.get("provenance", {})
        if not isinstance(provenance, dict):
            raise ValueError("Enter a provenance object in Parameters / Interfaces.")
        provenance = provenance.copy()
        if verified:
            if provenance.get("alignment_status") == "estimated_from_bounds":
                provenance.pop("alignment_status")
        else:
            provenance["alignment_status"] = "estimated_from_bounds"
        self.stage_assets(index, files)
        part["alignment"] = coordinates
        if provenance or "provenance" in part:
            part["provenance"] = provenance
        if ("source" in files and previous_source != part["assets"]["source"]["sha256"]
                and isinstance(part.get("interfaces"), dict)):
            part["interfaces"] = {key: dict(PENDING_FRAME) for key in part["interfaces"]}

    def attach_artwork(self, index, role, path):
        path = Path(path)
        with path.open("rb") as stream:
            data = stream.read(ASSET_LIMIT + 1)
        if not 0 < len(data) <= ASSET_LIMIT:
            raise ValueError(f"Invalid pack file size: {path.name}")
        validate_artwork(role, path.name, data)
        self.stage_assets(index, {role: (path.name, data)})

    def refresh_checksums(self, indices):
        updated = {}
        with self.files() as (read_file, _):
            for index in indices:
                checksums = {}
                for role, asset in part_assets(self.parts[index]).items():
                    data = read_file(asset["path"], ASSET_LIMIT)
                    checksums[role] = dict(asset, sha256=hashlib.sha256(data).hexdigest())
                updated[index] = {**self.parts[index]["assets"], **checksums}
        for index, assets in updated.items():
            self.parts[index]["assets"] = assets

    def release_documents(self):
        old_manifest = json.loads(self.original["manifest.json"])
        old_parts = json.loads(self.original["parts.json"])
        parts = deepcopy(self.parts)
        old_pack = old_manifest.get("pack_id")
        pack_id = self.manifest.get("pack_id")
        same_pack = isinstance(old_pack, str) and isinstance(pack_id, str) and identity(old_pack) == identity(pack_id)
        if self.released and same_pack:
            ids = {part_key(part): part for part in old_parts if part_key(part)}
            for part in parts:
                previous = ids.get(part_key(part))
                if previous is None:
                    continue
                revision = part.get("revision", 1)
                origin = previous.get("revision", 1)
                if type(revision) is not int or type(origin) is not int or not 1 <= revision <= MAX_REVISION:
                    continue
                if revision < origin:
                    raise ValueError(f"{part['part_id']} · The revision must be at least {origin}.")
                if revision == origin and part != previous:
                    if origin == MAX_REVISION:
                        raise ValueError(f"{part['part_id']} · The maximum revision number has been reached.")
                    part["revision"] = origin + 1
        return {
            name: self.original[name] if current == previous else json_bytes(current)
            for name, current, previous in (
                ("manifest.json", self.manifest, old_manifest), ("parts.json", parts, old_parts)
            )
        }

    def validate_documents(self, documents, source_read):
        contents = {}

        def checked_read(name, limit):
            if name not in contents:
                contents[name] = documents[name] if name in documents else source_read(name, limit)
            data = contents[name]
            if not 0 < len(data) <= limit:
                raise ValueError(f"Invalid pack file size: {name}")
            return data

        pack = validate_pack(checked_read)
        if len(contents) != len({name.casefold() for name in contents}):
            raise ValueError("Use a single spelling for each pack file path.")
        return pack, contents

    def validate(self):
        with self.files() as (read_file, _):
            pack, _ = self.validate_documents(self.release_documents(), read_file)
        return pack

    def export(self, destination):
        destination = Path(destination)
        if destination.suffix.casefold() != ".opticraft-dlc":
            raise ValueError("Use the .opticraft-dlc extension for the new file.")
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(f"Choose a new file name: {destination.name}")
        documents = self.release_documents()
        with self.files() as (read_file, additional):
            pack, contents = self.validate_documents(documents, read_file)
            spellings = {name.casefold() for name in contents}
            original_assets = set()
            if self.released:
                for part in json.loads(self.original["parts.json"]):
                    assets = part.get("assets")
                    if isinstance(assets, dict):
                        original_assets.update(asset["path"].casefold() for asset in assets.values()
                                               if isinstance(asset, dict) and isinstance(asset.get("path"), str))
            extras = [name for name in additional if name.casefold() not in spellings | original_assets]
            with TemporaryDirectory(prefix=".opticraft-dlc-", dir=destination.parent) as temp:
                pending = Path(temp) / destination.name
                with ZipFile(pending, "w", compression=ZIP_DEFLATED) as archive:
                    for name, data in contents.items():
                        archive.writestr(name, data)
                    for name in extras:
                        archive.writestr(name, read_file(name, ASSET_LIMIT))
                if os.name == "nt":
                    pending.rename(destination)
                else:
                    os.link(pending, destination)
        return pack

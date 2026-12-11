"""Install a DLC into a separate preview catalog."""

import argparse
import os
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from catalog import Catalog
from component_pack import load_pack


def make_preview(pack_path, destination):
    pack = load_pack(pack_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="opticraft-pack-", dir=destination.parent) as directory:
        temporary = Path(directory) / "preview.sqlite3"
        count = Catalog(temporary).install_pack(pack)
        if os.name == "nt":
            temporary.rename(destination)
        else:
            os.link(temporary, destination)
    return pack.manifest, count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("--db", required=True, type=Path, help="New preview catalog path")
    args = parser.parse_args()
    try:
        manifest, count = make_preview(args.pack, args.db)
    except (OSError, ValueError, TypeError, KeyError, BadZipFile, ParseError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")
    print(f"{manifest['pack_id']} {manifest['version']} | {count} parts | {args.db}")


if __name__ == "__main__":
    main()

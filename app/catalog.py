"""SQLite storage for the application-wide component catalog."""

import hashlib
import json
import re
import sqlite3
import unicodedata
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path

from asset_library import identity, is_archived_model
from dlc_support import BUILTIN_PACK_ID, DlcModel, DlcRequirement, distinguish_dlc_models, dlc_name, migrated_stage, STAGE_SUCCESSORS
from library_types import (MAX_REVISION, PART_TYPES, TYPES_BY_SYMBOL, UNCLASSIFIED, DlcComponentType,
                           category_path, has_model, model_key, pack_categories)
from mirror_assembly import adds_interfaces
from purchase_part import PurchasePart


EFFECTIVE_TYPE = """COALESCE(
    known_type(COALESCE(json_extract(r.metadata, '$._base_type'), json_extract(r.metadata, '$.type_id'))),
    o.type_id, r.type_id
)"""
CURRENT_MODEL = """EXISTS (
    SELECT 1 FROM current_dlc p JOIN library_pack_part x ON x.pack_id = p.pack_id AND x.version = p.version
    WHERE p.pack_id = r.pack_id AND x.model_id = r.model_id AND x.revision = r.revision
)"""
CATALOG_REVISION_VIEW = """
    CREATE VIEW catalog_revision AS
    SELECT m.id AS model_id, 1 AS is_baseline, json_extract(lm.metadata, '$.revision') AS revision,
           lm.part_id, lm.type_id, lm.pack_id, lm.pack_version, lm.metadata,
           cad.source_name, cad.digest, cad.alignment, d.svg AS top_view, cad.mesh_override, cad.mesh_digest
    FROM model m
    LEFT JOIN library_model lm ON lm.model_id = m.id
    LEFT JOIN model_cad cad ON cad.model_id = m.id
    LEFT JOIN model_top_view d ON d.model_id = m.id AND d.digest = cad.digest AND d.alignment = cad.alignment
    UNION ALL
    SELECT r.model_id, 0, r.revision, lm.part_id, lm.type_id, lm.pack_id, r.pack_version, r.metadata,
           r.source_name, r.digest, r.alignment,
           CASE WHEN r.digest = json_extract(r.metadata, '$.assets.source.sha256')
                AND r.alignment = r.svg_alignment THEN r.svg END,
           r.mesh_override, r.mesh_digest
    FROM library_revision r JOIN library_model lm ON lm.model_id = r.model_id
"""


def known_type(type_id):
    if type_id is None:
        return None
    return type_id if type_id in PART_TYPES else UNCLASSIFIED


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[^\w.]+", "", text)


def required(value, label):
    value = value.strip()
    if not value:
        raise ValueError(f"Enter a {label}.")
    return value


class Catalog:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS category (
                        id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE
                    );
                    CREATE TABLE IF NOT EXISTS spec (
                        id INTEGER PRIMARY KEY,
                        category_id INTEGER NOT NULL REFERENCES category(id),
                        name TEXT NOT NULL,
                        keywords TEXT NOT NULL DEFAULT '',
                        UNIQUE(category_id, name)
                    );
                    CREATE TABLE IF NOT EXISTS model (
                        id INTEGER PRIMARY KEY,
                        spec_id INTEGER NOT NULL REFERENCES spec(id),
                        maker TEXT NOT NULL,
                        number TEXT NOT NULL,
                        maker_key TEXT NOT NULL,
                        number_key TEXT NOT NULL,
                        UNIQUE(maker_key, number_key),
                        UNIQUE(spec_id, id)
                    );
                    CREATE INDEX IF NOT EXISTS model_spec ON model(spec_id);
                    CREATE TABLE IF NOT EXISTS default_model (
                        spec_id INTEGER PRIMARY KEY REFERENCES spec(id),
                        model_id INTEGER NOT NULL,
                        FOREIGN KEY (spec_id, model_id) REFERENCES model(spec_id, id)
                    );
                    PRAGMA user_version = 1;
                    COMMIT;
                """)
                version = 1
            if version == 1:
                db.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE IF NOT EXISTS cad_source (
                        digest TEXT PRIMARY KEY,
                        original BLOB NOT NULL,
                        mesh BLOB NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS model_cad (
                        model_id INTEGER PRIMARY KEY REFERENCES model(id),
                        digest TEXT NOT NULL REFERENCES cad_source(digest),
                        source_name TEXT NOT NULL,
                        alignment TEXT NOT NULL
                    );
                    PRAGMA user_version = 2;
                    COMMIT;
                """)
            elif version not in (2, 3):
                raise ValueError("This catalog was created by a newer version of OpticraftStudio.")
            # These tables extend the v2 catalog without changing its existing tables.
            db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS library_pack (
                    pack_id TEXT NOT NULL, version TEXT NOT NULL,
                    publisher TEXT NOT NULL, digest TEXT NOT NULL,
                    PRIMARY KEY (pack_id, version)
                );
                CREATE TABLE IF NOT EXISTS library_pack_category (
                    pack_id TEXT NOT NULL, version TEXT NOT NULL, category_id TEXT NOT NULL,
                    name TEXT NOT NULL, group_name TEXT NOT NULL,
                    PRIMARY KEY (pack_id, version, category_id),
                    FOREIGN KEY (pack_id, version) REFERENCES library_pack(pack_id, version)
                );
                CREATE TABLE IF NOT EXISTS library_model (
                    model_id INTEGER PRIMARY KEY REFERENCES model(id) ON DELETE CASCADE,
                    type_id TEXT,
                    part_id TEXT UNIQUE,
                    pack_id TEXT,
                    pack_version TEXT,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    FOREIGN KEY (pack_id, pack_version) REFERENCES library_pack(pack_id, version)
                );
                CREATE TABLE IF NOT EXISTS model_top_view (
                    model_id INTEGER PRIMARY KEY REFERENCES model(id) ON DELETE CASCADE,
                    digest TEXT NOT NULL, alignment TEXT NOT NULL, svg BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS library_thumbnail (
                    model_id INTEGER NOT NULL REFERENCES model(id) ON DELETE CASCADE,
                    revision INTEGER NOT NULL, image BLOB NOT NULL,
                    PRIMARY KEY (model_id, revision)
                );
                CREATE TABLE IF NOT EXISTS model_category_override (
                    model_id INTEGER PRIMARY KEY REFERENCES model(id) ON DELETE CASCADE,
                    type_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS library_removed_model (
                    model_id INTEGER PRIMARY KEY REFERENCES model(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS library_model_alias (
                    maker_key TEXT NOT NULL,
                    number_key TEXT NOT NULL,
                    model_id INTEGER NOT NULL REFERENCES model(id) ON DELETE CASCADE,
                    PRIMARY KEY (maker_key, number_key)
                );
                CREATE TABLE IF NOT EXISTS category_icon (
                    type_id TEXT PRIMARY KEY, symbol TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS library_revision (
                    model_id INTEGER NOT NULL REFERENCES library_model(model_id) ON DELETE CASCADE,
                    revision INTEGER NOT NULL,
                    pack_version TEXT NOT NULL, metadata TEXT NOT NULL,
                    source_name TEXT NOT NULL, digest TEXT NOT NULL REFERENCES cad_source(digest),
                    alignment TEXT NOT NULL, svg BLOB NOT NULL, svg_alignment TEXT NOT NULL,
                    mesh_override BLOB, mesh_digest TEXT,
                    PRIMARY KEY (model_id, revision)
                );
                CREATE TABLE IF NOT EXISTS library_dlc_state (
                    pack_id TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
                    current_version TEXT,
                    bundled_version TEXT,
                    FOREIGN KEY (pack_id, current_version) REFERENCES library_pack(pack_id, version),
                    FOREIGN KEY (pack_id, bundled_version) REFERENCES library_pack(pack_id, version)
                );
                CREATE TABLE IF NOT EXISTS library_removed_release (
                    pack_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    PRIMARY KEY (pack_id, version),
                    FOREIGN KEY (pack_id, version) REFERENCES library_pack(pack_id, version)
                );
                CREATE TABLE IF NOT EXISTS library_pack_part (
                    pack_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    model_id INTEGER NOT NULL REFERENCES model(id) ON DELETE CASCADE,
                    revision INTEGER NOT NULL,
                    PRIMARY KEY (pack_id, version, model_id),
                    FOREIGN KEY (pack_id, version) REFERENCES library_pack(pack_id, version)
                );
                CREATE INDEX IF NOT EXISTS library_pack_part_revision ON library_pack_part(model_id, revision);
                CREATE VIEW IF NOT EXISTS installed_dlc_release AS
                    SELECT p.* FROM library_pack p
                    LEFT JOIN library_removed_release x ON x.pack_id = p.pack_id AND x.version = p.version
                    WHERE x.pack_id IS NULL;
                COMMIT;
            """)
            self._migrate_pack_scope(db)
            db.execute("""
                CREATE VIEW IF NOT EXISTS current_dlc AS
                SELECT p.*, COALESCE(s.enabled, 1) AS enabled
                FROM installed_dlc_release p LEFT JOIN library_dlc_state s ON s.pack_id = p.pack_id
                WHERE p.version = COALESCE(s.current_version, (
                    SELECT candidate.version FROM library_pack candidate
                    JOIN installed_dlc_release x ON x.pack_id = candidate.pack_id AND x.version = candidate.version
                    WHERE candidate.pack_id = p.pack_id ORDER BY candidate.rowid DESC LIMIT 1
                ))
            """)

    @staticmethod
    def _migrate_pack_scope(db):
        db.execute("PRAGMA foreign_keys = OFF")
        try:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("PRAGMA user_version").fetchone()[0] == 2:
                for name in ("available_catalog_revision", "catalog_revision"):
                    db.execute(f"DROP VIEW IF EXISTS {name}")
                db.execute("""
                    CREATE TABLE scoped_model (
                        id INTEGER PRIMARY KEY, spec_id INTEGER NOT NULL REFERENCES spec(id),
                        maker TEXT NOT NULL, number TEXT NOT NULL,
                        maker_key TEXT NOT NULL, number_key TEXT NOT NULL, pack_id TEXT NOT NULL DEFAULT '',
                        UNIQUE(pack_id, maker_key, number_key), UNIQUE(spec_id, id)
                    )
                """)
                db.execute("""
                    INSERT INTO scoped_model
                    SELECT m.id, m.spec_id, m.maker, m.number, m.maker_key, m.number_key, COALESCE(l.pack_id, '')
                    FROM model m LEFT JOIN library_model l ON l.model_id = m.id
                """)
                db.execute("DROP TABLE model")
                db.execute("ALTER TABLE scoped_model RENAME TO model")
                db.execute("CREATE INDEX model_spec ON model(spec_id)")
                db.execute("CREATE INDEX model_sku ON model(maker_key, number_key)")
                db.execute("""
                    CREATE TABLE scoped_library_model (
                        model_id INTEGER PRIMARY KEY REFERENCES model(id) ON DELETE CASCADE, type_id TEXT,
                        part_id TEXT, pack_id TEXT, pack_version TEXT, metadata TEXT NOT NULL DEFAULT '{}',
                        UNIQUE(pack_id, part_id),
                        FOREIGN KEY (pack_id, pack_version) REFERENCES library_pack(pack_id, version)
                    )
                """)
                db.execute("INSERT INTO scoped_library_model SELECT * FROM library_model")
                db.execute("DROP TABLE library_model")
                db.execute("ALTER TABLE scoped_library_model RENAME TO library_model")
                db.execute("ALTER TABLE library_pack ADD COLUMN name TEXT")
                db.execute("ALTER TABLE model_cad ADD COLUMN mesh_override BLOB")
                db.execute("ALTER TABLE model_cad ADD COLUMN mesh_digest TEXT")
                db.execute(CATALOG_REVISION_VIEW)
                db.execute("""
                    CREATE VIEW available_catalog_revision AS
                    SELECT r.* FROM catalog_revision r
                    LEFT JOIN library_dlc_state s ON s.pack_id = r.pack_id
                    LEFT JOIN installed_dlc_release p ON p.pack_id = r.pack_id AND p.version = r.pack_version
                    WHERE r.pack_id IS NULL OR (COALESCE(s.enabled, 1) = 1 AND p.pack_id IS NOT NULL)
                """)
                db.execute("""
                    INSERT OR IGNORE INTO library_pack_part (pack_id, version, model_id, revision)
                    SELECT pack_id, pack_version, model_id, revision FROM catalog_revision
                    WHERE pack_id IS NOT NULL AND revision IS NOT NULL
                """)
                if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                    raise ValueError("The catalog contains invalid model links.")
                db.execute("PRAGMA user_version = 3")
            db.commit()
        finally:
            if db.in_transaction:
                db.rollback()
            db.execute("PRAGMA foreign_keys = ON")

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(str(self.path))) as db:
            db.row_factory = sqlite3.Row
            db.create_function("known_type", 1, known_type, deterministic=True)
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db

    def categories(self):
        with self.connect() as db:
            return db.execute("SELECT id, name FROM category ORDER BY name").fetchall()

    def category_icons(self):
        with self.connect() as db:
            return dict(db.execute("SELECT type_id, symbol FROM category_icon"))

    def set_category_icon(self, type_id, symbol):
        if type_id not in PART_TYPES or (symbol is not None and symbol not in TYPES_BY_SYMBOL):
            raise ValueError("Choose a category and a built-in symbol icon.")
        with self.connect() as db:
            if symbol is None:
                db.execute("DELETE FROM category_icon WHERE type_id = ?", (type_id,))
            else:
                db.execute("""
                    INSERT INTO category_icon VALUES (?, ?)
                    ON CONFLICT(type_id) DO UPDATE SET symbol = excluded.symbol
                """, (type_id, symbol))

    def add_spec(self, category, name, keywords=""):
        category = required(category, "category")
        name = required(name, "specification name")
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO category(name) VALUES (?)", (category,))
            row = db.execute("SELECT id FROM category WHERE name = ?", (category,)).fetchone()
            try:
                return db.execute(
                    "INSERT INTO spec(category_id, name, keywords) VALUES (?, ?, ?)",
                    (row["id"], name, keywords.strip()),
                ).lastrowid
            except sqlite3.IntegrityError as error:
                raise ValueError("This category already contains a specification with that name.") from error

    def add_model(self, spec_id, maker, number, *, purchase=None, type_id=None):
        maker = required(maker, "brand")
        number = required(number, "part number")
        if type_id is not None and type_id not in PART_TYPES:
            raise ValueError("Choose a component category.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM spec WHERE id = ?", (spec_id,)).fetchone():
                raise ValueError("The specification could not be found.")
            model_id = self._add_local_model(db, spec_id, maker, number)
            if purchase is not None or type_id is not None:
                self._save_purchase(db, model_id, purchase or PurchasePart(), type_id=type_id)
            return model_id

    def add_purchase_model(self, type_id, purchase: PurchasePart):
        if type_id not in PART_TYPES:
            raise ValueError("Choose a component category.")
        maker = required(purchase.maker, "brand")
        number = required(purchase.number, "part number")
        definition = PART_TYPES[type_id]
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            spec_id = self._ensure_spec(db, definition.category, definition.name)
            model_id = self._add_local_model(db, spec_id, maker, number)
            self._save_purchase(db, model_id, purchase, type_id=type_id)
            return model_id

    def _add_local_model(self, db, spec_id, maker, number):
        keys = self.model_keys(maker, number)
        self._ensure_available_alias(db, keys)
        existing = db.execute("""
            SELECT m.id, x.model_id AS removed, l.pack_id
            FROM model m LEFT JOIN library_removed_model x ON m.id = x.model_id
            LEFT JOIN library_model l ON m.id = l.model_id
            WHERE m.maker_key = ? AND m.number_key = ? AND m.pack_id = ''
        """, keys).fetchone()
        if existing is not None:
            if existing["removed"] is None or existing["pack_id"] is not None:
                raise ValueError("This brand and part number already exist.")
            model_id = existing["id"]
            db.execute("UPDATE model SET spec_id = ?, maker = ?, number = ? WHERE id = ?",
                       (spec_id, maker, number, model_id))
            db.execute("DELETE FROM library_removed_model WHERE model_id = ?", (model_id,))
            return model_id
        return db.execute(
            "INSERT INTO model(spec_id, maker, number, maker_key, number_key) VALUES (?, ?, ?, ?, ?)",
            (spec_id, maker, number, *keys),
        ).lastrowid

    @staticmethod
    def _ensure_available_alias(db, keys, model_id=None):
        previous = db.execute(
            "SELECT model_id FROM library_model_alias WHERE maker_key = ? AND number_key = ?", keys,
        ).fetchone()
        if previous is not None and previous["model_id"] != model_id:
            raise ValueError("This brand and part number are linked to an earlier CAD assignment.")

    @staticmethod
    def _save_purchase(db, model_id, purchase, *, type_id=None):
        metadata = json.dumps({"coating": purchase.coating, "specifications": purchase.specifications}, ensure_ascii=False)
        db.execute("""
            INSERT INTO library_model (model_id, type_id, metadata)
            VALUES (?, ?, json_object('purchase', json(?)))
            ON CONFLICT(model_id) DO UPDATE SET
                type_id = COALESCE(excluded.type_id, library_model.type_id),
                metadata = json_set(library_model.metadata, '$.purchase', json(?))
        """, (model_id, type_id, metadata, metadata))

    @staticmethod
    def _editable_model(db, model_id):
        record = db.execute("""
            SELECT m.maker_key, m.number_key, l.pack_id, cad.model_id AS has_cad
            FROM model m LEFT JOIN library_model l ON l.model_id = m.id
            LEFT JOIN model_cad cad ON cad.model_id = m.id
            WHERE m.id = ? AND NOT EXISTS (SELECT 1 FROM library_removed_model WHERE model_id = m.id)
        """, (model_id,)).fetchone()
        if record is None or record["pack_id"] is not None:
            raise ValueError("Select a local library model.")
        return record

    def update_purchase_model(self, model_id, purchase: PurchasePart):
        maker = required(purchase.maker, "brand")
        number = required(purchase.number, "part number")
        keys = self.model_keys(maker, number)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            before = self._editable_model(db, model_id)
            self._ensure_available_alias(db, keys, model_id)
            previous_keys = before["maker_key"], before["number_key"]
            try:
                db.execute("UPDATE model SET maker = ?, number = ?, maker_key = ?, number_key = ? WHERE id = ?",
                           (maker, number, *keys, model_id))
            except sqlite3.IntegrityError as error:
                raise ValueError("This brand and part number already exist.") from error
            if keys != previous_keys and before["has_cad"] is not None:
                db.execute("INSERT INTO library_model_alias VALUES (?, ?, ?)", (*previous_keys, model_id))
                db.execute("DELETE FROM library_model_alias WHERE maker_key = ? AND number_key = ? AND model_id = ?",
                           (*keys, model_id))
            self._save_purchase(db, model_id, purchase)

    def remove_local_model(self, model_id):
        """Remove an entry from the library pickers while keeping saved CAD assignments resolvable."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._editable_model(db, model_id)
            db.execute("INSERT INTO library_removed_model VALUES (?)", (model_id,))
            db.execute("DELETE FROM default_model WHERE model_id = ?", (model_id,))

    def register_component_model(self, category, name, maker, number):
        """Find an exact model or register it and its specification in one transaction."""
        category = required(category, "category")
        name = required(name, "specification name")
        maker = required(maker, "brand")
        number = required(number, "part number")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._register_model(db, category, name, maker, number)
        return {key: row[key] for key in ("category", "spec_label", "maker", "number")}

    def _register_model(self, db, category, name, maker, number, *, pack_id=""):
        keys = self.model_keys(maker, number)
        lookup = """
            SELECT m.id AS model_id, c.name AS category, s.name AS spec_label, m.maker, m.number
            FROM model m JOIN spec s ON s.id = m.spec_id JOIN category c ON c.id = s.category_id
            WHERE m.maker_key = ? AND m.number_key = ? AND m.pack_id = ?
        """
        existing = db.execute(lookup, (*keys, pack_id)).fetchone()
        if existing is not None:
            return existing
        if not pack_id:
            self._ensure_available_alias(db, keys)
        spec_id = self._ensure_spec(db, category, name)
        db.execute("INSERT INTO model(spec_id, maker, number, maker_key, number_key, pack_id) VALUES (?, ?, ?, ?, ?, ?)",
                   (spec_id, maker, number, *keys, pack_id))
        return db.execute(lookup, (*keys, pack_id)).fetchone()

    @staticmethod
    def _ensure_spec(db, category, name):
        db.execute("INSERT OR IGNORE INTO category(name) VALUES (?)", (category,))
        category_id = db.execute("SELECT id FROM category WHERE name = ?", (category,)).fetchone()[0]
        db.execute("INSERT OR IGNORE INTO spec(category_id, name) VALUES (?, ?)", (category_id, name))
        return db.execute("SELECT id FROM spec WHERE category_id = ? AND name = ?", (category_id, name)).fetchone()[0]

    @staticmethod
    def model_keys(maker, number):
        return tuple(unicodedata.normalize("NFKC", value).casefold() for value in (maker, number))

    def set_default(self, spec_id, model_id, *, only_if_single_model=False):
        with self.connect() as db:
            if model_id is None:
                db.execute("DELETE FROM default_model WHERE spec_id = ?", (spec_id,))
                return
            if not db.execute(
                "SELECT 1 FROM model WHERE spec_id = ? AND id = ?", (spec_id, model_id)
            ).fetchone():
                raise ValueError("Choose a model that belongs to this specification.")
            if only_if_single_model:
                db.execute("""
                    INSERT OR IGNORE INTO default_model(spec_id, model_id)
                    SELECT ?, ? WHERE NOT EXISTS (SELECT 1 FROM model WHERE spec_id = ? AND id <> ?)
                """, (spec_id, model_id, spec_id, model_id))
                return
            db.execute(
                """INSERT INTO default_model VALUES (?, ?)
                   ON CONFLICT(spec_id) DO UPDATE SET model_id = excluded.model_id""",
                (spec_id, model_id),
            )

    def cad_asset(self, model_id, revision=None):
        with self.connect() as db:
            return db.execute("""
                SELECT r.source_name, r.digest, r.alignment, COALESCE(r.mesh_override, s.mesh) AS mesh
                FROM available_catalog_revision r JOIN cad_source s ON s.digest = r.digest
                WHERE r.model_id = :model_id AND (r.revision = :revision OR (:revision IS NULL AND r.is_baseline))
            """, {"model_id": model_id, "revision": revision}).fetchone()

    def cad_assets_for_parts(self, parts, *, include_mesh=True, include_top_view=False):
        geometry = ", COALESCE(r.mesh_override, s.mesh) AS mesh" if include_mesh else ""
        source_join = "JOIN cad_source s ON s.digest = r.digest" if include_mesh else ""
        columns = (f"r.source_name, r.digest, r.alignment, {EFFECTIVE_TYPE} AS type_id, "
                   "r.metadata, r.mesh_digest" + geometry)
        if include_top_view:
            columns += ", r.top_view"
        return self._matching_models(parts, f"""
            SELECT {columns}
            FROM model m JOIN available_catalog_revision r ON r.model_id = m.id
            LEFT JOIN model_category_override o ON o.model_id = m.id
            {source_join}
            WHERE r.digest IS NOT NULL
        """)

    def model_records_for_parts(self, parts, *, include_top_view=False):
        """Resolve model identity, role and CAD availability without reading mesh data."""
        drawing = "r.top_view" if include_top_view else "NULL"
        return self._matching_models(parts, f"""
            SELECT m.id AS model_id, m.spec_id, r.source_name, r.digest, r.alignment,
                   {EFFECTIVE_TYPE} AS type_id, r.part_id, r.revision, r.pack_id, r.metadata, {drawing} AS top_view
            FROM model m JOIN available_catalog_revision r ON r.model_id = m.id
            LEFT JOIN model_category_override o ON o.model_id = m.id
            WHERE 1
        """)

    def model_record(self, part, *, include_top_view=False):
        return self.model_records_for_parts((part,), include_top_view=include_top_view).get(model_key(part))

    def model_id(self, maker, number):
        with self.connect() as db:
            return self._lookup_model_id(db, self.model_keys(maker, number))

    @staticmethod
    def _lookup_model_id(db, keys):
        model = db.execute("SELECT id FROM model WHERE maker_key = ? AND number_key = ? AND pack_id = ''",
                           keys).fetchone()
        if model is None:
            model = db.execute(
                "SELECT model_id FROM library_model_alias WHERE maker_key = ? AND number_key = ?", keys,
            ).fetchone()
        if model is None:
            model = db.execute("SELECT id FROM model WHERE maker_key = ? AND number_key = ? ORDER BY id LIMIT 1",
                               keys).fetchone()
        return model[0] if model is not None else None

    def dlc_requirements(self, parts, saved=None):
        parts = tuple(parts)
        rows = self._matching_models(parts, """
            SELECT p.pack_id, p.version, p.publisher, p.name
            FROM model m JOIN catalog_revision r ON r.model_id = m.id
            JOIN library_pack p ON p.pack_id = r.pack_id AND p.version = r.pack_version
            WHERE 1
        """)
        saved = saved or {}
        requirements = {}
        with self.connect() as db:
            for key in {model_key(part) for part in parts if has_model(part)}:
                if key in saved:
                    requirements[key] = saved[key]
                    continue
                maker, number, *refs = key
                ref = refs[0] if refs else None
                row = rows.get(key)
                if row is None and ref is not None:
                    row = db.execute("""
                        SELECT p.pack_id, p.version, p.publisher, p.name FROM model m
                        JOIN library_model lm ON lm.model_id = m.id
                        JOIN library_pack_part x ON x.model_id = m.id AND (? IS NULL OR x.revision = ?)
                        JOIN library_pack p ON p.pack_id = x.pack_id AND p.version = x.version
                        WHERE (? OR (m.maker_key = ? AND m.number_key = ?))
                            AND (? IS NULL OR lm.part_id = ?)
                            AND (? IS NULL OR lm.pack_id = ?)
                        ORDER BY p.rowid DESC LIMIT 1
                    """, (ref.revision, ref.revision, ref.scoped, *self.model_keys(maker, number), ref.part_id, ref.part_id,
                          ref.pack_id, ref.pack_id)).fetchone()
                if row is not None:
                    requirements[key] = DlcRequirement(
                        maker, number, row["pack_id"], row["version"],
                        dlc_name(row["pack_id"], row["name"], row["publisher"]),
                        ref.part_id if ref is not None else None, ref.revision if ref is not None else None,
                    )
        return requirements

    def _matching_models(self, parts, query):
        keys = {model_key(part) for part in parts if has_model(part)}
        if not keys:
            return {}
        query += " AND m.id = ?"
        with self.connect() as db:
            rows = {}
            for key in keys:
                maker, number, *references = key
                sku = self.model_keys(maker, number)
                row = None
                if references:
                    ref = references[0]
                    if ref.pack_id is not None and ref.part_id is None:
                        registered = db.execute("SELECT id FROM model WHERE pack_id = ? AND maker_key = ? AND number_key = ?",
                                                (ref.pack_id, *sku)).fetchone()
                    elif ref.pack_id is not None:
                        registered = db.execute("SELECT model_id FROM library_model WHERE pack_id = ? AND part_id = ?",
                                                (ref.pack_id, ref.part_id)).fetchone()
                    else:
                        registered = db.execute("""
                            SELECT l.model_id FROM library_model l JOIN model m ON m.id = l.model_id
                            LEFT JOIN library_model_alias a ON a.model_id = m.id
                            WHERE l.part_id = ? AND ((m.maker_key = ? AND m.number_key = ?)
                                OR (a.maker_key = ? AND a.number_key = ?))
                            ORDER BY l.model_id LIMIT 1
                        """, (ref.part_id, *sku, *sku)).fetchone()
                    if registered is None:
                        continue
                    model_id = registered[0]
                    if ref.revision is not None:
                        row = db.execute(query + " AND r.revision = ?", (model_id, ref.revision)).fetchone()
                    if row is None:
                        row = db.execute(query + " AND " + CURRENT_MODEL, (model_id,)).fetchone()
                else:
                    model_id = self._lookup_model_id(db, sku)
                    if model_id is not None:
                        row = db.execute(query + " AND ((r.pack_id IS NULL AND r.is_baseline) OR " + CURRENT_MODEL +
                                         ")", (model_id,)).fetchone()
                if row is not None:
                    rows[key] = row
            return rows

    def save_cad(self, model_id, source_name, alignment, *, revision=None, original=None, mesh=None, digest=None,
                 only_if_missing=False):
        if original is not None:
            digest = hashlib.sha256(original).hexdigest()
        elif digest is None:
            raise ValueError("Choose a CAD file first.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            target = db.execute("""
                SELECT is_baseline, digest FROM available_catalog_revision
                WHERE model_id = :model_id AND (revision = :revision OR (:revision IS NULL AND is_baseline))
            """, {"model_id": model_id, "revision": revision}).fetchone()
            if target is None:
                raise ValueError("The chosen model revision is unavailable.")
            if only_if_missing and target["digest"] is not None:
                return False
            if target["is_baseline"]:
                self._store_cad(db, model_id, source_name, alignment, digest, original, mesh)
            elif original is not None:
                mesh_override, mesh_digest = self._store_revision_source(db, digest, original, mesh)
                db.execute("""
                    UPDATE library_revision SET source_name = ?, digest = ?, alignment = ?,
                        mesh_override = ?, mesh_digest = ?
                    WHERE model_id = ? AND revision = ?
                """, (source_name, digest, alignment, mesh_override, mesh_digest, model_id, revision))
            else:
                db.execute("""
                    UPDATE library_revision SET source_name = ?, alignment = ?,
                        mesh_override = CASE WHEN digest = ? THEN mesh_override END,
                        mesh_digest = CASE WHEN digest = ? THEN mesh_digest END, digest = ?
                    WHERE model_id = ? AND revision = ?
                """, (source_name, alignment, digest, digest, digest, model_id, revision))
            self._purge_unused_cad(db)
        return True

    @staticmethod
    def _purge_unused_cad(db):
        db.execute("""
            DELETE FROM cad_source WHERE NOT EXISTS (
                SELECT 1 FROM model_cad WHERE model_cad.digest = cad_source.digest
            ) AND NOT EXISTS (SELECT 1 FROM library_revision WHERE library_revision.digest = cad_source.digest)
        """)

    def _store_cad(self, db, model_id, source_name, alignment, digest, original, mesh):
        mesh_override, mesh_digest = None, None
        if original is not None:
            mesh_override, mesh_digest = self._store_revision_source(db, digest, original, mesh)
        retain_mesh = original is None
        db.execute("""
            INSERT INTO model_cad (model_id, digest, source_name, alignment, mesh_override, mesh_digest)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(model_id) DO UPDATE SET digest = excluded.digest,
                source_name = excluded.source_name, alignment = excluded.alignment,
                mesh_override = CASE WHEN ? AND model_cad.digest = excluded.digest
                    THEN model_cad.mesh_override ELSE excluded.mesh_override END,
                mesh_digest = CASE WHEN ? AND model_cad.digest = excluded.digest
                    THEN model_cad.mesh_digest ELSE excluded.mesh_digest END
        """, (model_id, digest, source_name, alignment, mesh_override, mesh_digest, retain_mesh, retain_mesh))

    @staticmethod
    def _store_revision_source(db, digest, original, mesh):
        inserted = db.execute("INSERT OR IGNORE INTO cad_source VALUES (?, ?, ?)", (digest, original, mesh))
        if not inserted.rowcount:
            stored = db.execute("SELECT mesh FROM cad_source WHERE digest = ?", (digest,)).fetchone()
            if stored["mesh"] != mesh:
                return mesh, hashlib.sha256(mesh).hexdigest()
        return None, None

    def install_pack(self, pack, *, bundled=False):
        info = pack.manifest
        pack_id = identity(info["pack_id"])
        if bundled and pack_id != BUILTIN_PACK_ID:
            raise ValueError(f"The built-in DLC must use {BUILTIN_PACK_ID}.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT version FROM library_pack WHERE pack_id = ? AND digest = ?",
                                  (pack_id, pack.digest)).fetchone()
            version = existing["version"] if existing else f"sha256:{pack.digest}"
            already_installed = existing is not None and db.execute(
                "SELECT 1 FROM installed_dlc_release WHERE pack_id = ? AND version = ?", (pack_id, version),
            ).fetchone() is not None
            had_release = db.execute("SELECT 1 FROM installed_dlc_release WHERE pack_id = ?", (pack_id,)).fetchone()
            db.execute("INSERT OR IGNORE INTO library_dlc_state(pack_id) VALUES (?)", (pack_id,))
            if had_release is None:
                db.execute("UPDATE library_dlc_state SET enabled = 1 WHERE pack_id = ?", (pack_id,))
            if existing is None:
                db.execute("INSERT INTO library_pack (pack_id, version, publisher, digest, name) VALUES (?, ?, ?, ?, ?)",
                           (pack_id, version, info["publisher"], pack.digest, info.get("name")))
            elif not already_installed:
                db.execute("DELETE FROM library_removed_release WHERE pack_id = ? AND version = ?", (pack_id, version))
            if info.get("name"):
                db.execute("UPDATE library_pack SET name = ? WHERE pack_id = ? AND version = ?",
                           (info["name"], pack_id, version))
            db.executemany("INSERT OR IGNORE INTO library_pack_category VALUES (?, ?, ?, ?, ?)",
                           ((pack_id, version, key, category["name"], category["group"])
                            for key, category in pack_categories(info).items()))

            if not already_installed:
                for part in pack.parts:
                    model_id, revision = self._install_part(db, pack_id, version, part)
                    db.execute("INSERT OR IGNORE INTO library_pack_part VALUES (?, ?, ?, ?)",
                               (pack_id, version, model_id, revision))
                    if part.thumbnail is not None:
                        db.execute("INSERT OR REPLACE INTO library_thumbnail VALUES (?, ?, ?)",
                                   (model_id, revision, part.thumbnail))
            if pack_id == BUILTIN_PACK_ID:
                self._activate_builtin(db, version, bundled)
            else:
                db.execute("UPDATE library_dlc_state SET current_version = ? WHERE pack_id = ?", (version, pack_id))
        return 0 if already_installed else len(pack.parts)

    @staticmethod
    def _activate_builtin(db, version, bundled):
        state = db.execute("SELECT current_version, bundled_version FROM library_dlc_state WHERE pack_id = ?",
                           (BUILTIN_PACK_ID,)).fetchone()
        current, shipped = state["current_version"], state["bundled_version"]
        if not bundled or current is None or current == shipped:
            current = version
        db.execute("UPDATE library_dlc_state SET current_version = ?, bundled_version = ? WHERE pack_id = ?",
                   (current, version if bundled else shipped, BUILTIN_PACK_ID))

    def _install_part(self, db, pack_id, version, package_part):
        part = package_part.metadata
        type_id = known_type(part.get("_base_type", part["type_id"]))
        part_id = identity(part["part_id"])
        existing = db.execute("SELECT * FROM library_model WHERE pack_id = ? AND part_id = ?",
                              (pack_id, part_id)).fetchone()
        if existing is not None:
            model_id = existing["model_id"]
            revision = self._revision_for_install(db, model_id, pack_id, version, part)
            part = dict(part, revision=revision)
            package_part = replace(package_part, metadata=part)
            metadata = json.dumps(part, ensure_ascii=False, sort_keys=True, allow_nan=False)
            self._install_revision(db, existing, version, package_part, metadata)
            return model_id, revision
        maker, number = part.get("brand", ""), part.get("number", "")
        category = PART_TYPES[type_id].category
        if maker and number:
            row = self._register_model(db, category, part["name"], maker, number, pack_id=pack_id)
            used = db.execute("SELECT 1 FROM library_model WHERE model_id = ?", (row["model_id"],)).fetchone()
            if used is not None:
                row = self._register_model(db, category, part["name"], "", part_id, pack_id=pack_id)
        else:
            row = self._register_model(db, category, part["name"], "", part_id, pack_id=pack_id)
        model_id = row["model_id"]
        metadata = json.dumps(part, ensure_ascii=False, sort_keys=True, allow_nan=False)
        db.execute("""
            INSERT INTO library_model VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(model_id) DO UPDATE SET type_id = excluded.type_id, part_id = excluded.part_id,
                pack_id = excluded.pack_id, pack_version = excluded.pack_version, metadata = excluded.metadata
        """, (model_id, type_id, part_id, pack_id, version, metadata))
        self._install_baseline_cad(db, model_id, package_part)
        db.execute("DELETE FROM library_removed_model WHERE model_id = ?", (model_id,))
        return model_id, part["revision"]

    @staticmethod
    def _revision_for_install(db, model_id, pack_id, version, part):
        saved = db.execute("""
            SELECT revision FROM library_pack_part WHERE pack_id = ? AND version = ? AND model_id = ?
        """, (pack_id, version, model_id)).fetchone()
        if saved is not None:
            return saved["revision"]
        revisions = db.execute("""
            SELECT revision, metadata FROM catalog_revision WHERE model_id = ?
            ORDER BY (revision = ?) DESC, revision DESC
        """, (model_id, part["revision"])).fetchall()
        used = {row["revision"] for row in revisions}
        if part["revision"] not in used:
            return part["revision"]
        for row in revisions:
            candidate = dict(part, revision=row["revision"])
            previous = json.loads(row["metadata"])
            if candidate == previous or adds_interfaces(previous, candidate) or adds_interfaces(candidate, previous):
                return row["revision"]
        last = max(used)
        if last >= MAX_REVISION:
            raise ValueError("This model has no available internal identifiers.")
        return last + 1

    def _install_baseline_cad(self, db, model_id, package_part):
        part = package_part.metadata
        source = part["assets"]["source"]
        digest, alignment = source["sha256"], package_part.alignment
        cad = db.execute("SELECT digest, alignment FROM model_cad WHERE model_id = ?", (model_id,)).fetchone()
        if cad is None:
            self._store_cad(db, model_id, Path(source["path"]).name, alignment, digest,
                            package_part.original, package_part.mesh)
        else:
            try:
                if cad["digest"] != digest or json.loads(cad["alignment"]) != json.loads(alignment):
                    return
            except ValueError:
                return
            alignment = cad["alignment"]
        db.execute("INSERT OR REPLACE INTO model_top_view VALUES (?, ?, ?, ?)",
                   (model_id, digest, alignment, package_part.top_view))

    def _install_revision(self, db, baseline, version, package_part, metadata):
        part = package_part.metadata
        model_id, revision = baseline["model_id"], part["revision"]
        is_baseline = revision == json.loads(baseline["metadata"])["revision"]
        installed = baseline if is_baseline else db.execute("""
            SELECT metadata, pack_version FROM library_revision WHERE model_id = ? AND revision = ?
        """, (model_id, revision)).fetchone()
        if installed is None:
            source = part["assets"]["source"]
            digest, alignment = source["sha256"], package_part.alignment
            mesh_override, mesh_digest = self._store_revision_source(
                db, digest, package_part.original, package_part.mesh,
            )
            db.execute("""
                INSERT INTO library_revision (model_id, revision, pack_version, metadata, source_name,
                    digest, alignment, svg, svg_alignment, mesh_override, mesh_digest)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (model_id, revision, version, metadata, Path(source["path"]).name, digest, alignment,
                  package_part.top_view, alignment, mesh_override, mesh_digest))
            return
        previous = json.loads(installed["metadata"])
        origin_removed = db.execute("SELECT 1 FROM library_removed_release WHERE pack_id = ? AND version = ?",
                                    (baseline["pack_id"], installed["pack_version"])).fetchone() is not None
        update = origin_removed
        if installed["metadata"] != metadata:
            if adds_interfaces(previous, part):
                update = True
            elif not adds_interfaces(part, previous):
                raise ValueError(f"{part['name']} conflicts with its saved geometry definition.")
        if update and is_baseline:
            db.execute("UPDATE library_model SET pack_version = ?, metadata = ? WHERE model_id = ?",
                       (version, metadata, model_id))
        elif update:
            db.execute("UPDATE library_revision SET pack_version = ?, metadata = ? WHERE model_id = ? AND revision = ?",
                       (version, metadata, model_id, revision))
        if is_baseline:
            self._install_baseline_cad(db, model_id, package_part)

    def installed_packs(self):
        with self.connect() as db:
            return db.execute("SELECT * FROM current_dlc ORDER BY COALESCE(name, publisher), pack_id").fetchall()

    def set_pack_enabled(self, pack_id, enabled):
        pack_id = identity(pack_id)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM installed_dlc_release WHERE pack_id = ?", (pack_id,)).fetchone():
                raise ValueError("Install this DLC before changing its status.")
            db.execute("""
                INSERT INTO library_dlc_state(pack_id, enabled) VALUES (?, ?)
                ON CONFLICT(pack_id) DO UPDATE SET enabled = excluded.enabled
            """, (pack_id, bool(enabled)))

    def remove_pack(self, pack_id):
        pack_id = identity(pack_id)
        if pack_id == BUILTIN_PACK_ID:
            raise ValueError("The built-in DLC is protected from removal.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                INSERT OR IGNORE INTO library_removed_release
                    SELECT pack_id, version FROM installed_dlc_release WHERE pack_id = ?
            """, (pack_id,))
            db.execute("DELETE FROM library_thumbnail WHERE model_id IN (SELECT model_id FROM library_model WHERE pack_id = ?)",
                       (pack_id,))
            rows = db.execute("""
                SELECT r.model_id, r.revision, r.is_baseline, r.metadata, r.source_name, r.digest, r.alignment,
                       COALESCE(r.mesh_override, c.mesh) AS mesh
                FROM catalog_revision r JOIN cad_source c ON c.digest = r.digest
                WHERE r.pack_id = ?
            """, (pack_id,))
            published = [(row["model_id"], row["revision"], row["is_baseline"])
                         for row in rows if self._published_cad(row)]
            for model_id, revision, baseline in published:
                if baseline:
                    db.execute("DELETE FROM model_top_view WHERE model_id = ?", (model_id,))
                    db.execute("DELETE FROM model_cad WHERE model_id = ?", (model_id,))
                else:
                    db.execute("DELETE FROM library_revision WHERE model_id = ? AND revision = ?",
                               (model_id, revision))
            self._purge_unused_cad(db)

    @staticmethod
    def _published_cad(row):
        metadata = json.loads(row["metadata"])
        assets = metadata["assets"]
        source = assets["source"]
        expected = {"forward": "+X", "up": "+Z", **metadata["alignment"]}
        return (row["digest"] == source["sha256"]
                and row["source_name"] == Path(source["path"]).name
                and json.loads(row["alignment"]) == expected
                and hashlib.sha256(row["mesh"]).hexdigest() == assets["mesh"]["sha256"])

    def model_details(self, model_id, revision=None):
        with self.connect() as db:
            row = db.execute(f"""
                SELECT m.id AS model_id, COALESCE(json_extract(r.metadata, '$.name'), s.name) AS spec_label,
                       c.name AS category, COALESCE(json_extract(r.metadata, '$.brand'), m.maker) AS maker,
                       COALESCE(json_extract(r.metadata, '$.number'), m.number) AS number,
                       {EFFECTIVE_TYPE} AS type_id, o.type_id AS type_override,
                       r.part_id, r.metadata, r.revision, p.publisher, p.version AS pack_version,
                       pc.name AS category_name, pc.group_name,
                       r.source_name, r.digest, r.alignment, r.top_view, r.mesh_digest, thumb.image AS thumbnail
                FROM model m JOIN spec s ON s.id = m.spec_id JOIN category c ON c.id = s.category_id
                JOIN available_catalog_revision r ON r.model_id = m.id
                LEFT JOIN model_category_override o ON o.model_id = m.id
                LEFT JOIN library_pack p ON p.pack_id = r.pack_id AND p.version = r.pack_version
                LEFT JOIN library_pack_category pc ON pc.pack_id = r.pack_id AND pc.version = r.pack_version
                    AND pc.category_id = json_extract(r.metadata, '$.category_id')
                LEFT JOIN library_thumbnail thumb ON thumb.model_id = m.id AND thumb.revision = r.revision
                WHERE m.id = :model_id AND (r.revision = :revision OR (:revision IS NULL AND r.is_baseline))
            """, {"model_id": model_id, "revision": revision}).fetchone()
        return dict(row, metadata=json.loads(row["metadata"] or "{}")) if row is not None else None

    def set_model_type(self, model_id, type_id):
        if type_id is not None and type_id not in PART_TYPES:
            raise ValueError("Choose a supported component type.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            model = db.execute("SELECT pack_id FROM library_model WHERE model_id = ?", (model_id,)).fetchone()
            if model is None or model["pack_id"] is None:
                db.execute("""
                    INSERT INTO library_model(model_id, type_id) VALUES (?, ?)
                    ON CONFLICT(model_id) DO UPDATE SET type_id = excluded.type_id
                """, (model_id, type_id))
            elif type_id is None:
                db.execute("DELETE FROM model_category_override WHERE model_id = ?", (model_id,))
            else:
                db.execute("""
                    INSERT INTO model_category_override VALUES (?, ?)
                    ON CONFLICT(model_id) DO UPDATE SET type_id = excluded.type_id
                """, (model_id, type_id))

    def search(self, query="", category_id=None, *, include_model_id=None):
        tokens = [token for word in query.split() if (token := normalize(word))]
        with self.connect() as db:
            rows = db.execute(f"""
                WITH visible AS (
                    SELECT r.model_id, MAX(COALESCE(r.revision, 0)) AS revision
                    FROM available_catalog_revision r
                    LEFT JOIN library_dlc_state s ON s.pack_id = r.pack_id
                    LEFT JOIN library_pack_part x ON x.pack_id = r.pack_id AND x.version = s.current_version
                        AND x.model_id = r.model_id AND x.revision = r.revision
                    WHERE s.current_version IS NULL OR x.model_id IS NOT NULL
                    GROUP BY r.model_id
                )
                SELECT s.id, s.name, s.keywords, c.name AS category,
                       d.model_id AS default_id, m.id AS model_id, m.maker, m.number,
                       r.source_name, r.digest, r.alignment, {EFFECTIVE_TYPE} AS type_id,
                       r.pack_id, p.publisher,
                       json_extract(r.metadata, '$.category_hint') AS category_hint,
                       json_extract(r.metadata, '$.name') AS model_name
                FROM spec s JOIN category c ON s.category_id = c.id
                LEFT JOIN default_model d ON d.spec_id = s.id
                LEFT JOIN model m ON m.spec_id = s.id
                    AND NOT EXISTS (SELECT 1 FROM library_removed_model x WHERE x.model_id = m.id)
                LEFT JOIN visible v ON v.model_id = m.id
                LEFT JOIN available_catalog_revision r ON r.model_id = v.model_id
                    AND COALESCE(r.revision, 0) = v.revision
                LEFT JOIN model_category_override o ON o.model_id = m.id
                LEFT JOIN library_pack p ON p.pack_id = r.pack_id AND p.version = r.pack_version
                WHERE (? IS NULL OR c.id = ?) AND (m.id IS NULL OR v.model_id IS NOT NULL)
                ORDER BY c.name, s.name, m.maker, m.number
            """, (category_id, category_id))
            results = {}
            for row in rows:
                if (row["model_id"] is not None and row["model_id"] != include_model_id
                        and row["pack_id"] is None and row["digest"] is not None and is_archived_model(row)):
                    continue
                spec_text = normalize(" ".join((row["category"], row["name"], row["keywords"])))
                type_name = PART_TYPES[row["type_id"]].name if row["type_id"] in PART_TYPES else ""
                model_text = normalize(" ".join((row["maker"] or "", row["number"] or "", row["publisher"] or "",
                                                 type_name, row["category_hint"] or "", row["model_name"] or "")))
                if not all(token in spec_text or token in model_text for token in tokens):
                    continue
                spec = results.setdefault(row["id"], {
                    "id": row["id"], "name": row["name"], "category": row["category"],
                    "default_id": row["default_id"], "models": [], "cad_files": {}, "types": {},
                })
                if row["model_id"] is not None:
                    spec["models"].append((row["model_id"], row["maker"], row["number"]))
                    if row["type_id"]:
                        spec["types"][row["model_id"]] = row["type_id"]
                    if row["source_name"]:
                        spec["cad_files"][row["model_id"]] = row["source_name"]
            return list(results.values())

    def library_models(self, *, require_cad=False):
        """List the active release of each enabled DLC using its published definitions."""
        with self.connect() as db:
            rows = db.execute("""
                SELECT r.model_id, r.part_id, r.revision, r.pack_id, p.name, p.publisher, r.metadata,
                       pc.name AS category_name, pc.group_name, d.model_id AS default_id
                FROM current_dlc p JOIN library_pack_part x ON x.pack_id = p.pack_id AND x.version = p.version
                JOIN available_catalog_revision r ON r.model_id = x.model_id AND r.revision = x.revision
                JOIN model m ON m.id = r.model_id
                LEFT JOIN default_model d ON d.spec_id = m.spec_id
                LEFT JOIN library_pack_category pc ON pc.pack_id = p.pack_id AND pc.version = p.version
                    AND pc.category_id = json_extract(r.metadata, '$.category_id')
                WHERE p.enabled = 1 AND (NOT ? OR EXISTS (SELECT 1 FROM cad_source WHERE digest = r.digest))
            """, (require_cad,)).fetchall()
        models = []
        for row in rows:
            part = json.loads(row["metadata"])
            type_id = known_type(part.get("_base_type", part["type_id"]))
            custom = ({"name": row["category_name"], "group": row["group_name"]}
                      if row["category_name"] is not None else None)
            kind = (DlcComponentType(row["pack_id"], part["type_id"], part["_type_name"], type_id)
                    if "_type_name" in part else None)
            models.append(DlcModel(
                row["model_id"], PART_TYPES[type_id].category, part["name"],
                row["part_id"], row["revision"], type_id, row["pack_id"],
                dlc_name(row["pack_id"], row["name"], row["publisher"]), part["type_id"],
                category_path(type_id, custom, part.get("category_hint"), type_name=kind.name if kind else None),
                row["model_id"] == row["default_id"], kind,
            ))
        if require_cad:
            builtin = {model.part_id for model in models if model.pack_id == BUILTIN_PACK_ID}
            models = [model for model in models
                      if not (model.pack_id in (BUILTIN_PACK_ID, "opticraftstudio.thorlabs-models")
                              and STAGE_SUCCESSORS.get(model.part_id) in builtin)
                      and not (model.part_id in builtin and model.geometry_revision == 1
                              and migrated_stage(model.model_revision))]
        return distinguish_dlc_models(models)

    def drawing_models(self):
        return self.library_models(require_cad=True)

    def component(self, spec_id, model_id):
        with self.connect() as db:
            spec = db.execute("""
                SELECT s.name AS spec_label, c.name AS category
                FROM spec s JOIN category c ON c.id = s.category_id WHERE s.id = ?
            """, (spec_id,)).fetchone()
            if spec is None:
                raise ValueError("The specification could not be found.")
            result = dict(spec, maker="", number="")
            if model_id is not None:
                model = db.execute("""
                    SELECT maker, number FROM model WHERE spec_id = ? AND id = ?
                """, (spec_id, model_id)).fetchone()
                if model is None:
                    raise ValueError("Choose a model that belongs to this specification.")
                result.update(dict(model))
            return result

    def legacy_parts(self):
        with self.connect() as db:
            if not db.execute("""
                SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'project_part'
            """).fetchone():
                return []
            return [dict(row) for row in db.execute("""
                SELECT p.id, p.spec_label, c.name AS category, p.maker, p.number
                FROM project_part p JOIN spec s ON s.id = p.spec_id
                JOIN category c ON c.id = s.category_id ORDER BY p.rowid
            """)]

    def seed_demo(self):
        with self.connect() as db:
            if db.execute("SELECT 1 FROM category LIMIT 1").fetchone():
                return
        for category, name, keywords, models in (
            ("Mirrors", "Ø12.7 mm Mirror", "mirror 0.5 inch 半英寸", ()),
            ("Mirrors", "Ø25.4 mm Mirror", "mirror 1 inch 一英寸",
             (("Demo Brand A", "DEMO-M25-A"), ("Demo Brand B", "DEMO-M25-B"))),
            ("Mirrors", "Ø50.8 mm Mirror", "mirror 2 inch 两英寸", ()),
            ("Lenses", "Ø25.4 mm Focusing Lens", "lens focusing", ()),
            ("Modules", "CVBG Module", "chirped volume bragg grating 晶体", ()),
        ):
            spec = self.add_spec(category, name, keywords)
            for index, (maker, number) in enumerate(models):
                model = self.add_model(spec, maker, number)
                if index == 0:
                    self.set_default(spec, model)

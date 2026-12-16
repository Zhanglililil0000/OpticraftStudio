"""Load only byte-identical, host-approved feature releases. Never unpack code to sys.path."""
from hashlib import sha256
from io import BytesIO
import json
from types import ModuleType
import sys
from zipfile import ZipFile
from PySide6.QtCore import QSaveFile, QIODevice
from trusted_features import TRUSTED


def verified(path, feature):
    with path.open("rb") as stream:
        data = stream.read(4 * 1024 * 1024 + 1)
    if sha256(data).hexdigest() != TRUSTED[feature]:
        raise ValueError("Unrecognized feature release. Use the matching OpticraftStudio build.")
    with ZipFile(BytesIO(data)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        if manifest["id"] != feature or manifest["api"] != 1:
            raise ValueError("Incompatible feature API.")
    return manifest, data


def install(source, destination, feature):
    manifest, data = verified(source, feature)
    destination.parent.mkdir(parents=True, exist_ok=True)
    file = QSaveFile(str(destination))
    if not file.open(QIODevice.OpenModeFlag.WriteOnly) or file.write(data) != len(data) or not file.commit():
        raise OSError(file.errorString())
    return manifest["version"]


def load(path, feature):
    _, data = verified(path, feature)
    prefix = "_opticraft_" + TRUSTED[feature]
    if prefix in sys.modules:
        return sys.modules[prefix]
    package = ModuleType(prefix)
    package.__path__ = []
    sys.modules[prefix] = package
    try:
        with ZipFile(BytesIO(data)) as archive:
            for name in archive.namelist():
                if not name.endswith(".py"):
                    continue
                stem = name[:-3]
                module = ModuleType(prefix + "." + stem)
                module.__package__ = prefix
                module.__file__ = str(path) + "/" + name
                sys.modules[module.__name__] = module
                setattr(package, stem, module)
                exec(compile(archive.read(name), module.__file__, "exec"), module.__dict__)
    except Exception:
        for key in tuple(sys.modules):
            if key == prefix or key.startswith(prefix + "."):
                del sys.modules[key]
        raise
    return package


class EmptyOverlay:
    config = None
    spans = items = ()
    factor = 1

    def __init__(self, view):
        pass

    def refresh(self, previews=None):
        pass

    def draw(self, zoom_only=False):
        pass

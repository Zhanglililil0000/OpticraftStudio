"""Both desktop launchers share one frozen runtime."""
from pathlib import Path
import multiprocessing
import sys


def check_bundle(editor):
    from tempfile import TemporaryDirectory
    from PySide6.QtWidgets import QApplication
    from OCP.STEPControl import STEPControl_Reader
    from cad_assets import decode_mesh
    from catalog import Catalog
    from dlc_support import install_builtin_file, BUILTIN_PACK_PATH
    from dlc_draft import PackDraft
    from project import Project
    from startup import StartupScreen
    from scene3d import TableScene

    app = QApplication([])
    splash = StartupScreen(editor=editor)
    splash.advance(1, "Ready")
    with TemporaryDirectory() as tmp:
        if editor:
            from dlc_editor import DlcEditor
            window = DlcEditor()
            PackDraft.open(BUILTIN_PACK_PATH).validate()
        else:
            from main import MainWindow
            cat = Catalog(Path(tmp) / "check.sqlite3")
            install_builtin_file(cat)
            window = MainWindow(cat)
            for path in (Path(sys._MEIPASS) / "Test").glob("*.opticraft"):
                window.set_project(Project.load(path))
                if window.dlc_issues:
                    raise RuntimeError(str(window.dlc_issues))
            # Validate the new read-only analysis in the frozen application without opening IPC.
            from optical_analysis import diagram
            from project_api import inspect_project
            inspect_project(window.project, cat, alignment=True)
            if window.mcp_bridge.server.isListening() or not diagram(window, "layout")["png"]:
                raise RuntimeError("MCP initialization or layout export failed")
            if not cat.drawing_models():
                raise RuntimeError("Missing models")
        window.show()
        app.processEvents()
        splash.finish(window)
        window.close()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    editor = Path(sys.executable).stem == "OpticraftDLCEditor"
    if sys.argv[1:] == ["--check-bundle"]:
        import traceback
        try:
            check_bundle(editor)
        except Exception:
            Path("bundle-check-error.txt").write_text(traceback.format_exc(), encoding="utf8")
            sys.exit(1)
    else:
        if editor:
            from dlc_editor import main
        else:
            from main import main
        main()

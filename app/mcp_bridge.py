"""Opt-in, same-user desktop endpoint. Only the local review dialog can apply edits."""
from collections import OrderedDict
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QObject, QLockFile, QStandardPaths, QTimer, Qt
from PySide6.QtGui import QUndoCommand
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel, QMessageBox,
                               QPlainTextEdit, QVBoxLayout)

from project import BEAM_EXIT_PORTS
from project_api import available_models, describe, differences, fields, inspect_project, prepare
from ui_language import ui_text

ENDPOINT = "OpticraftStudio-MCP-v1"
MAX_REQUEST = 65536


class BatchEdit(QUndoCommand):
    def __init__(self, window, draft):
        super().__init__(ui_text("Apply MCP changes"))
        self.window = window
        self.layout_only = draft.components == window.project.components and draft.beams == window.project.beams
        self.project = window.project
        self.selection = window.selected_ids()
        self.before = self.state(self.project)
        self.after = self.state(draft)

    @staticmethod
    def state(project):
        return project.components.copy(), project.beams.copy(), project.placements.copy()

    def restore(self, state):
        self.project.components, self.project.beams, self.project.placements = (d.copy() for d in state)
        self.window.refresh_schematic(self.selection)

    def undo(self):
        self.restore(self.before)

    def redo(self):
        self.restore(self.after)


def review_text(draft, delta, issues):
    def pose(item):
        p = item["placement"]
        s = f'{ui_text("Schematic")} ({item["x"]:g}, {item["y"]:g}) {item["angle_deg"]:g}°'
        if p:
            reference = ui_text("Optical" if p["reference"] == "optical" else "Mounting point")
            s += f'     {ui_text("Layout")} ({p["x_mm"]:g}, {p["y_mm"]:g}) mm {p["yaw_deg"]:g}° [{reference}]'
            if item["symbol"] == "translation_stage":
                s += f'   Δ {p["stage_position_mm"]} mm'
        return s

    def label(key):
        return draft.components[key].display_label

    lines = []
    for change in delta["components"]:
        before, after = change["before"], change["after"]
        lines.append(f'{"↻" if before else "+"} {after["label"]}   {draft.components[after["id"]].spec_label}')
        if before:
            lines.append(f"    {pose(before)}")
        lines.append(f"  → {pose(after)}")
    if delta["beams"]:
        lines.append("")
    for beam in delta["beams"]:
        wavelength = f'{beam["wavelength_nm"]:g} nm' if beam["wavelength_nm"] else ""
        lines.append(f'+ {label(beam["source"])} → {label(beam["target"])}   {ui_text(BEAM_EXIT_PORTS[beam["exit_port"]])}   {wavelength}  {beam["name"]}')
    if issues:
        lines.extend(["", ui_text("Project checks")])
        for issue in issues:
            extra = f'   {issue["error_deg"]:+.2f}°' if "error_deg" in issue else ""
            lines.append(f'• {ui_text(issue["kind"])}   {", ".join(map(label, issue["keys"]))}{extra}')
    return "\n".join(lines)


class DesktopBridge(QObject):
    def __init__(self, window, action, images):
        super().__init__(window)
        self.window = window
        self.action = action
        self.images = images
        images.setCheckable(True)
        images.setEnabled(False)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self.accept_connections)
        self.clients = set()
        self.results = OrderedDict()
        self.dialog = None
        self.lock = None
        self.endpoint = ENDPOINT
        action.setCheckable(True)
        action.triggered.connect(self.toggle)

    def toggle(self, enabled):
        if enabled:
            message = ui_text("Local applications running as you can read this project's diagram, layout and model list. AI clients may send these data to their provider. Every change requires your approval here. Enable until this project closes?")
            if QMessageBox.question(self.window, "MCP", message, QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No) == QMessageBox.Yes:
                if self.start():
                    return
                QMessageBox.warning(self.window, "MCP", ui_text("Cannot start MCP. Check other Opticraft windows."))
        self.stop()

    def start(self):
        directory = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            return False
        lock = QLockFile(str(directory / (self.endpoint + ".lock")))
        if not lock.tryLock(0):
            return False
        # The lock prevents taking the endpoint away from another live instance.
        QLocalServer.removeServer(self.endpoint)
        if not self.server.listen(self.endpoint):
            lock.unlock()
            return False
        self.lock = lock
        self.session = uuid4().hex
        self.images.setEnabled(True)
        self.action.setChecked(True)
        return True

    def stop(self):
        if self.dialog is not None:
            self.dialog.reject()
        self.images.setChecked(False)
        self.images.setEnabled(False)
        self.server.close()
        for socket in tuple(self.clients):
            socket.abort()
        if self.lock:
            self.lock.unlock()
            self.lock = None
        self.results.clear()
        self.action.setChecked(False)

    def accept_connections(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            if len(self.clients) >= 8:
                socket.abort()
                socket.deleteLater()
                continue
            self.clients.add(socket)
            socket.setReadBufferSize(MAX_REQUEST + 1)
            socket.disconnected.connect(lambda s=socket: self.clients.discard(s))
            socket.disconnected.connect(socket.deleteLater)
            socket.readyRead.connect(lambda s=socket: self.receive(s))
            timer = QTimer(socket)
            timer.setSingleShot(True)
            timer.timeout.connect(socket.abort)
            timer.start(15000)
            self.receive(socket)

    def receive(self, socket):
        if socket.property("answered") or not self.server.isListening():
            return
        if socket.bytesAvailable() > MAX_REQUEST:
            socket.abort()
            return
        if not socket.canReadLine():
            return
        socket.setProperty("answered", True)
        try:
            request = json.loads(bytes(socket.readLine()).decode("utf8"))
            result = self.dispatch(request)
            reply = json.dumps({"result": result}, ensure_ascii=False, allow_nan=False)
        except (ValueError, TypeError, RecursionError) as error:
            reply = json.dumps({"error": str(error)[:500]})
        except Exception:
            import traceback
            traceback.print_exc()
            reply = json.dumps({"error": "Desktop request failed."})
        socket.write((reply + "\n").encode())
        socket.disconnectFromServer()

    def revision(self):
        # Include the active model selection as well as the editable optical state.
        models = [(m.model_id, m.pack_id, m.part_id, m.geometry_revision) for m in self.window.catalog.drawing_models()]
        state = (self.session, describe(self.window.project), models, self.window.project_history.index())
        return sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()

    def dispatch(self, request):
        if not self.server.isListening():
            raise ValueError("MCP is disabled.")
        fields(request, "method", "params")
        method = request["method"]
        params = request.get("params", {})
        window = self.window
        if method == "proposal_status":
            fields(params, "proposal_id")
            return dict(status=self.results.get(params["proposal_id"], "unknown"))
        if QApplication.activeModalWidget() or self.dialog is not None or QApplication.mouseButtons() != Qt.NoButton:
            raise ValueError("Finish the current desktop interaction first.")
        from optical_analysis import compare, solve_travel, propagate, diagram
        if method == "compare_paths":
            fields(params, "visits", "reference")
            return dict(revision=self.revision(), **compare(window.project, window.catalog, **params))
        if method == "solve_stage":
            fields(params, "visits stage delta_mm")
            return dict(revision=self.revision(), **solve_travel(window.project, window.catalog,
                                                                 aim=window.layout_workspace.aim_project, **params))
        if method == "get_diagram":
            fields(params, "view")
            if not self.images.isChecked():
                raise ValueError("Enable Share diagrams and annotations via MCP in Settings.")
            return diagram(window, params["view"])
        fields(params, "revision changes" if method == "propose_changes" else "")
        if method == "simulate_beam":
            return dict(revision=self.revision(), **propagate(window))
        if method == "check_alignment":
            return dict(revision=self.revision(), optics=inspect_project(window.project, window.catalog, alignment=True))
        if method == "get_project":
            return dict(revision=self.revision(), **describe(window.project))
        if method == "list_models":
            return dict(models=[dict(model_id=m.model_id, name=m.display_name, symbol=m.symbol,
                                     part_id=m.part_id, pack_id=m.pack_id)
                                for m in available_models(window.catalog).values()])
        if method == "check_project":
            return dict(revision=self.revision(), issues=inspect_project(window.project, window.catalog))
        if method != "propose_changes":
            raise ValueError("Unknown operation.")
        if params["revision"] != self.revision():
            raise ValueError("Project changed. Call get_project again.")
        draft, aliases = prepare(window.project, window.catalog, params["changes"], window.layout_workspace.aim_project)
        delta = differences(window.project, draft)
        issues = inspect_project(draft, window.catalog)
        token = uuid4().hex
        self.results[token] = "pending"
        if len(self.results) > 32:
            self.results.popitem(last=False)
        self.review(token, params["revision"], draft, review_text(draft, delta, issues))
        return dict(status="pending", proposal_id=token, new_ids=aliases, changes=delta, issues=issues)

    def review(self, token, revision, draft, summary):
        dialog = self.dialog = QDialog(self.window)
        dialog.setWindowTitle(ui_text("Review MCP changes"))
        dialog.resize(660, 450)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(ui_text("Review the proposed edits. Applying creates one undo step and does not save the file.")))
        preview = QPlainTextEdit(dialog)
        preview.setReadOnly(True)
        preview.setPlainText(summary)
        layout.addWidget(preview)
        buttons = QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Apply).setText(ui_text("Apply"))
        buttons.button(QDialogButtonBox.Cancel).setText(ui_text("Cancel"))
        buttons.button(QDialogButtonBox.Apply).clicked.connect(dialog.accept)
        buttons.button(QDialogButtonBox.Cancel).setDefault(True)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        def finish(result):
            self.dialog = None
            dialog.deleteLater()
            if result != QDialog.Accepted:
                self.results[token] = "rejected"
            elif not self.server.isListening() or revision != self.revision():
                self.results[token] = "stale"
                self.window.statusBar().showMessage(ui_text("Project changed. Request a new preview."), 6000)
            else:
                self.window.cancel_drawing()
                self.window.project_history.push(BatchEdit(self.window, draft))
                self.results[token] = "applied"

        dialog.finished.connect(finish)
        dialog.open()

"""Undo a committed tabletop edit, including a group move or a table change."""

from PySide6.QtGui import QUndoCommand


class LayoutEdit(QUndoCommand):
    def __init__(self, project, description, placements, selection, changed, *, table=None,
                 dimensions=None, guides=None, auto_aim=None, stage_payloads=None, locks=None):
        super().__init__(description)
        self.project = project
        self.before = {key: project.placements.get(key) for key in placements}
        self.after = placements.copy()
        self.before_table = ((project.board_width_mm, project.board_height_mm, project.beam_height_mm,
                              project.hole_grid) if table is not None else None)
        self.after_table = table
        self.before_guides = project.guides.copy() if guides is not None else None
        self.after_guides = guides.copy() if guides is not None else None
        self.before_dimensions = project.dimensions.copy() if dimensions is not None else None
        self.after_dimensions = dimensions.copy() if dimensions is not None else None
        self.before_auto_aim = project.auto_aim_components.copy() if auto_aim is not None else None
        self.after_auto_aim = auto_aim.copy() if auto_aim is not None else None
        self.before_stage_payloads = project.stage_payloads.copy() if stage_payloads is not None else None
        self.after_stage_payloads = stage_payloads.copy() if stage_payloads is not None else None
        self.before_locks = project.position_locks.copy() if locks is not None else None
        self.after_locks = locks.copy() if locks is not None else None
        self.selection = selection
        self.changed = changed

    def undo(self):
        self.apply(self.before, self.before_table, self.before_dimensions, self.before_auto_aim,
                   self.before_stage_payloads, self.before_locks, self.before_guides)

    def redo(self):
        self.apply(self.after, self.after_table, self.after_dimensions, self.after_auto_aim,
                   self.after_stage_payloads, self.after_locks, self.after_guides)

    def apply(self, poses, table, dimensions, auto_aim, stage_payloads, locks, guides):
        project = self.project
        if locks is not None:
            project.position_locks = locks.copy()
        placements = project.placements
        rebuild = (table is not None or stage_payloads is not None
                   or any((key in placements) != (pose is not None) for key, pose in poses.items()))
        fit = table is not None and table[:2] != (project.board_width_mm, project.board_height_mm)
        if table is not None:
            project.board_width_mm, project.board_height_mm, project.beam_height_mm, project.hole_grid = table
        if guides is not None:
            project.guides = guides.copy()
        if dimensions is not None:
            project.dimensions = dimensions.copy()
        if auto_aim is not None:
            project.auto_aim_components = auto_aim.copy()
        if stage_payloads is not None:
            project.stage_payloads = stage_payloads.copy()
        for key, pose in poses.items():
            if pose is None:
                placements.pop(key, None)
            else:
                placements[key] = pose
        self.changed(poses, self.selection, rebuild=rebuild, fit=fit)

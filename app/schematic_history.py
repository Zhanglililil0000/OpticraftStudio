"""Undo schematic edits and restore the placements of any removed components."""

from dataclasses import replace

from PySide6.QtGui import QUndoCommand

from library_types import model_key
from placement_geometry import carried_placement
from project import LAYOUT_AIM_SYMBOLS, can_mount_on_stage, placed_stage_payloads
from schematic_symbols import component_symbol


class SchematicEdit(QUndoCommand):
    def __init__(self, project, description, components, beams, selections, changed, *, aim=None, marks=None):
        super().__init__(description)
        self.project = project
        self.before_guides = project.guides.copy()
        self.after_guides = {k: g for k, g in project.guides.items() if all(a in components for a in g.anchors)}
        self.before_marks = project.marks.copy()
        self.after_marks = self.before_marks if marks is None else marks.copy()
        self.before = (project.components.copy(), project.beams.copy(), selections[0])
        self.after = (components.copy(), beams.copy(), selections[1])
        self.before_locks = project.position_locks.copy()
        self.before_auto_aim = project.auto_aim_components.copy()
        self.after_auto_aim = {key for key in self.before_auto_aim if key in components
                               and component_symbol(components[key]) in LAYOUT_AIM_SYMBOLS}
        self.before_stage_payloads = project.stage_payloads.copy()
        self.after_stage_payloads = {
            stage: valid for stage, payloads in self.before_stage_payloads.items()
            if stage in components and component_symbol(components[stage]) == "translation_stage"
            and (valid := tuple(key for key in payloads if key in components and can_mount_on_stage(components[key])))
        }
        self.aim = aim
        self.before_edited_poses = {}
        self.after_edited_poses = None
        self.changed_callback = changed
        self.removed_placements = {}

    def undo(self):
        self.apply(*self.before, redo=False)

    def redo(self):
        self.apply(*self.after, redo=True)

    def apply(self, components, beams, selection, *, redo):
        project = self.project
        restored = components.keys() - project.components.keys()
        for key in project.components.keys() - components.keys():
            self.removed_placements[key] = project.placements.pop(key, None)
        project.guides = (self.after_guides if redo else self.before_guides).copy()
        project.marks = (self.after_marks if redo else self.before_marks).copy()
        project.components = components.copy()
        project.beams = beams.copy()
        project.auto_aim_components = (self.after_auto_aim if redo else self.before_auto_aim).copy()
        skipped = []
        for key in restored:
            placement = self.removed_placements.get(key)
            if placement is not None:
                try:
                    project.place(key, placement)
                except ValueError:
                    skipped.append(key)
        project.position_locks = self.before_locks.intersection(project.placements)
        links = self.after_stage_payloads if redo else self.before_stage_payloads
        project.stage_payloads = placed_stage_payloads(links, project.placements)
        if redo and self.after_edited_poses is None:
            before_components = self.before[0]
            self.after_edited_poses = {
                key: replace(pose, stage_position_mm=0.0)
                for key, pose in project.placements.items()
                if pose.stage_position_mm and key in before_components and not project.movement_lock(key)
                and (component_symbol(components[key]) != "translation_stage"
                     or model_key(before_components[key]) != model_key(components[key]))
            }
            for stage, pose in tuple(self.after_edited_poses.items()):
                carried = {key: carried_placement(project.placements[stage], pose, project.placements[key])
                           for key in project.stage_payloads.get(stage, ())}
                try:
                    for key, placement in carried.items():
                        project.validate_placement(key, placement)
                except ValueError:
                    # Keep the saved table positions if recalibrating would move a mounted group off the board.
                    continue
                self.after_edited_poses.update(carried)
            self.before_edited_poses = {key: project.placements[key] for key in self.after_edited_poses}
            project.placements.update(self.after_edited_poses)
            if self.aim is not None:
                aimed = self.aim(project)
                self.before_edited_poses.update({key: project.placements[key] for key in aimed
                                                  if key not in self.before_edited_poses})
                self.after_edited_poses.update(aimed)
        project.placements.update(self.after_edited_poses if redo else self.before_edited_poses)
        self.changed_callback(selection, skipped)

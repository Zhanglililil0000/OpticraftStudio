"""Editable project purchase details shared by the optic and mount panels."""

from ui_language import ui_text
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFormLayout, QLineEdit, QPlainTextEdit, QWidget

from purchase_part import PurchasePart


class PropertyText(QPlainTextEdit):
    editingFinished = Signal()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if event.reason() != Qt.FocusReason.PopupFocusReason:
            self.editingFinished.emit()


class PurchaseFields(QWidget):
    def __init__(self, *, schematic=False):
        super().__init__()
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(5)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.brand = QLineEdit()
        self.number = QLineEdit()
        self.parameters = PropertyText()
        self.parameters.setTabChangesFocus(True)
        self.parameters.setFixedHeight(62)
        self.parameters.setPlaceholderText(ui_text("Optional details"))
        if schematic:
            self.number.setToolTip(ui_text("View > Schematic Labels > Part Number"))
            self.parameters.setToolTip(ui_text("View > Schematic Labels > Parameters"))
        form.addRow(ui_text("Brand"), self.brand)
        form.addRow(ui_text("Part Number"), self.number)
        form.addRow(ui_text("Parameters"), self.parameters)
        self.editors = self.brand, self.number, self.parameters

    def set_part(self, part):
        part = part or PurchasePart()
        if self.brand.text() != part.maker:
            self.brand.setText(part.maker)
        if self.number.text() != part.number:
            self.number.setText(part.number)
        if self.parameters.toPlainText() != part.parameters:
            self.parameters.setPlainText(part.parameters)

    def value(self):
        return PurchasePart(self.brand.text().strip(), self.number.text().strip(),
                            specifications=self.parameters.toPlainText().strip())

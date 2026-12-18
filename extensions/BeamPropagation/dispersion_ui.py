"""Component-local wavelength data editor."""
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QLabel, QLineEdit, QPlainTextEdit, QTabWidget, QVBoxLayout, QWidget)
from .dispersion import CONDITIONS, SILICA, SOURCE, validate


class ModelPage(QWidget):
    def __init__(self,key,spec):
        super().__init__()
        self.key = key
        form = self.form = QFormLayout(self)
        self.mode = QComboBox()
        self.mode.addItem("Fixed · use Properties","fixed")
        self.mode.addItem("Measured f(λ) · mm" if key=="f" else "Measured n(λ)","table")
        if key=="f":
            self.mode.addItem("Material n(λ) table · thin lens in air","index_table")
        self.mode.addItem("Fused silica · Malitson 1965",SILICA)
        form.addRow("Model",self.mode)
        self.ref = QLineEdit(str(spec.get("ref","")))
        self.ref.setPlaceholderText("Wavelength of the focal length in Properties")
        form.addRow("Reference (nm)",self.ref)
        self.info = QLabel(CONDITIONS+"\n"+SOURCE)
        self.info.setWordWrap(True)
        form.addRow(self.info)
        self.data = QPlainTextEdit()
        self.data.setPlainText("\n".join(f"{x}    {y}" for x,y in spec.get("rows",[])))
        self.data.setPlaceholderText("Paste two columns. One pair per line, increasing wavelength.\nSpaces, tabs and commas accepted.")
        form.addRow("λ (nm)   value",self.data)
        self.fields = {}
        for name,title in (("source","Source / version"),("temperature","Temperature (°C)"),("polarization","Polarization")):
            field = QLineEdit(spec.get(name,""))
            field.setPlaceholderText("Enter unknown if unavailable")
            form.addRow(title,field)
            self.fields[name] = field
        self.help = QLabel()
        self.help.setWordWrap(True)
        form.addRow(self.help)
        self.mode.setCurrentIndex(max(0,self.mode.findData(spec.get("mode"))))
        self.mode.currentIndexChanged.connect(self.update_form)
        self.update_form()

    def update_form(self):
        mode = self.mode.currentData()
        material = self.key=="f" and mode in (SILICA,"index_table")
        self.form.labelForField(self.data).setText("λ (nm)   f (mm)" if self.key=="f" and mode=="table" else "λ (nm)   n")
        self.form.setRowVisible(self.info,mode==SILICA)
        self.form.setRowVisible(self.ref,material)
        for field in (self.data,*self.fields.values()):
            self.form.setRowVisible(field,mode in ("table","index_table"))
        text = "Fixed value at all wavelengths." if mode=="fixed" else (
            "Linear interpolation between endpoints only." if mode!=SILICA else "Valid only within the stated wavelength range.")
        if material:
            text += " The reference focal length is required. Uses f ∝ 1/(n − 1)."
        self.help.setText(text)

    def spec(self):
        mode = self.mode.currentData()
        if mode=="fixed":
            return None
        result = dict(mode=mode)
        try:
            if self.key=="f" and mode!="table":
                result["ref"] = float(self.ref.text())
            if mode!=SILICA:
                result.update({k:v.text().strip() for k,v in self.fields.items()})
                result["rows"] = [[float(s) for s in line.replace(","," ").split()]
                                  for line in self.data.toPlainText().splitlines() if line.strip()]
        except ValueError:
            raise ValueError("Check the numeric table and reference wavelength.") from None
        validate({self.key:result})
        return result


class DispersionDialog(QDialog):
    def __init__(self,part,labels,parent=None):
        super().__init__(parent)
        self.part = part
        self.setWindowTitle("Dispersion · "+part.display_label)
        self.resize(540,430)
        box = QVBoxLayout(self)
        self.tabs = QTabWidget()
        box.addWidget(self.tabs)
        for key,title in labels.items():
            self.tabs.addTab(ModelPage(key,(part.dispersion or {}).get(key,{})),title)
        self.message = QLabel()
        self.message.setStyleSheet("color:#aa391c")
        box.addWidget(self.message)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def save(self):
        models = dict(self.part.dispersion or {})
        for i in range(self.tabs.count()):
            page = self.tabs.widget(i)
            try:
                spec = page.spec()
                if spec and page.key=="f" and spec["mode"]!="table" and not (self.part.beam_parameters or {}).get("f"):
                    raise ValueError("Set the focal length in Properties first.")
            except ValueError as exc:
                self.tabs.setCurrentIndex(i)
                self.message.setText(str(exc))
                return
            if spec:
                models[page.key] = spec
            else:
                models.pop(page.key,None)
        self.models = models or None
        self.accept()

"""Application palette and widget styling for the light workspace."""

from PySide6.QtGui import QColor, QPalette


def apply_appearance(app):
    app.setStyle("Fusion")
    palette = QPalette()
    colors = {
        "Window": "#f4f6f9",
        "WindowText": "#172942",
        "Base": "#ffffff",
        "AlternateBase": "#f8fafd",
        "Text": "#172942",
        "Button": "#ffffff",
        "ButtonText": "#172942",
        "Highlight": "#dcecff",
        "HighlightedText": "#12355e",
        "ToolTipBase": "#ffffff",
        "ToolTipText": "#172942",
        "PlaceholderText": "#5c6f86",
    }
    for role, color in colors.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)


STYLE = """
QWidget { font-family: 'Segoe UI'; font-size: 13px; }
QMenuBar { background: #ffffff; border-bottom: 1px solid #dbe2eb; padding: 3px 10px; }
QMenuBar::item { padding: 6px 9px; border-radius: 4px; }
QMenuBar::item:selected, QMenu::item:selected { background: #e7f0fd; color: #12355e; }
QMenu { background: #ffffff; padding: 5px; border: 1px solid #d0d9e5; }
QMenu::item { padding: 6px 26px 6px 12px; }
QToolBar#workspaceToolbar { background: #ffffff; border-bottom: 1px solid #dbe2eb;
    spacing: 5px; padding: 6px 12px; }
QToolBar#workspaceToolbar::separator { background: #dbe2eb; width: 1px; margin: 1px 3px; }
QToolBar#workspaceToolbar QToolButton { padding: 4px 7px; }
QTabWidget::pane { border: 0; border-top: 1px solid #dbe2eb; }
QTabBar::tab { padding: 8px 16px; color: #4b607a; }
QTabBar::tab:selected { background: #ffffff; color: #174f9e; border-bottom: 2px solid #174f9e; }
QLabel[role="heading"] { font-size: 17px; font-weight: 600; padding: 1px 0; }
QLabel[role="secondary"] { color: #4b607a; }
QFrame[role="propertyGroup"] { background: #ffffff; border: 1px solid #dbe2eb; border-radius: 7px; }
QLabel[role="propertyTitle"] { font-weight: 600; }
QTableWidget { background: #ffffff; alternate-background-color: #f7f9fc;
    border: 1px solid #dbe2eb; gridline-color: #e8edf4;
    selection-background-color: #e7f0fd; selection-color: #12355e; }
QTableWidget::item { padding: 2px 6px; }
QTreeWidget { background: #ffffff; border: 1px solid #dbe2eb; border-radius: 4px; }
QHeaderView::section { background: #eef2f7; color: #364c66; padding: 7px;
    border: none; border-bottom: 1px solid #dbe2eb; }
QGraphicsView { background: #ffffff; border: 1px solid #dbe2eb; }
QLineEdit, QComboBox, QDoubleSpinBox, QPushButton, QToolButton { background: #ffffff; border: 1px solid #ced8e5;
    border-radius: 5px; padding: 6px 9px; }
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QPushButton:focus, QToolButton:focus {
    border-color: #326cb5; }
QPushButton:hover, QToolButton:hover { background: #e9f1fc; }
QToolButton:checked { background: #dcecff; color: #174f9e; border-color: #8fb4e6; }
QToolButton[role="propertyDisclosure"] {
    background: transparent; border: 1px solid transparent; padding: 4px 3px; font-weight: 600;
}
QToolButton[role="propertyDisclosure"]:hover { background: #e9f1fc; }
QToolButton[role="propertyDisclosure"]:focus { border-color: #326cb5; }
QFrame[role="propertyGroup"] QLineEdit, QFrame[role="propertyGroup"] QComboBox, QFrame[role="propertyGroup"] QDoubleSpinBox,
QFrame[role="propertyGroup"] QPushButton { padding: 4px 7px; }
QPushButton#primary { color: #ffffff; background: #174f9e; border: 1px solid #174f9e;
    font-weight: 600; padding: 8px; }
QPushButton#primary:hover { background: #133f80; }
QPushButton#primary:focus { border-color: #0b2b58; }
QPushButton:disabled, QPushButton#primary:disabled, QToolButton:disabled {
    color: #60738b; background: #edf1f6; border-color: #dbe2eb; }
QSplitter::handle { background: #e1e7ef; width: 5px; }
"""

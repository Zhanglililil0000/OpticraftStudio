"""Branded startup screen driven by completed initialization stages."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QSplashScreen

from asset_library import asset_path
from ui_language import ui_text


class StartupScreen(QSplashScreen):
    def __init__(self, *, editor=False):
        self.total = 2 if editor else 4
        self.level = 0
        self.caption = ""
        self.accent = QColor("#50edce" if editor else "#53d9ff")
        icon = QIcon(str(asset_path("brand/editor.svg" if editor else "brand/studio.svg")))
        QApplication.setWindowIcon(icon)
        panel = QPixmap(1200, 600)
        panel.setDevicePixelRatio(2)
        p = QPainter(panel)
        p.setRenderHint(QPainter.Antialiasing)
        gradient = QLinearGradient(30, 0, 580, 290)
        gradient.setColorAt(0, QColor("#071631"))
        gradient.setColorAt(1, QColor("#0d4359" if editor else "#10376b"))
        p.fillRect(0, 0, 600, 300, gradient)
        p.setPen(QPen(QColor(136, 205, 255, 60), 1.6, Qt.SolidLine, Qt.RoundCap))
        for x in range(300, 600, 16):
            for y in range(14, 232, 16):
                p.drawPoint(x, y)
        glass = QPolygonF([QPointF(454, 36), QPointF(560, 214), QPointF(348, 214)])
        p.setPen(QPen(self.accent, 1.6))
        p.setBrush(QColor(112, 212, 255, 28))
        p.drawPolygon(glass)
        for target, color in ((54, self.accent), (116, QColor("white")), (182, QColor("#ffb34b"))):
            p.setPen(QPen(color, 2))
            p.drawLine(499, 112, 603, target)
        p.setPen(QPen(QColor("white"), 2))
        p.drawPolyline(QPolygonF([QPointF(0, 178), QPointF(370, 178), QPointF(499, 112)]))
        p.setBrush(QColor("white"))
        p.drawEllipse(QPointF(499, 112), 4, 4)
        icon.paint(p, 32, 28, 58, 58)
        font = QFont()
        font.setPixelSize(31)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.drawText(34, 124, "OpticraftStudio")
        font.setPixelSize(13)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 2.4)
        p.setFont(font)
        p.setPen(self.accent)
        p.drawText(36, 150, "DLC EDITOR" if editor else "OPTICAL DESIGN")
        p.end()
        super().__init__(panel)

    def advance(self, level, caption):
        self.level = level
        self.caption = ui_text(caption)
        self.show()
        self.repaint()
        QApplication.processEvents()

    def drawContents(self, painter):
        painter.setPen(QColor("#dfedff"))
        font = painter.font()
        font.setPixelSize(13)
        painter.setFont(font)
        painter.drawText(36, 254, self.caption)
        painter.drawText(QRectF(480, 234, 84, 26), Qt.AlignRight | Qt.AlignVCenter,
                         f"{self.level * 100 // self.total}%")
        painter.fillRect(36, 269, 528, 4, QColor("#31567a"))
        painter.fillRect(36, 269, 528 * self.level // self.total, 4, self.accent)

"""Readings over time for one component, measurement point, and quantity."""

from ui_language import ui_text
from math import isfinite

from PySide6.QtCharts import QChart, QChartView, QDateTimeAxis, QLineSeries, QScatterSeries, QValueAxis
from PySide6.QtCore import QDateTime, QMargins, QPointF, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import QToolTip

from project import MEASUREMENT_UNITS
from appearance import theme_notifier, theme_tokens


class MeasurementTrend(QChartView):
    def __init__(self):
        chart = QChart()
        super().__init__(chart)
        self.setAccessibleName(ui_text("Measurement trend over time"))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setMinimumHeight(168)
        self.setMaximumHeight(210)
        chart.legend().hide()
        chart.setMargins(QMargins(3, 4, 6, 4))
        chart.setBackgroundRoundness(0)

        color = QColor("#175790")
        self.line = QLineSeries()
        self.line.setPen(QPen(color, 2))
        self.dots = QScatterSeries()
        self.dots.setColor(color)
        self.dots.setBorderColor(QColor("#ffffff"))
        self.dots.setMarkerSize(8)
        self.dots.hovered.connect(self.show_point)
        self.time_axis = QDateTimeAxis()
        self.time_axis.setTickCount(3)
        self.value_axis = QValueAxis()
        self.value_axis.setTickCount(4)
        self.value_axis.setLabelFormat("%.4g")
        self.unit = ""
        chart.addAxis(self.time_axis, Qt.AlignmentFlag.AlignBottom)
        chart.addAxis(self.value_axis, Qt.AlignmentFlag.AlignLeft)
        for series in (self.line, self.dots):
            chart.addSeries(series)
            series.attachAxis(self.time_axis)
            series.attachAxis(self.value_axis)
        theme_notifier().changed.connect(self.refresh_theme)
        self.refresh_theme()

    def refresh_theme(self, *_args):
        tokens = theme_tokens()
        chart = self.chart()
        bg_card = QColor(tokens["bg_card"])
        bg_canvas = QColor(tokens["bg_canvas"])
        accent = QColor(tokens["accent"])
        text_sec = QColor(tokens["text_secondary"])
        border_def = QColor(tokens["border_default"])
        border_sub = QColor(tokens["border_subtle"])
        chart.setBackgroundBrush(bg_card)
        chart.setPlotAreaBackgroundVisible(True)
        chart.setPlotAreaBackgroundBrush(bg_canvas)
        self.setBackgroundBrush(bg_card)
        self.line.setPen(QPen(accent, 2))
        self.dots.setColor(accent)
        self.dots.setBorderColor(bg_card)
        for axis in (self.time_axis, self.value_axis):
            axis.setLabelsBrush(text_sec)
            axis.setTitleBrush(text_sec)
            axis.setLinePenColor(border_def)
            axis.setGridLineColor(border_sub)

    def plot(self, records):
        units = MEASUREMENT_UNITS[records[0].quantity]
        display_unit = 1
        if any(record.unit == units[2] and not isfinite(record.value * 1000) for record in records):
            display_unit = 2
        self.unit = units[display_unit]
        points = [
            QPointF(QDateTime.fromString(record.timestamp, Qt.DateFormat.ISODateWithMs).toMSecsSinceEpoch(),
                    record.value * 1000.0 ** (units.index(record.unit) - display_unit))
            for record in records
        ]
        points.sort(key=QPointF.x)
        first, last = int(points[0].x()), int(points[-1].x())
        span = last - first
        margin = max(1, span // 12) if span else 60_000
        start = QDateTime.fromMSecsSinceEpoch(first - margin)
        end = QDateTime.fromMSecsSinceEpoch(last + margin)
        if start.date() != end.date():
            self.time_axis.setFormat("MM-dd" if span >= 86_400_000 else "MM-dd HH:mm")
        elif 0 < span < 1000:
            self.time_axis.setFormat("HH:mm:ss.zzz")
        else:
            self.time_axis.setFormat("HH:mm" if span >= 900_000 else "HH:mm:ss")
        self.time_axis.setTickCount(2 if 0 < span < 5000 else 3)
        self.time_axis.setRange(start, end)
        low, high = min(point.y() for point in points), max(point.y() for point in points)
        pad = (high - low) * 0.09 or high * 0.09 or 0.1
        ceiling = high + pad
        self.value_axis.setRange(max(0, low - pad), ceiling if isfinite(ceiling) else high)
        if isfinite(ceiling):
            self.value_axis.applyNiceNumbers()
        self.value_axis.setTitleText(self.unit)
        self.line.replace(points)
        self.dots.replace(points)
        self.refresh_theme()
        return f"{points[-1].y():.6g} {self.unit}"

    def show_point(self, point, hovered):
        if hovered:
            time = QDateTime.fromMSecsSinceEpoch(int(point.x())).toString("yyyy-MM-dd HH:mm:ss")
            QToolTip.showText(QCursor.pos(), f"{time}\n{point.y():.6g} {self.unit}", self)
        else:
            QToolTip.hideText()

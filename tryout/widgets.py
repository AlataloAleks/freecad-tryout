# SPDX-License-Identifier: LGPL-2.1-or-later
"""Small parts of the panel."""
from PySide import QtCore, QtWidgets

W = QtWidgets
SMALL = "QPushButton { min-width: 24px; padding-left: 3px; padding-right: 3px }"


class NumberField(W.QDoubleSpinBox):
    """Number field that does not change when the wheel scrolls past it."""

    def __init__(self, suffix=" mm", decimals=2, low=-100000, high=100000):
        super().__init__()
        self.setRange(low, high)
        self.setDecimals(decimals)
        self.setSuffix(suffix)
        self.setButtonSymbols(W.QAbstractSpinBox.NoButtons)
        self.setAlignment(QtCore.Qt.AlignRight)
        self.setKeyboardTracking(False)
        self.setMinimumHeight(32)

    def wheelEvent(self, ev):
        ev.ignore()

    def show_value(self, v):
        """Set it without telling anybody."""
        self.blockSignals(True)
        self.setValue(v)
        self.blockSignals(False)


class Slider(W.QSlider):
    """Slider for a number with one decimal. moved(value) for every step, let_go() once
    at the end of a drag, or a moment after the last key or click."""
    moved = QtCore.Signal(float)
    let_go = QtCore.Signal()

    def __init__(self, low, high):
        super().__init__(QtCore.Qt.Horizontal)
        self.setRange(round(low * 10), round(high * 10))
        self.setSingleStep(10)
        self.setPageStep(max(10, round((high - low) / 2)))
        self.setMinimumHeight(28)
        self.wait = QtCore.QTimer(self, singleShot=True, interval=400)
        self.wait.timeout.connect(self.let_go)
        self.valueChanged.connect(self._changed)
        self.sliderReleased.connect(self.let_go)
        self.ends = (low, high)

    def _changed(self, v):
        self.moved.emit(max(self.ends[0], min(self.ends[1], v / 10.0)))
        if not self.isSliderDown():
            self.wait.start()

    def show_value(self, v):
        if not self.isSliderDown():
            self.blockSignals(True)
            self.setValue(round(v * 10))
            self.blockSignals(False)

    def wheelEvent(self, ev):
        ev.ignore()

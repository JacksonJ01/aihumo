"""Qt controls and visualization for the JAX Space Lab orbital sandbox."""
from __future__ import annotations

from math import hypot

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .space_simulation import OrbitalSandbox, SpacecraftConfig


class SimulationCanvas(QWidget):
    def __init__(self, sandbox: OrbitalSandbox, parent=None):
        super().__init__(parent)
        self.sandbox = sandbox
        self.setMinimumSize(520, 420)
        self.setAutoFillBackground(False)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#081326"))
        center_x = self.width() / 2.0
        center_y = self.height() / 2.0
        scale = self._scale()

        painter.setPen(QPen(QColor("#1a3153"), 1))
        for fraction in (0.25, 0.5, 0.75):
            painter.drawLine(int(self.width() * fraction), 0, int(self.width() * fraction), self.height())
            painter.drawLine(0, int(self.height() * fraction), self.width(), int(self.height() * fraction))

        earth_radius = max(12.0, 6_371_000.0 * scale)
        painter.setPen(QPen(QColor("#4b82c5"), 2))
        painter.setBrush(QColor("#173b68"))
        painter.drawEllipse(
            int(center_x - earth_radius), int(center_y - earth_radius),
            int(earth_radius * 2), int(earth_radius * 2),
        )

        points = self.sandbox.trajectory
        if len(points) > 1:
            painter.setPen(QPen(QColor("#5de1cf"), 2))
            for first, second in zip(points, points[1:]):
                x1, y1 = self._screen(first[0], first[1], scale, center_x, center_y)
                x2, y2 = self._screen(second[0], second[1], scale, center_x, center_y)
                painter.drawLine(int(x1), int(y1), int(x2), int(y2))

        spacecraft_x, spacecraft_y = self._screen(
            self.sandbox.state.x_m, self.sandbox.state.y_m, scale, center_x, center_y
        )
        painter.setPen(QPen(QColor("#fff1a8"), 2))
        painter.setBrush(QColor("#fff1a8"))
        painter.drawEllipse(int(spacecraft_x - 5), int(spacecraft_y - 5), 10, 10)
        painter.setPen(QColor("#b9c9e4"))
        painter.drawText(14, 24, "TWO-BODY ORBIT · NOT TO SCALE")
        painter.drawText(14, self.height() - 14, "teal = trajectory   gold = spacecraft   blue = Earth")

    def _scale(self) -> float:
        extent = max(
            [6_371_000.0 * 2.0]
            + [hypot(x, y) for x, y in self.sandbox.trajectory]
        )
        return min(self.width(), self.height()) * 0.42 / max(extent, 1.0)

    @staticmethod
    def _screen(x, y, scale, center_x, center_y):
        return center_x + x * scale, center_y - y * scale


class SpaceSimulationWidget(QWidget):
    """Interactive first milestone for the JAX Space Lab project."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sandbox = OrbitalSandbox()
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._advance_live)
        self.controls: dict[str, QDoubleSpinBox] = {}

        root = QVBoxLayout(self)
        intro = QLabel(
            "JAX Space Lab · Change a physical assumption, run the experiment, and visualize what nature says.",
            objectName="subAppDescription",
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        body = QHBoxLayout()
        root.addLayout(body, 1)
        body.addWidget(self._build_controls(), 0)
        right = QVBoxLayout()
        self.canvas = SimulationCanvas(self.sandbox)
        right.addWidget(self.canvas, 1)
        self.telemetry = QLabel(objectName="statusPanel")
        self.telemetry.setWordWrap(True)
        right.addWidget(self.telemetry)
        body.addLayout(right, 1)
        self._refresh()

    def _build_controls(self) -> QGroupBox:
        group = QGroupBox("Spacecraft inputs")
        group.setMinimumWidth(285)
        layout = QVBoxLayout(group)
        form = QFormLayout()
        fields = (
            ("dry_mass_kg", "Dry mass", 100.0, 100_000.0, 100.0, " kg"),
            ("propellant_kg", "Propellant", 0.0, 100_000.0, 100.0, " kg"),
            ("thrust_kn", "Thrust", 0.0, 10_000.0, 1.0, " kN"),
            ("isp_s", "Specific impulse", 1.0, 2_000.0, 1.0, " s"),
            ("altitude_km", "Initial altitude", 1.0, 100_000.0, 10.0, " km"),
            ("initial_velocity_km_s", "Initial velocity", 0.0, 100.0, 0.01, " km/s"),
            ("burn_duration_s", "Burn duration", 0.0, 100_000.0, 1.0, " s"),
            ("burn_angle_deg", "Burn angle", -180.0, 180.0, 5.0, "°"),
        )
        for key, label, minimum, maximum, step, suffix in fields:
            spin = QDoubleSpinBox()
            spin.setRange(minimum, maximum)
            spin.setSingleStep(step)
            spin.setSuffix(suffix)
            spin.setValue(getattr(self.sandbox.config, key))
            spin.valueChanged.connect(self._input_changed)
            self.controls[key] = spin
            form.addRow(label, spin)
        layout.addLayout(form)

        actions = QGridLayout()
        self.run_button = QPushButton("▶ Start")
        self.run_button.setObjectName("primary")
        self.run_button.clicked.connect(self._toggle_running)
        actions.addWidget(self.run_button, 0, 0, 1, 2)
        step = QPushButton("Step 10 s")
        step.clicked.connect(lambda: self._step(10.0))
        actions.addWidget(step, 1, 0)
        reset = QPushButton("Reset")
        reset.clicked.connect(self._reset)
        actions.addWidget(reset, 1, 1)
        layout.addLayout(actions)

        hint = QLabel(
            "Burn angle: 0° prograde, 180° retrograde, +90° radial-out.\n"
            "The orbit is not scripted: gravity and thrust are integrated each step.",
        )
        hint.setWordWrap(True)
        hint.setObjectName("subAppDescription")
        layout.addWidget(hint)
        layout.addStretch(1)
        return group

    def _input_changed(self, _value: float) -> None:
        self._reset()

    def _config(self) -> SpacecraftConfig:
        return SpacecraftConfig(**{key: field.value() for key, field in self.controls.items()})

    def _toggle_running(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.run_button.setText("▶ Start")
        else:
            self.timer.start()
            self.run_button.setText("Ⅱ Pause")

    def _advance_live(self) -> None:
        self._step(5.0)

    def _step(self, dt_s: float) -> None:
        self.sandbox.step(dt_s)
        if self.sandbox.burn_complete and self.timer.isActive():
            self.timer.stop()
            self.run_button.setText("▶ Start")
        self._refresh()

    def _reset(self) -> None:
        was_running = self.timer.isActive()
        self.timer.stop()
        self.sandbox.reset(self._config())
        self.run_button.setText("Ⅱ Pause" if was_running else "▶ Start")
        if was_running:
            self.timer.start()
        self._refresh()

    def _refresh(self) -> None:
        self.canvas.update()
        self.telemetry.setText(
            "<b>Live telemetry</b> · "
            f"t = {self.sandbox.state.time_s:,.0f} s &nbsp;|&nbsp; "
            f"altitude = {self.sandbox.altitude_km:,.1f} km &nbsp;|&nbsp; "
            f"speed = {self.sandbox.speed_km_s:,.3f} km/s<br>"
            f"propellant = {self.sandbox.state.propellant_kg:,.1f} kg &nbsp;|&nbsp; "
            f"mass flow = {self.sandbox.mass_flow_kg_s:,.3f} kg/s &nbsp;|&nbsp; "
            f"T/W = {self.sandbox.thrust_to_weight:,.2f} &nbsp;|&nbsp; "
            f"available Δv = {self.sandbox.available_delta_v_m_s / 1000:,.2f} km/s"
        )

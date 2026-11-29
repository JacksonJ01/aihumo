"""Small, inspectable two-body orbital sandbox for JAX Space Lab.

The simulator deliberately keeps the physics separate from the Qt view.  It is
not a flight dynamics library; it is an educational first slice where changing
mass, thrust, ISP, or the burn direction visibly changes the resulting orbit.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from math import cos, hypot, log, pi, sin


G = 6.67430e-11
EARTH_MASS = 5.972e24
EARTH_RADIUS = 6_371_000.0
STANDARD_GRAVITY = 9.80665
EARTH_MU = G * EARTH_MASS


@dataclass
class SpacecraftConfig:
    dry_mass_kg: float = 1000.0
    propellant_kg: float = 2000.0
    thrust_kn: float = 50.0
    isp_s: float = 320.0
    altitude_km: float = 200.0
    initial_velocity_km_s: float = 7.79
    burn_duration_s: float = 30.0
    burn_angle_deg: float = 0.0


@dataclass
class SpacecraftState:
    time_s: float
    x_m: float
    y_m: float
    vx_m_s: float
    vy_m_s: float
    propellant_kg: float
    burn_time_s: float = 0.0


def circular_velocity_m_s(altitude_km: float) -> float:
    """Return the ideal circular velocity for a low Earth orbit altitude."""
    radius = EARTH_RADIUS + max(0.0, altitude_km) * 1000.0
    return (EARTH_MU / radius) ** 0.5


def initial_state(config: SpacecraftConfig) -> SpacecraftState:
    radius = EARTH_RADIUS + max(0.0, config.altitude_km) * 1000.0
    return SpacecraftState(
        time_s=0.0,
        x_m=radius,
        y_m=0.0,
        vx_m_s=0.0,
        vy_m_s=max(0.0, config.initial_velocity_km_s) * 1000.0,
        propellant_kg=max(0.0, config.propellant_kg),
    )


class OrbitalSandbox:
    """Deterministic two-body model with a finite-duration thrust burn."""

    def __init__(self, config: SpacecraftConfig | None = None):
        self.config = config or SpacecraftConfig()
        self.state = initial_state(self.config)
        self.trajectory: list[tuple[float, float]] = [(self.state.x_m, self.state.y_m)]

    @property
    def total_mass_kg(self) -> float:
        return self.config.dry_mass_kg + self.state.propellant_kg

    @property
    def thrust_n(self) -> float:
        return max(0.0, self.config.thrust_kn) * 1000.0

    @property
    def mass_flow_kg_s(self) -> float:
        if self.config.isp_s <= 0 or self.thrust_n <= 0:
            return 0.0
        return self.thrust_n / (self.config.isp_s * STANDARD_GRAVITY)

    @property
    def available_delta_v_m_s(self) -> float:
        initial_mass = max(1e-9, self.config.dry_mass_kg + self.config.propellant_kg)
        final_mass = max(1e-9, self.config.dry_mass_kg)
        if self.config.isp_s <= 0 or initial_mass <= final_mass:
            return 0.0
        return self.config.isp_s * STANDARD_GRAVITY * log(initial_mass / final_mass)

    @property
    def altitude_km(self) -> float:
        return (hypot(self.state.x_m, self.state.y_m) - EARTH_RADIUS) / 1000.0

    @property
    def speed_km_s(self) -> float:
        return hypot(self.state.vx_m_s, self.state.vy_m_s) / 1000.0

    @property
    def thrust_to_weight(self) -> float:
        weight = self.total_mass_kg * STANDARD_GRAVITY
        return self.thrust_n / weight if weight > 0 else 0.0

    @property
    def burn_complete(self) -> bool:
        return (
            self.state.burn_time_s >= max(0.0, self.config.burn_duration_s)
            or self.state.propellant_kg <= 1e-8
        )

    def reset(self, config: SpacecraftConfig | None = None) -> None:
        if config is not None:
            self.config = replace(config)
        self.state = initial_state(self.config)
        self.trajectory = [(self.state.x_m, self.state.y_m)]

    def step(self, dt_s: float = 1.0) -> SpacecraftState:
        """Advance with semi-implicit Euler integration and return the state.

        Large UI steps are split into one-second slices so a burn ending in the
        middle of a requested interval cannot apply thrust beyond its duration.
        """
        remaining = max(1e-4, float(dt_s))
        while remaining > 1e-9:
            slice_dt = min(1.0, remaining)
            self._step_once(slice_dt)
            remaining -= slice_dt
        return self.state

    def _step_once(self, dt_s: float) -> SpacecraftState:
        """Advance one short slice; kept separate to make burn timing explicit."""
        dt = max(1e-4, float(dt_s))
        radius = max(1.0, hypot(self.state.x_m, self.state.y_m))
        gravity_scale = -EARTH_MU / (radius**3)
        ax = gravity_scale * self.state.x_m
        ay = gravity_scale * self.state.y_m

        burn_dt = 0.0
        thrust = 0.0
        if not self.burn_complete:
            burn_dt = min(dt, self.config.burn_duration_s - self.state.burn_time_s)
            burn_dt = max(0.0, burn_dt)
            thrust = min(self.mass_flow_kg_s * burn_dt, self.state.propellant_kg)
            if burn_dt > 0 and thrust > 0:
                radial_x = self.state.x_m / radius
                radial_y = self.state.y_m / radius
                prograde_x = -radial_y
                prograde_y = radial_x
                angle = self.config.burn_angle_deg * pi / 180.0
                direction_x = prograde_x * cos(angle) + radial_x * sin(angle)
                direction_y = prograde_y * cos(angle) + radial_y * sin(angle)
                mass = max(1e-9, self.total_mass_kg)
                ax += self.thrust_n * direction_x / mass
                ay += self.thrust_n * direction_y / mass

        self.state.vx_m_s += ax * dt
        self.state.vy_m_s += ay * dt
        self.state.x_m += self.state.vx_m_s * dt
        self.state.y_m += self.state.vy_m_s * dt
        self.state.time_s += dt
        self.state.propellant_kg = max(0.0, self.state.propellant_kg - thrust)
        self.state.burn_time_s += burn_dt
        self.trajectory.append((self.state.x_m, self.state.y_m))
        if len(self.trajectory) > 2500:
            self.trajectory = self.trajectory[-2500:]
        return self.state

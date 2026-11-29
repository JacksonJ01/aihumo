from math import isclose
import sys
from pathlib import Path

AppsRoot = Path(__file__).resolve().parents[2]
if str(AppsRoot) not in sys.path:
    sys.path.insert(0, str(AppsRoot))

from AIHMapps.Space_Workspace.space_simulation import (
    EARTH_RADIUS,
    OrbitalSandbox,
    SpacecraftConfig,
    circular_velocity_m_s,
)
from AIHMapps.Space_Workspace.space_simulation_widget import SpaceSimulationWidget


def test_circular_velocity_is_in_low_earth_orbit_range():
    velocity = circular_velocity_m_s(200.0)
    assert 7_700 < velocity < 7_900


def test_rocket_equation_and_twr_are_derived_from_inputs():
    config = SpacecraftConfig(
        dry_mass_kg=1000.0,
        propellant_kg=2000.0,
        thrust_kn=50.0,
        isp_s=320.0,
    )
    sandbox = OrbitalSandbox(config)
    assert isclose(sandbox.available_delta_v_m_s, 320 * 9.80665 * __import__("math").log(3.0))
    assert isclose(sandbox.thrust_to_weight, 50_000 / (3_000 * 9.80665))


def test_burn_consumes_propellant_and_changes_the_integrated_trajectory():
    config = SpacecraftConfig(
        dry_mass_kg=1000.0,
        propellant_kg=100.0,
        thrust_kn=10.0,
        isp_s=300.0,
        burn_duration_s=10.0,
    )
    sandbox = OrbitalSandbox(config)
    start_position = (sandbox.state.x_m, sandbox.state.y_m)
    sandbox.step(10.0)
    assert sandbox.state.propellant_kg < 100.0
    assert sandbox.state.time_s == 10.0
    assert (sandbox.state.x_m, sandbox.state.y_m) != start_position
    assert sandbox.trajectory[-1] == (sandbox.state.x_m, sandbox.state.y_m)


def test_sandbox_starts_above_earth():
    sandbox = OrbitalSandbox()
    assert sandbox.altitude_km > 0
    assert sandbox.state.x_m > EARTH_RADIUS


def test_space_simulation_widget_exposes_the_lab_controls(qt_app):
    widget = SpaceSimulationWidget()
    try:
        assert widget.run_button.text() == "▶ Start"
        assert set(widget.controls) == {
            "dry_mass_kg",
            "propellant_kg",
            "thrust_kn",
            "isp_s",
            "altitude_km",
            "initial_velocity_km_s",
            "burn_duration_s",
            "burn_angle_deg",
        }
    finally:
        widget.close()

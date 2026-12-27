"""Seed renewable asset fleet (hydro turbines, pumps, motors, bearings)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Asset

SEED_ASSETS = [
    ("TURBINE_01", "hydro_turbine", "Hydro Turbine 01", "Dam A"),
    ("TURBINE_02", "hydro_turbine", "Hydro Turbine 02", "Dam A"),
    ("PUMP_01", "pump", "Cooling Pump 01", "Plant 1"),
    ("PUMP_02", "pump", "Cooling Pump 02", "Plant 1"),
    ("MOTOR_01", "motor", "Generator Motor 01", "Plant 2"),
    ("MOTOR_02", "motor", "Generator Motor 02", "Plant 2"),
    ("BEARING_01", "bearing", "Turbine Bearing 01", "Dam A"),
    ("BEARING_02", "bearing", "Turbine Bearing 02", "Dam B"),
]


def seed_assets(db: Session) -> None:
    for asset_id, asset_type, name, location in SEED_ASSETS:
        if db.get(Asset, asset_id) is None:
            db.add(
                Asset(
                    id=asset_id,
                    asset_type=asset_type,
                    name=name,
                    location=location,
                )
            )
    db.commit()

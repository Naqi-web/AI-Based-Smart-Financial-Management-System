"""Data export and demo data."""

import io
import zipfile
from datetime import date
from pathlib import Path

import pytest

from database.demo_data import load_demo_data
from database.errors import ConflictError
from database.services.export import EXPORT_TABLES, export_zip


def test_export_contains_every_table(ready_db: Path) -> None:
    load_demo_data(today=date(2026, 12, 11), db_path=ready_db)
    archive = zipfile.ZipFile(io.BytesIO(export_zip(db_path=ready_db)))
    assert sorted(archive.namelist()) == sorted(f"{t}.csv" for t in EXPORT_TABLES)
    customers = archive.read("customers.csv").decode().strip().splitlines()
    assert len(customers) == 6


def test_demo_data_refuses_a_used_workspace(ready_db: Path) -> None:
    load_demo_data(today=date(2026, 12, 11), db_path=ready_db)
    with pytest.raises(ConflictError):
        load_demo_data(today=date(2026, 12, 11), db_path=ready_db)

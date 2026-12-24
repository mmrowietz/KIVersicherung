"""Ablage der lokalen Datenbanken. KIV_DATA_DIR verlegt sie, etwa für Tests."""
import os
from pathlib import Path


def data_dir():
    return Path(os.environ.get("KIV_DATA_DIR") or Path(__file__).resolve().parents[2] / "data")


def contracts_path():
    return data_dir() / "automation.db"


def calculations_path():
    return data_dir() / "calculations.db"

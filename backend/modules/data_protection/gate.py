"""Automatische Entscheidungen laufen in neu eingerichteten Beständen erst nach bestätigter Folgenabschätzung."""
import json

from . import journal
from .rules import ASSESSMENT


def required(db):
    return db.execute("SELECT 1 FROM privacy_setup").fetchone() is not None


def blocked(db, code, decides):
    return decides and required(db) and not any(code in json.loads(item["processes"]) for item in journal.confirmed(db, ASSESSMENT))

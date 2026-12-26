"""Zuweisung einer Variante: fest aus Experiment und Pseudonym berechnet, zu gleichen Teilen."""
import hashlib

VERSION = "experiment-assignment-v1"


def variant_of(experiment_id, pseudonym, variants):
    digest = hashlib.sha256(f"{VERSION}|{experiment_id}|{pseudonym}".encode()).digest()
    return variants[int.from_bytes(digest[:8], "big") % len(variants)]

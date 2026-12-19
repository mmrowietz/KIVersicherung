"""Unveränderliche Beschreibungen von Prozessen und Schritten."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    description: str
    modules: tuple[str, ...]
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True)
class Process:
    id: str
    title: str
    description: str
    steps: tuple[Step, ...]

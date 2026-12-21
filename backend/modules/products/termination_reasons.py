"""Vordefinierte Gründe mit Sparten- und Produktbezug."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ReasonOption:
    code: str
    label: str

    def __post_init__(self):
        if not self.code or not self.label:
            raise ValueError("Grundkennung und Bezeichnung werden benötigt.")


@dataclass(frozen=True)
class LineReasonCatalog:
    line_id: str
    version: str
    cancellation: tuple[ReasonOption, ...]
    withdrawal: tuple[ReasonOption, ...]

    def __post_init__(self):
        if not self.line_id or not self.version:
            raise ValueError("Sparte und Katalogversion werden benötigt.")
        for options in (self.cancellation, self.withdrawal):
            if not options or len({o.code for o in options}) != len(options):
                raise ValueError("Eindeutige Gründe je Vorgangsart werden benötigt.")


@dataclass(frozen=True)
class ProductReasonCatalog:
    product_id: str
    version: str
    line: LineReasonCatalog
    cancellation_codes: tuple[str, ...]
    withdrawal_codes: tuple[str, ...]

    def __post_init__(self):
        if not self.product_id or not self.version:
            raise ValueError("Produkt und Katalogversion werden benötigt.")
        for kind in ("cancellation", "withdrawal"):
            codes = getattr(self, kind + "_codes")
            available = {o.code for o in getattr(self.line, kind)}
            if not codes or len(set(codes)) != len(codes) or not set(codes) <= available:
                raise ValueError("Produktgründe müssen eindeutig in der Sparte definiert sein.")

    def options(self, kind):
        if kind not in ("cancellation", "withdrawal"):
            raise ValueError("Unbekannte Vorgangsart.")
        codes = getattr(self, kind + "_codes")
        options = {o.code: o for o in getattr(self.line, kind)}
        return tuple(options[code] for code in codes)

    def resolve(self, kind, code):
        for option in self.options(kind):
            if isinstance(code, str) and option.code == code:
                return option
        raise ValueError("Bitte einen für diese Produktversion zulässigen Grund auswählen.")

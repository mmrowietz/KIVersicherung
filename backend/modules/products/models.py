"""Fachmodelle für versionierte Produkte und diskrete Beitragsfunktionen."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Mapping

from .underwriting import AcceptanceRules
from .change_pricing import ChangePricingRules
from .termination_terms import TerminationTerms
from . import legal_minimum
from .termination_reasons import ProductReasonCatalog
from .business_events import ProductEventCatalog
from .payment_plan import PaymentPlanRules
from .renewal import RenewalRules
from .tariff_change import TariffChangeRules
from .premium_adjustment import PremiumAdjustmentRules
from .claim_reserves import ReserveRules
from .claim_rules import CLAIM_EVENTS, ClaimRules
from .insurance_tax import LineTax
from .offer_rules import OfferRules
from .coverage_features import Condition, Exclusion, require_unique

InputValue = str | int


def _nonnegative(value: Decimal) -> None:
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise ValueError("Ein endlicher, nichtnegativer Decimal-Wert wird benötigt.")


@dataclass(frozen=True)
class FactorTable:
    parameter: str
    values: tuple[tuple[InputValue, Decimal], ...]

    def __post_init__(self):
        if not self.parameter or not self.values:
            raise ValueError("Parameter und Faktorwerte werden benötigt.")
        if len({key for key, _ in self.values}) != len(self.values):
            raise ValueError("Doppelte Eingabewerte.")
        for key, factor in self.values:
            if type(key) not in (str, int):
                raise ValueError("Eingabewerte müssen Text oder Ganzzahlen sein.")
            _nonnegative(factor)

    def lookup(self, inputs: Mapping[str, InputValue]) -> Decimal:
        value = inputs.get(self.parameter)
        for key, factor in self.values:
            if type(value) is type(key) and value == key:
                return factor
        raise ValueError(f"Unbekannter oder fehlender Wert für {self.parameter}.")


@dataclass(frozen=True)
class PremiumTerm:
    base: Decimal
    factors: tuple[FactorTable, ...] = ()

    def __post_init__(self):
        _nonnegative(self.base)
        if len({table.parameter for table in self.factors}) != len(self.factors):
            raise ValueError("Parameter darf je Strang nur einmal vorkommen.")

    def calculate(self, inputs: Mapping[str, InputValue]) -> Decimal:
        result = self.base
        for table in self.factors:
            result *= table.lookup(inputs)
        return result


@dataclass(frozen=True)
class PremiumModel:
    damage_cost: PremiumTerm
    fixed_cost: PremiumTerm
    currency: str
    period: str

    def calculate(self, inputs: Mapping[str, InputValue]) -> Decimal:
        return self.damage_cost.calculate(inputs) + self.fixed_cost.calculate(inputs)


@dataclass(frozen=True)
class Coverage:
    id: str
    title: str
    description: str
    limit: Decimal | None = None  # je Schaden
    terms: tuple[str, ...] = ()  # Leistungsversprechen im Wortlaut
    requires: tuple[Condition, ...] = ()  # Alle müssen zutreffen
    exclusions: tuple[Exclusion, ...] = ()
    deductible: Decimal | None = None  # Selbstbeteiligung je Schaden
    part_of: str | None = None  # Leistung früherer Versionen, die hier aufgeteilt ist

    def __post_init__(self):
        for amount in (self.limit, self.deductible):
            if amount is not None:
                _nonnegative(amount)
        if self.deductible and self.limit is not None and self.deductible >= self.limit:
            raise ValueError("Die Selbstbeteiligung liegt unter der Leistungsgrenze.")
        require_unique(self.requires)
        for exclusion in self.exclusions:
            require_unique(exclusion.when)

    def describe(self):
        """Kurzfassung, die Berechnungen und Angebote festhalten. Die Bedingungen folgen aus der Produktversion."""
        return {"id": self.id, "title": self.title, "description": self.description,
                "limit": str(self.limit) if self.limit is not None else None,
                **({"deductible": str(self.deductible)} if self.deductible else {})}

    def detail(self):
        """Kurzfassung mit Leistungsversprechen, Merkmalen und Ausschlüssen, soweit die Version sie festlegt."""
        return {**self.describe(), **({
            "terms": [{"id": f"{self.id}.{number}", "text": text} for number, text in enumerate(self.terms, 1)],
            "requires": [condition.describe() for condition in self.requires],
            "exclusions": [exclusion.describe() for exclusion in self.exclusions]} if self.terms else {})}


@dataclass(frozen=True)
class Product:
    id: str
    line: str
    name: str


@dataclass(frozen=True)
class ProductVersion:
    product: Product
    version: str
    valid_from: date
    contents: tuple[Coverage, ...]
    premium_model: PremiumModel
    acceptance_rules: AcceptanceRules
    change_pricing_rules: ChangePricingRules
    termination_terms: TerminationTerms
    termination_reasons: ProductReasonCatalog
    valid_until: date | None = None
    business_events: ProductEventCatalog | None = None
    payment_plan_rules: PaymentPlanRules = PaymentPlanRules("yearly-only-v1", (("yearly", Decimal("0")),))
    renewal_rules: RenewalRules | None = None  # None: Befristete Verträge laufen aus
    tariff_change_rules: TariffChangeRules | None = None  # None: Kein Wechsel in eine andere Version
    adjustment_rules: PremiumAdjustmentRules | None = None  # None: Keine Beitragsanpassung im Bestand
    claim_rules: ClaimRules | None = None  # None: Keine Schadenmeldung
    reserve_rules: ReserveRules | None = None  # Pflicht, wenn Schäden gemeldet werden können
    tax_rules: LineTax | None = None  # None: Es kann keine Rechnung entstehen
    offer_rules: OfferRules | None = None  # None: Keine Angebote zu dieser Version
    general_exclusions: tuple[Exclusion, ...] | None = None  # None: Version ohne gegliederte Leistungen

    def __post_init__(self):
        if not isinstance(self.acceptance_rules, AcceptanceRules):
            raise ValueError("Jede Produktversion benötigt Annahme- und Ablehnungsregeln.")
        if not isinstance(self.change_pricing_rules, ChangePricingRules):
            raise ValueError("Jede Produktversion benötigt Beitragsregeln für Bestandsänderungen.")
        if not isinstance(self.termination_terms, TerminationTerms):
            raise ValueError("Jede Produktversion benötigt Fristen für Widerruf und Storno.")
        if (not isinstance(self.termination_reasons, ProductReasonCatalog)
                or self.termination_reasons.product_id != self.product.id
                or self.termination_reasons.line.line_id != self.acceptance_rules.line_id):
            raise ValueError("Beendigungsgründe müssen zu Produkt und Sparte passen.")
        if self.business_events is not None and (
                self.business_events.product_id != self.product.id
                or self.business_events.line.line_id != self.acceptance_rules.line_id):
            raise ValueError("Geschäftsvorfälle müssen zu Produkt und Sparte passen.")
        if self.renewal_rules is not None and (self.business_events is None or not {"contract_renewal", "contract_expiry"}
                                               <= {event.code for event in self.business_events.events("insurer", "term")}):
            raise ValueError("Eine Verlängerungsregel benötigt die Vorgänge für Verlängerung und Auslaufen.")
        if self.tariff_change_rules is not None and (self.business_events is None or "tariff_change" not in {
                event.code for event in self.business_events.events("customer", "change")}):
            raise ValueError("Eine Wechselregel benötigt den Vorgang für den Tarifwechsel.")
        if self.adjustment_rules is not None and (self.business_events is None or not {
                "premium_adjustment", "special_cancellation"} <= {event.code for event in self.business_events.events()}):
            raise ValueError("Eine Anpassungsregel benötigt die Vorgänge für Beitragsanpassung und Sonderkündigung.")
        if self.claim_rules is not None and (self.business_events is None or not CLAIM_EVENTS <= {
                event.code for event in self.business_events.events(category="claim")}):
            raise ValueError("Eine Schadenregel benötigt alle Vorgänge von der Meldung bis zur Zahlung.")
        if self.reserve_rules is not None and self.reserve_rules.line.line_id != self.acceptance_rules.line_id:
            raise ValueError("Reserven müssen zur Sparte passen.")
        if self.claim_rules is not None and (self.reserve_rules is None or not {
                kind.code for kind in self.claim_rules.kinds} <= set(self.reserve_rules.amounts())):
            raise ValueError("Jede Schadenart benötigt eine Reserve.")
        if self.tax_rules is not None and self.tax_rules.line_id != self.acceptance_rules.line_id:
            raise ValueError("Die Versicherungsteuer muss zur Sparte passen.")
        if not self.version or not self.contents:
            raise ValueError("Version und Leistungsinhalte werden benötigt.")
        if self.valid_until is not None and self.valid_until < self.valid_from:
            raise ValueError("Ungültiger Gültigkeitszeitraum.")
        if len({item.id for item in self.contents}) != len(self.contents):
            raise ValueError("Leistungskennungen müssen eindeutig sein.")
        if self.general_exclusions is not None:
            self._require_complete_terms()
        legal_minimum.require(self)

    def _require_complete_terms(self):
        """Gegliederte Leistungen haben Text und Merkmale und sind über eine Schadenart erreichbar."""
        known = {item.id for item in self.contents}
        if gaps := [item.id for item in self.contents if not all(item.terms) or not item.terms or not item.requires]:
            raise ValueError("Text oder Deckungsmerkmale fehlen: " + ", ".join(gaps))
        exclusions = [*self.general_exclusions, *(exclusion for item in self.contents for exclusion in item.exclusions)]
        if len({exclusion.id for exclusion in exclusions}) != len(exclusions):
            raise ValueError("Ausschlüsse benötigen eindeutige Kennungen.")
        for exclusion in self.general_exclusions:
            require_unique(exclusion.when)
            if not set(exclusion.except_for) <= known:
                raise ValueError("Eine Ausnahme vom Ausschluss nennt eine unbekannte Leistung.")
        if self.claim_rules is not None and {kind.coverage_id for kind in self.claim_rules.kinds} != known:
            raise ValueError("Jede gegliederte Leistung benötigt eine Schadenart und umgekehrt.")

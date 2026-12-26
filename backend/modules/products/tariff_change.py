"""Zulässige Wechsel zwischen Versionen eines Produkts und ihre Leistungsunterschiede."""
from dataclasses import dataclass


@dataclass(frozen=True)
class TariffChangeRules:
    version: str
    targets: tuple[str, ...]  # Produktversionen, in die gewechselt werden darf

    def __post_init__(self):
        if not self.version or not self.targets or len(set(self.targets)) != len(self.targets):
            raise ValueError("Regelversion und eindeutige Zielversionen werden benötigt.")


def _limits(version):
    return version.acceptance_rules.line_id, version.acceptance_rules.max_active_contracts


def check_targets(versions):
    """Ein Wechsel darf keine Vereinbarung treffen, die der neue Tarif nicht kennt."""
    for (product, _), source in versions.items():
        for name in source.tariff_change_rules.targets if source.tariff_change_rules else ():
            target = versions.get((product, name))
            if target is None or target is source:
                raise ValueError("Ein Tarifwechsel benötigt eine andere, vorhandene Version desselben Produkts.")
            if _limits(source) != _limits(target) or source.payment_plan_rules != target.payment_plan_rules or (
                    source.renewal_rules and not target.renewal_rules):
                raise ValueError(f"Die Versionen {source.version} und {name} sind für einen Wechsel nicht vereinbar.")


def _limit(item, currency):
    return (f"bis {item.limit} {currency}" if item.limit is not None else "ohne Höchstbetrag") + (
        f", Selbstbeteiligung {item.deductible} {currency}" if item.deductible else "")


def _regrouped(whole, parts, others, currency, text):
    """Leistungen, die in der anderen Version aufgeteilt sind. Sie entfallen nicht und sind nicht neu."""
    result = []
    for key, item in whole.items():
        split = [part for part in parts.values() if part.part_of == key]
        if split and key not in parts:
            result.append(text.format(whole=f"{item.title}, {_limit(item, currency)}", parts=", ".join(f"{part.title} ({_limit(part, currency)})" for part in split)))
            others |= {key, *(part.id for part in split)}
    return result


def differences(source, target):
    """Leistungsunterschiede als Texte. Leer bei gleichem Umfang."""
    currency = target.premium_model.currency
    old, new = ({item.id: item for item in version.contents} for version in (source, target))
    seen = set()
    result = _regrouped(old, new, seen, currency, "{whole}: künftig aufgeteilt in {parts}")
    result += _regrouped(new, old, seen, currency, "{whole}: bisher aufgeteilt in {parts}")
    result += [f"Neu: {item.title}, {_limit(item, currency)}" for key, item in new.items() if key not in old and key not in seen]
    result += [f"Entfällt: {item.title}, {_limit(item, currency)}" for key, item in old.items() if key not in new and key not in seen]
    for key in old.keys() & new.keys():
        before, after = old[key], new[key]
        if (before.limit, before.deductible) != (after.limit, after.deductible):
            result.append(f"{after.title}: {_limit(after, currency)} statt {_limit(before, currency)}")
        if (before.title, before.description) != (after.title, after.description):
            result.append(f"{after.title}: {after.description.rstrip('.')}, bisher: {before.description}")
    return sorted(result)

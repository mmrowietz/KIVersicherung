"""Erfundener Kontoauszug zum Ausprobieren: python3 -m backend.jobs.bank_sample DATEI

Der Auszug bezahlt bis zu drei offene Rechnungen des lokalen Bestands und enthält dazu einen unklaren Eingang und eine Gebühr der Bank.
Es besteht keine Verbindung zu einer Bank.
"""
import argparse
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from uuid import uuid4
from xml.sax.saxutils import escape

from ..database import clock
from ..database.store import open_store
from ..modules.bank import journal, statement_file
from ..modules.billing import payments
from ..modules.customers import identity

PAYERS = ("DE93999999990000000001", "DE66999999990000000002", "DE39999999990000000003")  # Erfundene Konten, die Bankleitzahl ist nicht vergeben
STRANGER = "DE12999999990000000004"  # Gehört zu keinem Kunden
_HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"><BkToCstmrStmt>'


def _tag(name, value, attributes=""):
    return f"<{name}{attributes}>{escape(str(value))}</{name}>"


def _amount(value):
    return _tag("Amt", value, ' Ccy="EUR"')


def _side(value):
    return _tag("CdtDbtInd", "CRDT" if value >= 0 else "DBIT")


def _balance(code, value, day):
    return f"<Bal><Tp><CdOrPrtry>{_tag('Cd', code)}</CdOrPrtry></Tp>{_amount(abs(value))}{_side(value)}<Dt>{_tag('Dt', day)}</Dt></Bal>"


def _entry(item, day):
    amount, other = Decimal(item["amount"]), "Dbtr" if Decimal(item["amount"]) > 0 else "Cdtr"
    optional = lambda key, text: text.format(escape(item[key])) if item.get(key) else ""  # noqa: E731
    return (f"<Ntry>{_amount(abs(amount))}{_side(amount)}<Sts><Cd>BOOK</Cd></Sts><BookgDt>{_tag('Dt', item.get('booked_on', day))}</BookgDt><ValDt>{_tag('Dt', item.get('valued_on', day))}</ValDt>"
            f"{_tag('AcctSvcrRef', item.get('bank_reference') or uuid4().hex)}<NtryDtls><TxDtls><Refs>{optional('end_to_end', '<EndToEndId>{}</EndToEndId>')}{optional('mandate', '<MndtId>{}</MndtId>')}</Refs>"
            f"<RltdPties>{optional('name', f'<{other}><Pty><Nm>{{}}</Nm></Pty></{other}>')}{optional('iban', f'<{other}Acct><Id><IBAN>{{}}</IBAN></Id></{other}Acct>')}</RltdPties>"
            f"<RmtInf>{optional('purpose', '<Ustrd>{}</Ustrd>')}</RmtInf>{optional('return_code', '<RtrInf><Rsn><Cd>{}</Cd></Rsn></RtrInf>')}</TxDtls></NtryDtls></Ntry>")


def statement(items, day, opening="0.00", reference=None, account=statement_file.ACCOUNT, opened_on=None, closing_balance=None):
    """Auszug als Datei. Ein negativer Betrag ist eine Abbuchung, ohne ``closing_balance`` ergibt sich der Endsaldo aus den Umsätzen."""
    opening = Decimal(opening)
    end = Decimal(closing_balance) if closing_balance is not None else opening + sum(Decimal(item["amount"]) for item in items)
    return (f"{_HEAD}<Stmt>{_tag('Id', reference or 'AUSZUG-' + uuid4().hex[:8])}<Acct><Id>{_tag('IBAN', account)}</Id></Acct>{_balance('OPBD', opening, opened_on or day)}{_balance('CLBD', end, day)}"
            f"{''.join(_entry(item, day) for item in items)}</Stmt></BkToCstmrStmt></Document>").encode()


def sample(path=None):
    """Umsätze, die zum lokalen Bestand passen. Gelesen wird nur."""
    today, items = clock.today(), []
    with closing(open_store(path)) as db:
        for row in db.execute("SELECT number, policy_id, customer_id FROM invoices WHERE CAST(amount AS REAL) > 0 ORDER BY recorded_at DESC LIMIT 50").fetchall():
            account = payments.account(db, row["policy_id"], today, identity.canonical(db, row["customer_id"]))
            found = next((Decimal(invoice["open"]) for invoice in account["invoices"] if invoice["number"] == row["number"]), Decimal(0))
            if found > 0 and len(items) < len(PAYERS):
                items.append({"amount": str(found), "name": "Erfundener Zahler", "iban": PAYERS[len(items)], "purpose": f"Beitrag {row['number']}"})
        last = journal.statements(db, 1)
    items += [{"amount": "12.34", "name": "Unbekannte Person", "iban": STRANGER, "purpose": "Danke"}, {"amount": "-3.90", "name": "Demobank", "purpose": "Entgelt für das Konto"}]
    return statement(items, today, last[0]["closing"] if last else "1000.00")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="Zieldatei, sie darf noch nicht bestehen")
    target = parser.parse_args().file
    with target.open("xb") as output:
        output.write(sample())
    print(f"Erfundener Kontoauszug geschrieben: {target}")

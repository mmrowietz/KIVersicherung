"""Versicherungsteuer je Sparte. Eine Satzänderung ist ein weiterer Eintrag, bestehende bleiben unverändert."""
from datetime import date
from decimal import Decimal as D

from .insurance_tax import LineTax, TaxRate

PRIVATE_LIABILITY_TAX = LineTax("privathaftpflicht", "phv-steuer-v1", (TaxRate(date(2007, 1, 1), D("19")),))

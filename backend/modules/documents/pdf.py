"""Setzt ein gespeichertes Textdokument als PDF. Der Text bleibt das Original, die Datei wird nicht gespeichert."""
import hashlib
from datetime import datetime
from pathlib import Path

from ...database.clock import business_day

FONT = Path(__file__).parent / "fonts" / "DejaVuSans.ttf"
MARGIN = 20  # Millimeter


class PdfUnavailable(Exception):
    """Für dieses Dokument lässt sich derzeit kein PDF erzeugen."""


def file_name(document):
    return f"{document['kind'].replace('_', '-')}-{business_day(document['recorded_at'])}-{document['id'][:8]}.pdf"


def render(document):
    if hashlib.sha256(document["content"].encode()).hexdigest() != document["sha256"]:
        raise PdfUnavailable("Das Dokument passt nicht zu seiner Prüfsumme und wird nicht ausgegeben.")
    try:
        from fpdf import FPDF  # Optional, damit die App auch ohne das Paket läuft.
    except ImportError:
        raise PdfUnavailable("PDF-Dateien stehen derzeit nicht zur Verfügung. Auf dem Server fehlt das Paket fpdf2.") from None

    class Page(FPDF):
        def footer(self):
            self.set_y(-15)
            self.set_font("DejaVu", size=6.5)
            self.cell(0, 4, f"Prüfsumme des Textes (SHA-256): {document['sha256']}")
            self.set_x(MARGIN)
            self.cell(0, 4, f"Seite {self.page_no()} von {{nb}}", align="R")

    pdf = Page(format="A4")
    pdf.add_font("DejaVu", fname=str(FONT))
    pdf.set_margins(MARGIN, MARGIN)
    pdf.set_auto_page_break(True, margin=MARGIN)
    pdf.set_title(document["title"])
    pdf.set_lang("de-DE")
    pdf.set_subject(f"Dokument {document['id']}")
    pdf.set_creation_date(datetime.fromisoformat(document["recorded_at"]))  # Gleiche Eingabe, gleiche Datei
    pdf.add_page()
    title, *lines = document["content"].rstrip("\n").split("\n")
    pdf.set_font("DejaVu", size=13)
    pdf.multi_cell(0, 7, title, align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("DejaVu", size=10)
    for line in lines:
        if line:
            pdf.multi_cell(0, 5.5, line, align="L", new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.ln(5.5)
    return bytes(pdf.output())

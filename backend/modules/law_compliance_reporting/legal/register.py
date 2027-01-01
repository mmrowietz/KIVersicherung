"""Quellenregister: Anbieter, Stufen der Verbindlichkeit und beobachtete Rechtsakte.

Die Stufen ordnen eine Quelle nach ihrer Art ein. Sie sind ein Vorschlag und noch nicht juristisch bestätigt.
"""
import re
from dataclasses import dataclass

VERSION = "rechtsquellen-v6"

BINDING = {
    "direct": ("Unmittelbar geltend", "Gesetz, Rechtsverordnung oder EU-Verordnung. Enthält Anforderungen."),
    "transposition": ("Umzusetzen", "EU-Richtlinie. Sie richtet sich an den Staat. Maßgeblich ist das deutsche Umsetzungsgesetz, "
                                    "die Richtlinie hilft bei der Auslegung."),
    "comply_or_explain": ("Einhalten oder begründen", "Leitlinie oder Empfehlung nach Art. 16 der Verordnung (EU) Nr. 1094/2010. Aufsicht und Unternehmen sollen "
                                                      "alle Anstrengungen unternehmen, ihr nachzukommen."),
    "practice": ("Verwaltungspraxis", "Zeigt, wie die Aufsicht das Recht anwendet. Gerichte können anders entscheiden."),
    "guidance": ("Orientierung", "Hinweis der Aufsicht ohne eigene Anforderung."),
}


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    publisher: str
    url: str
    coverage: str
    terms: str
    gaps: str


@dataclass(frozen=True)
class Act:
    id: str
    source: str
    reference: str  # Kürzel beim Anbieter, bei der EU die Kennung der konsolidierten Fassung ohne Datum
    abbreviation: str
    name: str
    binding: str
    note: str = ""
    sections: tuple[tuple[int, int], ...] = ()  # Nur diese Paragraphen, leer: alle
    cited_as: str = ""  # Regulärer Ausdruck für Namen im Text von Entscheidungen
    catalogue: str = ""  # Abkürzung in den Normangaben der deutschen Gerichte
    cited_abroad: str = ""  # Wie ``cited_as`` für englische und französische Texte
    annexes: bool = True  # Anhänge von EU-Rechtsakten. Namenslisten gehören nicht in den Bestand
    since: str = ""  # Beginn der heutigen Zählung. Ältere Entscheidungen meinen ein Vorgängergesetz
    original_from: str = ""  # Inkrafttreten der Fassung im Amtsblatt. Sie gilt, solange es keine konsolidierte gibt

    def __post_init__(self):
        if not re.fullmatch(r"[a-z0-9-]+", self.id) or self.source not in SOURCES or self.binding not in BINDING:
            raise ValueError("Ungültiger Eintrag im Quellenregister.")
        if any(first > last for first, last in self.sections):
            raise ValueError("Ungültiger Bereich von Paragraphen.")

    @property
    def jurisdiction(self):
        return "EU" if self.source == "eu" else "DE"

    @property
    def base_celex(self):
        """Kennung des ursprünglichen EU-Rechtsakts, auf den Entscheidungen verweisen."""
        return "3" + self.reference[1:]

    @property
    def public_url(self):
        if self.source == "eu":
            return "https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:" + (self.base_celex if self.original_from else self.reference)
        return f"https://www.gesetze-im-internet.de/{self.reference}/"


SOURCES = {item.id: item for item in (
    Source("gii", "Gesetze im Internet", "Bundesministerium der Justiz und Bundesamt für Justiz", "https://www.gesetze-im-internet.de/",
           "Geltendes Bundesrecht in konsolidierter Fassung",
           "Gesetzestexte sind nach § 5 UrhG nicht geschützt. Maßgeblich ist das Bundesgesetzblatt.",
           "Nur die geltende Fassung. Frühere Fassungen sind erst ab dem ersten Abruf belegt."),
    Source("eu", "Amt für Veröffentlichungen der EU", "Europäische Union", "https://eur-lex.europa.eu/",
           "Konsolidierte EU-Rechtsakte auf Deutsch, auch bereits beschlossene künftige Fassungen, sonst die Fassung des Amtsblatts",
           "Weiterverwendung nach Beschluss 2011/833/EU erlaubt. Konsolidierte Texte haben keine Rechtswirkung. Maßgeblich ist das Amtsblatt der EU.",
           "Ohne Erwägungsgründe. Das Datum der Fassung ist nicht immer der Tag, ab dem eine Vorschrift anzuwenden ist. "
           "Zu manchen Entscheidungen gibt es keinen deutschen Text."),
    Source("ris", "Rechtsinformationen des Bundes", "Bundesministerium der Justiz und für Verbraucherschutz", "https://testphase.rechtsinformationen.bund.de/",
           "Entscheidungen der Bundesgerichte, ausgewählt nach Suchbegriffen",
           "Entscheidungen und amtliche Leitsätze sind nach § 5 UrhG nicht geschützt. Der Dienst ist im Testbetrieb, seine Lizenz wird bis 2028 festgelegt.",
           "Der Bestand ist unvollständig. Oberlandes- und Landgerichte fehlen."),
    Source("nrw", "Justiz Nordrhein-Westfalen", "Ministerium der Justiz des Landes Nordrhein-Westfalen", "https://nrwesuche.justiz.nrw.de/",
           "Entscheidungen der Oberlandes- und Landgerichte in Nordrhein-Westfalen ab 2016, ausgewählt nach Suchbegriffen",
           "Abruf und jede Art der Nutzung sind nach Angabe des Anbieters kostenfrei. Entscheidungen und amtliche Leitsätze sind nach § 5 UrhG nicht geschützt.",
           "Nur Entscheidungen, die die Gerichte veröffentlichen, und nur aus Nordrhein-Westfalen. Berichtigungen im Text zeigt die Quelle nicht an."),
    Source("bafin", "BaFin", "Bundesanstalt für Finanzdienstleistungsaufsicht", "https://www.bafin.de/",
           "Rundschreiben, Auslegungsentscheidungen, Merkblätter, Aufsichtsmitteilungen und Konsultationen zur Versicherungsaufsicht und die Übernahmetabelle für Leitlinien",
           "Speichern, Weitergabe und Wiedergabe mit Quellenangabe erlaubt. Amtliche Werke dürfen nicht verändert werden (§ 5 Abs. 2, § 62 UrhG). Inhalte Dritter sind ausgenommen.",
           "Erfasst ist, was die Themenseiten verlinken. Ob ein Dokument noch gilt, ist nur erkennbar, wenn die Quelle es nennt. Der Text aus einer PDF kann in der Gliederung abweichen."),
    Source("eiopa", "EIOPA", "European Insurance and Occupational Pensions Authority", "https://www.eiopa.europa.eu/",
           "Leitlinien, Empfehlungen, Stellungnahmen und Konsultationen, amtlich auf Deutsch, soweit vorhanden, sonst auf Englisch",
           "Wiedergabe mit Quellenangabe erlaubt. Inhalte Dritter sind ausgenommen.",
           "Fragen und Antworten (Q&A) fehlen. Der Anbieter begrenzt automatische Abrufe stark, der Bestand wächst daher über mehrere Läufe."),
    Source("dsk", "Datenschutzkonferenz", "Konferenz der unabhängigen Datenschutzaufsichtsbehörden des Bundes und der Länder", "https://www.datenschutzkonferenz-online.de/",
           "Beschlüsse, Orientierungshilfen, Kurzpapiere und Anwendungshinweise ab 2017",
           "Amtliche Veröffentlichungen. Nutzungsbedingungen nennt die Seite nicht, übernommen wird mit Quellenangabe und ohne Änderung.",
           "Entschließungen, Protokolle und Papiere einzelner Landesbehörden fehlen. Manche Dokumente nennen nur den Monat."),
    Source("edsa", "EDSA", "Europäischer Datenschutzausschuss", "https://www.edpb.europa.eu/",
           "Leitlinien, Empfehlungen und allgemeine Stellungnahmen, amtlich auf Deutsch, soweit vorhanden, sonst auf Englisch",
           "Weiterverwendung mit Quellenangabe erlaubt, der Sinn darf nicht verändert werden.",
           "Verbindliche Beschlüsse zu einzelnen Verfahren, Stellungnahmen zu Entwürfen nationaler Behörden, Erklärungen und Schreiben fehlen."),
)}

# Suchbegriff und Gericht, leer: alle Bundesgerichte. Die Suche begrenzt den Bestand, die Zuordnung zu Normen prüft jeden Text selbst.
DECISION_SEARCHES = (
    ("VVG", "BGH"), ("VVG", "BVerfG"), ("VVG-InfoV", "BGH"), ("VersVermV", ""), ("VersStG", ""), ("Versicherungsaufsichtsgesetz", "BGH"),
    ("Solvabilität II", "BGH"), ("Haftpflichtversicherung", "BGH"),
    # Datenschutz und KI betreffen jeden Betrieb, daher alle Bundesgerichte.
    ("DSGVO", ""), ("DS-GVO", ""), ("Datenschutz-Grundverordnung", ""), ("BDSG", ""), ("Bundesdatenschutzgesetz", ""), ("TDDDG", ""), ("TTDSG", ""), ("2002/58", ""),
    ("KI-Verordnung", ""), ("KI-VO", ""), ("2024/1689", ""), ("KI-MIG", ""),
    # Ohne das Bundespatentgericht: Dort geht es um Patente und Marken. Die Suche findet auch gebeugte Formen.
    *(("künstliche Intelligenz", court) for court in ("BGH", "BVerfG", "BAG", "BVerwG", "BFH", "BSG")),
)

# Suchbegriffe und Gerichtsarten bei der Justiz in Nordrhein-Westfalen
STATE_SEARCHES = tuple((term, court) for court in ("Oberlandesgericht", "Landgericht") for term in (
    "VVG", "Versicherungsvertragsgesetz", "Versicherungsaufsichtsgesetz", "VersVermV", "DSGVO", "DS-GVO", "Datenschutz-Grundverordnung", "KI-VO", "KI-Verordnung"))
STATE_SINCE = 2016  # Ältere Entscheidungen betreffen oft überholtes Recht. Der Beginn begrenzt den ersten Abruf.

DECISION_SOURCES = ("ris", "eu", "nrw")
POSITION_SOURCES = ("bafin", "eiopa", "dsk", "edsa")

ACTS = {item.id: item for item in (
    Act("vvg", "gii", "vvg_2008", "VVG", "Versicherungsvertragsgesetz", "direct",
        cited_as="VVG|Versicherungsvertragsgesetz(?:es)?", catalogue="VVG", since="2008-01-01"),
    Act("vvg-infov", "gii", "vvg-infov", "VVG-InfoV", "VVG-Informationspflichtenverordnung", "direct",
        cited_as="VVG-InfoV|VVG-Informationspflichtenverordnung", catalogue="VVG-InfoV", since="2008-01-01"),
    Act("vag", "gii", "vag_2016", "VAG", "Versicherungsaufsichtsgesetz", "direct",
        cited_as="VAG|Versicherungsaufsichtsgesetz(?:es)?", catalogue="VAG", since="2016-01-01"),
    Act("deckrv", "gii", "deckrv_2016", "DeckRV", "Deckungsrückstellungsverordnung", "direct",
        "Höchstzinssatz und Rechnungsgrundlagen für Deckungsrückstellungen, bei der Haftpflicht für Renten.",
        cited_as="DeckRV|Deckungsrückstellungsverordnung", catalogue="DeckRV", since="2016-07-01"),
    Act("rechversv", "gii", "rechversv", "RechVersV", "Versicherungsunternehmens-Rechnungslegungsverordnung", "direct",
        "Rechnungslegung von Versicherungsunternehmen, darunter versicherungstechnische Rückstellungen.",
        cited_as="RechVersV|Versicherungsunternehmens-Rechnungslegungsverordnung", catalogue="RechVersV"),
    Act("versvermv", "gii", "versvermv_2018", "VersVermV", "Versicherungsvermittlungsverordnung", "direct",
        cited_as="VersVermV|Versicherungsvermittlungsverordnung", catalogue="VersVermV", since="2018-12-20"),
    Act("versstg", "gii", "versstg", "VersStG", "Versicherungsteuergesetz", "direct",
        cited_as="VersStG|Versicherungsteuergesetz(?:es)?", catalogue="VersStG"),
    Act("bdsg", "gii", "bdsg_2018", "BDSG", "Bundesdatenschutzgesetz", "direct",
        cited_as="BDSG|Bundesdatenschutzgesetz(?:es)?", catalogue="BDSG", since="2018-05-25"),
    Act("tdddg", "gii", "ttdsg", "TDDDG", "Telekommunikation-Digitale-Dienste-Datenschutz-Gesetz", "direct",
        "Bis Mai 2024 TTDSG. Regelt unter anderem Cookies und Zugriffe auf Endgeräte (§ 25).",
        cited_as="TDDDG|TTDSG|Telekommunikation-(?:Digitale-Dienste|Telemedien)-Datenschutz-Gesetz(?:es)?", catalogue="TDDDG", since="2021-12-01"),
    Act("ki-mig", "gii", "ki-mig", "KI-MIG", "KI-Marktüberwachungs- und Innovationsförderungsgesetz", "direct",
        "Deutsches Gesetz zur Durchführung der KI-Verordnung.",
        cited_as="KI-MIG|KI-Marktüberwachungs- und Innovationsförderungsgesetz(?:es)?", catalogue="KI-MIG", since="2026-07-29"),
    Act("bgb", "gii", "bgb", "BGB", "Bürgerliches Gesetzbuch", "direct",
        "Auszug: Rechtsgeschäfte und Fristen (§§ 104 bis 218), Schuldrecht (§§ 241 bis 432), unerlaubte Handlungen (§§ 823 bis 853), "
        "Erbfolge und Annahme der Erbschaft (§§ 1922 bis 1966), Erbengemeinschaft (§§ 2032 bis 2063), Erbschein (§§ 2353 bis 2370).",
        ((104, 218), (241, 432), (823, 853), (1922, 1966), (2032, 2063), (2353, 2370)), cited_as="BGB|Bürgerlichen Gesetzbuch(?:e?s)?", catalogue="BGB", since="2002-01-01"),
    Act("zpo", "gii", "zpo", "ZPO", "Zivilprozessordnung", "direct",
        "Auszug: Gerichtsstand (§§ 12 bis 40), Kosten (§§ 91 bis 107), Zustellung, Termine und Fristen (§§ 166 bis 238), Klage bis Säumnis (§§ 253 bis 347), "
        "Rechtsmittel (§§ 511 bis 577), Mahnverfahren (§§ 688 bis 703), Vollstreckbarkeit (§§ 704 bis 720).",
        ((12, 40), (91, 107), (166, 238), (253, 347), (511, 577), (688, 703), (704, 720)), cited_as="ZPO|Zivilprozessordnung", catalogue="ZPO", since="2002-01-01"),
    Act("vsbg", "gii", "vsbg", "VSBG", "Verbraucherstreitbeilegungsgesetz", "direct",
        cited_as="VSBG|Verbraucherstreitbeilegungsgesetz(?:es)?", catalogue="VSBG", since="2016-04-01"),
    # Für die Gutachten zur Automatisierung, siehe docs/recht/automatisierungsgutachten.md
    Act("hgb", "gii", "hgb", "HGB", "Handelsgesetzbuch", "direct",
        "Auszug: Handelsbücher, Jahresabschluss und Aufbewahrung (§§ 238 bis 342), darunter die Vorschriften für Versicherungsunternehmen (§§ 341 bis 341p).",
        ((238, 342),), cited_as="HGB|Handelsgesetzbuch(?:e?s)?", catalogue="HGB"),
    Act("ao", "gii", "ao_1977", "AO", "Abgabenordnung", "direct",
        "Auszug: Vertretung und Haftung (§§ 33 bis 36, 69 bis 71), Verfahren (§§ 78 bis 133), Buchführung, Aufbewahrung und Steuererklärung (§§ 140 bis 168), Außenprüfung (§§ 193 bis 207).",
        ((33, 36), (69, 71), (78, 133), (140, 168), (193, 207)), cited_as="AO|Abgabenordnung", catalogue="AO", since="1977-01-01"),
    Act("aktg", "gii", "aktg", "AktG", "Aktiengesetz", "direct",
        "Auszug: Vorstand (§§ 76 bis 94) und Aufsichtsrat (§§ 95 bis 116).",
        ((76, 116),), cited_as="AktG|Aktiengesetz(?:es)?", catalogue="AktG", since="1966-01-01"),
    Act("gwg", "gii", "gwg_2017", "GwG", "Geldwäschegesetz", "direct",
        cited_as="GwG|Geldwäschegesetz(?:es)?", catalogue="GwG", since="2017-06-26"),
    Act("awg", "gii", "awg_2013", "AWG", "Außenwirtschaftsgesetz", "direct",
        "Regelt unter anderem die Folgen von Verstößen gegen EU-Sanktionen.",
        cited_as="AWG|Außenwirtschaftsgesetz(?:es)?", catalogue="AWG", since="2013-09-01"),
    Act("uwg", "gii", "uwg_2004", "UWG", "Gesetz gegen den unlauteren Wettbewerb", "direct",
        cited_as="UWG|Gesetz(?:es)? gegen den unlauteren Wettbewerb", catalogue="UWG", since="2004-07-08"),
    Act("agg", "gii", "agg", "AGG", "Allgemeines Gleichbehandlungsgesetz", "direct",
        "Regelt unter anderem, wann Versicherer nach Merkmalen wie Alter unterscheiden dürfen (§ 20).",
        cited_as="AGG|Allgemeinen? Gleichbehandlungsgesetz(?:es)?", catalogue="AGG", since="2006-08-18"),
    Act("hinschg", "gii", "hinschg", "HinSchG", "Hinweisgeberschutzgesetz", "direct",
        cited_as="HinSchG|Hinweisgeberschutzgesetz(?:es)?", catalogue="HinSchG", since="2023-07-02"),
    Act("bfsg", "gii", "bfsg", "BFSG", "Barrierefreiheitsstärkungsgesetz", "direct",
        cited_as="BFSG|Barrierefreiheitsstärkungsgesetz(?:es)?", catalogue="BFSG", since="2025-06-28"),
    Act("gewo", "gii", "gewo", "GewO", "Gewerbeordnung", "direct",
        "Auszug: Vermittlerregister (§§ 11 bis 11d) und erlaubnispflichtige Gewerbe, darunter Versicherungsvermittler (§ 34d).",
        ((11, 11), (34, 34)), cited_as="GewO|Gewerbeordnung", catalogue="GewO"),
    Act("solvency-2", "eu", "02009L0138", "Solvency II", "Richtlinie 2009/138/EG", "transposition",
        cited_as=r"Richtlinie 2009/138(?:/EG)?|Solvabilität[- ]II(?:-Richtlinie)?|Solvency[- ]II-Richtlinie", catalogue="EGRL 138/2009",
        cited_abroad=r"(?:Framework )?[Dd]irective 2009/138(?:/E[CG])?|Solvency II(?: Framework)? Directive|directive Solvabilité II"),
    Act("solvency-2-dvo", "eu", "02015R0035", "Solvency II DVO", "Delegierte Verordnung (EU) 2015/35", "direct",
        cited_as=r"(?:Delegierten )?(?:Verordnung|DVO) (?:\(EU\) )?(?:Nr\. )?2015/35", catalogue="EUV 2015/35",
        cited_abroad=r"(?:Commission )?(?:Delegated|Implementing) Regulation (?:\(EU\) )?(?:No )?2015/35|règlement délégué (?:\(UE\) )?2015/35"),
    Act("idd", "eu", "02016L0097", "IDD", "Richtlinie (EU) 2016/97 über Versicherungsvertrieb", "transposition",
        cited_as=r"Richtlinie (?:\(EU\) )?2016/97|IDD", catalogue="EURL 2016/97",
        cited_abroad=r"[Dd]irective (?:\((?:EU|UE)\) )?2016/97|IDD|Insurance Distribution Directive"),
    Act("klauselrichtlinie", "eu", "01993L0013", "Klauselrichtlinie", "Richtlinie 93/13/EWG über missbräuchliche Klauseln", "transposition",
        cited_as=r"(?:Klausel-?)?[Rr]ichtlinie 93/13(?:/EWG)?|Klausel-?[Rr]ichtlinie", catalogue="EWGRL 13/93",
        cited_abroad=r"(?:Council )?[Dd]irective 93/13(?:/(?:EEC|CEE))?"),
    Act("dsgvo", "eu", "02016R0679", "DSGVO", "Verordnung (EU) 2016/679", "direct",
        cited_as=r"DS-?GVO|Datenschutz-?[Gg]rundverordnung|Verordnung (?:\(EU\) )?(?:Nr\. )?2016/679", catalogue="EUV 2016/679",
        cited_abroad=r"GDPR|RGPD|[Rr](?:egulation|èglement) (?:\((?:EU|UE)\) )?2016/679"),
    Act("eprivacy", "eu", "02002L0058", "ePrivacy-Richtlinie", "Richtlinie 2002/58/EG über den Datenschutz in der elektronischen Kommunikation", "transposition",
        "In Deutschland vor allem durch das TDDDG umgesetzt.",
        cited_as=r"(?:Datenschutz)?[Rr]ichtlinie 2002/58(?:/EG)?|e-?Privacy-?(?:Richtlinie|RL)|Datenschutzrichtlinie für elektronische Kommunikation", catalogue="EGRL 58/2002",
        cited_abroad=r"[Dd]irective 2002/58(?:/(?:EC|CE))?|e-?Privacy Directive|Directive on privacy and electronic communications"),
    Act("dora", "eu", "02022R2554", "DORA", "Verordnung (EU) 2022/2554 über digitale operationale Resilienz", "direct",
        "Anzuwenden ab dem 17. Januar 2025, siehe Artikel 64.", cited_as=r"DORA|Verordnung (?:\(EU\) )?2022/2554", catalogue="EUV 2022/2554",
        cited_abroad=r"DORA|[Rr](?:egulation|èglement) (?:\((?:EU|UE)\) )?2022/2554"),
    Act("dora-einstufung", "eu", "02024R1772", "Delegierte Verordnung (EU) 2024/1772", "Delegierte Verordnung (EU) 2024/1772 über die Einstufung von IKT-Vorfällen", "direct",
        "Ergänzt Artikel 18 DORA um Merkmale und Schwellen. Bisher nicht geändert, daher die Fassung des Amtsblatts.",
        cited_as=r"(?:Delegierte[nr]? )?Verordnung (?:\(EU\) )?2024/1772", catalogue="EUV 2024/1772",
        cited_abroad=r"[Rr](?:egulation|èglement délégué) (?:\((?:EU|UE)\) )?2024/1772", original_from="2024-07-15"),
    Act("dora-meldungen", "eu", "02025R0301", "Delegierte Verordnung (EU) 2025/301", "Delegierte Verordnung (EU) 2025/301 über Inhalt und Fristen der Meldung von IKT-Vorfällen", "direct",
        "Ergänzt Artikel 20 DORA. Bisher nicht geändert, daher die Fassung des Amtsblatts.", cited_as=r"(?:Delegierte[nr]? )?Verordnung (?:\(EU\) )?2025/301", catalogue="EUV 2025/301",
        cited_abroad=r"[Rr](?:egulation|èglement délégué) (?:\((?:EU|UE)\) )?2025/301", original_from="2025-03-12"),
    Act("sanktionen-terror", "eu", "02001R2580", "Verordnung (EG) Nr. 2580/2001", "Verordnung (EG) Nr. 2580/2001 über Finanzsanktionen zur Bekämpfung des Terrorismus", "direct",
        "Ohne Anhänge. Betroffene Personen stehen in eigenen Durchführungsakten.", cited_as=r"(?:Verordnung|VO) (?:\(EG\) )?(?:Nr\. )?2580/2001", catalogue="EGV 2580/2001",
        cited_abroad=r"[Rr](?:egulation|èglement) (?:\((?:EC|CE)\) )?(?:[Nn][o°] ?)?2580/2001", annexes=False),
    Act("sanktionen-ukraine", "eu", "02014R0269", "Verordnung (EU) Nr. 269/2014", "Verordnung (EU) Nr. 269/2014 über Finanzsanktionen wegen der Ukraine", "direct",
        "Ohne Anhänge, damit keine Listen betroffener Personen in den Bestand kommen.", cited_as=r"(?:Verordnung|VO) (?:\(EU\) )?(?:Nr\. )?269/2014", catalogue="EUV 269/2014",
        cited_abroad=r"[Rr](?:egulation|èglement) (?:\((?:EU|UE)\) )?(?:[Nn][o°] ?)?269/2014", annexes=False),
    Act("ki-verordnung", "eu", "02024R1689", "KI-Verordnung", "Verordnung (EU) 2024/1689", "direct",
        "Vorschriften gelten gestaffelt, siehe Artikel 113.", cited_as=r"KI-(?:VO|Verordnung)|Verordnung (?:\(EU\) )?2024/1689", catalogue="EUV 2024/1689",
        cited_abroad=r"(?:the )?AI Act|[Rr](?:egulation|èglement) (?:\((?:EU|UE)\) )?2024/1689"),
)}


class UnknownAct(ValueError):
    pass


def act(act_id):
    if act_id not in ACTS:
        raise UnknownAct("Rechtsakt ist nicht im Quellenregister.")
    return ACTS[act_id]

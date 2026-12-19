# KIVersicherung

Erste lokale Webapp für die Übersicht der Versicherungs-Module.

## Starten

Voraussetzung ist Python 3.10 oder neuer. Es werden keine zusätzlichen Python-Pakete benötigt.

```bash
python3 -m backend
```

Danach die angezeigte lokale Adresse im Browser öffnen (standardmäßig <http://127.0.0.1:8000>). Mit `PORT=8080 python3 -m backend` lässt sich ein anderer Port verwenden.

## Projektstruktur

```text
webapp/                 Statische Weboberfläche
  index.html
  styles.css
  app.js
  navigation.mjs        Navigation und Filterlogik
backend/                Lokaler Webserver und API
  api/                  HTTP-Routen
  modules/              Modulkatalog und fachliche Modulbereiche
```

Die Weboberfläche bezieht den Modulkatalog aus `GET /api/modules`. Die Modulordner enthalten zunächst ihre fachlichen Zuständigkeiten; dort kann die jeweilige Backend-Logik schrittweise ergänzt werden.

Die Fensterstruktur und ihre Akzeptanzkriterien sind in [docs/webapp-navigation.md](docs/webapp-navigation.md) beschrieben. Die Tests der Navigation lassen sich mit `node --test tests/navigation.test.mjs` ausführen.

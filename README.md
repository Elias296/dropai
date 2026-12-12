# DropAI – KI-Leitstand für Dropshipping

DropAI ist ein selbst gehostetes System aus zehn Agenten, einem Dashboard und einem eigenen Shop. Es recherchiert Produkte, baut Shops, erstellt Marketing-Inhalte, betreut Bestellungen und Support und rechnet den echten Gewinn aus.

Grundsätze:

- **Simulation zuerst.** Nach der Installation läuft alles im Simulationsmodus: Es gibt keine echten Bestellungen, Zahlungen, E-Mails oder Beiträge. Simulierte Daten sind im Dashboard schraffiert und mit „Simulation“ markiert.
- **Nichts Verbindliches ohne dich.** Jede Aktion nach außen landet als Freigabe-Anfrage im Dashboard: Lieferantenbestellungen, Erstattungen, Lieferantenwechsel, Veröffentlichungen, E-Mails und Preisänderungen. Bestellungen, Zahlungen, Lieferantenwechsel, Preisänderungen sowie das Veröffentlichen von Shops und Beiträgen brauchen **immer** deine Freigabe, auch im Autopilot.
- **Keine erfundenen Zahlen.** Fehlen Daten, steht dort „keine Daten“. Bewertungen im Shop stammen nur aus verifizierten Käufen.
- **Not-Aus.** Ein Klick stoppt alle Automatisierungen und blockiert offene Aktionen.
- **Kostenlos lauffähig.** Lokale KI über Ollama, SQLite, FFmpeg. Bezahlte Dienste sind optional.

> **Rechtlicher Hinweis:** DropAI ersetzt keine Rechts- oder Steuerberatung. Die Rechtstext-Entwürfe sind Platzhalter mit Lücken. Lass sie prüfen, bevor ein Shop öffentlich wird. Siehe [Rechtliche Checkliste](#rechtliche-checkliste).

---

## Inhalt

1. [Was funktioniert – ehrlicher Status](#was-funktioniert--ehrlicher-status)
2. [Voraussetzungen](#voraussetzungen)
3. [Installation unter Windows](#installation-unter-windows)
4. [Installation unter macOS / Linux](#installation-unter-macos--linux)
5. [Erster Start in der Simulation](#erster-start-in-der-simulation)
6. [Lokale KI mit Ollama (optional)](#lokale-ki-mit-ollama-optional)
7. [Integrationen einrichten](#integrationen-einrichten)
8. [Modi, Freigaben und Not-Aus](#modi-freigaben-und-not-aus)
9. [Rechtliche Checkliste](#rechtliche-checkliste)
10. [Live gehen](#live-gehen)
11. [Webhooks und öffentliche Adresse](#webhooks-und-öffentliche-adresse)
12. [Sicherheit und Datenschutz](#sicherheit-und-datenschutz)
13. [Docker (ungetestet)](#docker-ungetestet)
14. [n8n-Workflows (optional)](#n8n-workflows-optional)
15. [Kosten](#kosten)
16. [Tests und Entwicklung](#tests-und-entwicklung)
17. [Projektstruktur](#projektstruktur)
18. [Bekannte Grenzen](#bekannte-grenzen)

---

## Was funktioniert – ehrlicher Status

### Kernfunktionen (lokal, getestet)

| Bereich | Status |
|---|---|
| Dashboard, alle 12 Bereiche | ✅ funktioniert, im Browser geprüft |
| Freigabe-System, Modi, Not-Aus | ✅ funktioniert, automatisiert getestet |
| Produktbewertung (11 Kriterien, Score 0–100, Begründung) | ✅ funktioniert; Kriterien ohne Daten werden nicht geschätzt |
| Ausschluss gefährlicher, gefälschter und unzulässiger Produkte | ✅ Regelprüfung (Waffen, Medikamente, Markenfälschungen, Spionagetechnik u. a.) plus Hinweise zu Pflichten (CE, GPSR, ElektroG, Batterien) |
| Eigener Shop (Startseite, Produktseiten, Warenkorb, Checkout, FAQ, Rechtsseiten, Sendungsverfolgung, Bewertungen) | ✅ funktioniert, mobil optimiert |
| Marke, Logo, Farbpalette mit WCAG-Kontrastprüfung, Domain-Check | ✅ funktioniert |
| Werbetexte, Skripte, Hooks, Hashtags, A/B-Varianten, Content-Kalender | ✅ funktioniert mit geprüften Vorlagen und mit lokaler KI (getestet mit llama3.2:3b und qwen2.5:7b). KI-Texte durchlaufen dieselbe Werbetext-Prüfung. |
| Werbetext-Prüfung (Heilversprechen, Superlative, Fake-Verknappung, Umweltaussagen in allen Wortformen …) | ✅ funktioniert |
| Bilder (Pillow) und Kurzvideos 1080×1920 (FFmpeg) | ✅ funktioniert; ein Video dauert auf einem normalen PC etwa 1 Minute |
| Export-Paket je Beitrag (Video/Bild, Caption, Hashtags) zum manuellen Posten | ✅ funktioniert |
| Bestellungen, Retouren, Problemerkennung (nicht weitergeleitet, Tracking fehlt, Verzug) | ✅ funktioniert |
| Support: Sprache erkennen, Anliegen einordnen, faktenbasierte Antwortentwürfe, Eskalation | ✅ funktioniert. Erkennt DE, EN, FR, ES, IT, NL. Ohne KI entstehen Entwürfe auf Deutsch oder Englisch, mit KI in der Sprache der Kund:in (getestet: Französisch, Spanisch). Fragen ohne belegte Fakten, z. B. zu Produkteigenschaften, werden immer zur Prüfung eskaliert. |
| Finanzen: echter Gewinn inkl. USt, Gebühren, Erstattungen, Retouren, Werbung, Fixkosten; Budget-Warnung; unrentable Produkte | ✅ funktioniert, automatisiert getestet |
| DSGVO-Löschung (Anonymisierung, Beträge bleiben für Aufbewahrungsfristen) | ✅ funktioniert |

### Externe Datenquellen und Dienste

| Integration | Status | Was du brauchst | Kosten |
|---|---|---|---|
| Google Trends (Trending-RSS) | ✅ live getestet, ohne Schlüssel | – | kostenlos |
| Wikimedia-Seitenaufrufe (Nachfrage-Indikator) | ✅ live getestet, ohne Schlüssel | – | kostenlos |
| EZB-Wechselkurse | ✅ live getestet, ohne Schlüssel | – | kostenlos |
| RDAP Domain-Check | ✅ live getestet, ohne Schlüssel | – | kostenlos |
| CJdropshipping API | ⚠️ Code fertig, ohne Schlüssel ungetestet | kostenloses CJ-Konto, API-Key | kostenlos |
| AliExpress Open Platform | ⚠️ Code fertig, ungetestet | freigegebene App (Affiliate) | kostenlos |
| eBay Browse API (Konkurrenz, Preisspanne) | ⚠️ Code fertig, ungetestet | Developer-Konto | kostenlos |
| YouTube Data API (Werbepotenzial) | ⚠️ Code fertig, ungetestet | API-Key (Google Cloud) | kostenlos, 10.000 Einheiten/Tag |
| Pinterest API v5 (Pins posten) | ⚠️ Code fertig, ungetestet | App + Access-Token, Board-ID | kostenlos |
| Facebook/Instagram Graph API (Bild-Posts) | ⚠️ Code fertig, ungetestet | Business-Konto, Seite, Token; öffentliche HTTPS-Adresse | kostenlos |
| YouTube Shorts Upload | ⚠️ Code fertig, ungetestet | OAuth-Client + Refresh-Token | kostenlos |
| Shopify Admin API | ⚠️ Code fertig, ungetestet | Shopify-Shop, Admin-Token | Shopify-Abo |
| WooCommerce REST API | ⚠️ Code fertig, ungetestet | WordPress + WooCommerce | Hosting |
| Stripe Checkout | ⚠️ Code fertig, ungetestet | Stripe-Konto | Gebühr pro Zahlung |
| E-Mail SMTP/IMAP | ⚠️ Code fertig, ungetestet | Postfach-Zugangsdaten | meist kostenlos |
| OpenAI-kompatible API | ⚠️ Code fertig, ungetestet | API-Key | je nach Anbieter |
| Ollama (lokale KI) | ✅ getestet mit llama3.2:3b und qwen2.5:7b: Briefing, Werbetexte, Support-Antworten. Fehlt Ollama, nutzt DropAI geprüfte Vorlagen (ebenfalls getestet). | Ollama + Modell | kostenlos |
| TikTok | ❌ nicht möglich | Keine offene Daten-API; Posting nur nach App-Audit. DropAI erstellt ein Export-Paket zum manuellen Posten. | – |
| Instagram-Trends | ❌ nicht möglich | Kein erlaubter Datenzugang | – |
| Amazon-Bestseller und -Preise | ❌ nicht möglich | API nur mit qualifiziertem Associates-Konto; Scraping ist untersagt. Preise kannst du manuell eintragen. | – |
| Google-Trends-Zeitreihen je Keyword | ❌ nicht umgesetzt | Offizielle API nur auf Antrag (Alpha) | – |

„Code fertig, ungetestet“ heißt: Die Anbindung ist nach der offiziellen Dokumentation programmiert, konnte aber ohne Zugangsdaten nicht gegen das echte System laufen. Teste sie nach dem Eintragen im Dashboard mit **Verbindung testen**, zuerst im Simulationsmodus.

---

## Voraussetzungen

| Programm | Wofür | Pflicht? |
|---|---|---|
| **Python 3.11 oder neuer** | Backend | ja (uv installiert es bei Bedarf selbst) |
| **uv** | Python-Pakete und virtuelle Umgebung | ja |
| **Node.js 20.9 oder neuer** (empfohlen: 22 LTS) | Dashboard | ja |
| **FFmpeg** | Kurzvideos rendern | für Videos |
| **Ollama** | lokale KI für Texte | optional (sonst geprüfte Textvorlagen) |
| Git | Updates | optional |

Speicherplatz: etwa 1 GB für Programm und Pakete, plus 2–5 GB je KI-Modell.

---

## Installation unter Windows

Öffne **PowerShell** (nicht als Administrator nötig).

### 1. Programme installieren

```powershell
winget install --id=astral-sh.uv -e
```

```powershell
winget install OpenJS.NodeJS.LTS
```

```powershell
winget install Gyan.FFmpeg
```

Danach PowerShell schließen und neu öffnen, damit die Befehle gefunden werden. Prüfen:

```powershell
uv --version; node -v; ffmpeg -version
```

### 2. Projekt an einen kurzen Pfad legen

Windows hat mit sehr langen Pfaden Probleme (Python-Pakete brechen dann beim Installieren ab). Lege den Ordner deshalb kurz ab, zum Beispiel unter `C:\DropAI`.

Liegt der Ordner bereits tief verschachtelt, kannst du die virtuelle Umgebung auch woanders ablegen:

```powershell
$env:UV_PROJECT_ENVIRONMENT = "C:\DropAI-venv"
```

### 3. Backend einrichten

```powershell
cd C:\DropAI\backend
```

```powershell
uv sync
```

### 4. Dashboard einrichten

```powershell
cd C:\DropAI\frontend
```

```powershell
npm install
```

### 5. Starten (zwei Fenster)

Fenster 1, Backend:

```powershell
cd C:\DropAI\backend; uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Fenster 2, Dashboard:

```powershell
cd C:\DropAI\frontend; npm run dev
```

Dann im Browser **http://localhost:3000** öffnen.

Für den Dauerbetrieb das Dashboard einmal bauen und im Produktionsmodus starten:

```powershell
cd C:\DropAI\frontend; npm run build; npm start
```

---

## Installation unter macOS / Linux

```bash
# uv
curl -LsSf https://astral.sh/uv/install.sh | sh
# Node.js 22 LTS (z. B. über nvm) und FFmpeg
brew install node ffmpeg            # macOS
sudo apt install nodejs npm ffmpeg  # Debian/Ubuntu (Node-Version prüfen: mind. 20.9)

cd DropAI/backend && uv sync
cd ../frontend && npm install

# Start (zwei Terminals)
cd DropAI/backend && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
cd DropAI/frontend && npm run dev
```

---

## Erster Start in der Simulation

1. Öffne http://localhost:3000. Oben steht **Simulationsmodus**.
2. Klicke unter Einstellungen → Testdaten auf **Demo-Daten erzeugen**. DropAI legt dann an: bis zu acht Testprodukte (sechs davon freigegeben), einen Shop, eine Kampagne und 30 Tage simulierte Bestellungen, Support-Anfragen und Ausgaben. Alles ist als Simulation markiert.
3. Probiere die Abläufe:
   - **Produktrecherche:** Produkt öffnen, Score-Begründung, Rechtsprüfung und Stückrechnung ansehen.
   - **Shop-Builder:** **Shop ansehen** öffnet den eigenen Shop unter `http://localhost:3000/store/<name>/`. Lege dort eine Testbestellung an; sie wird als Simulation gebucht.
   - **Marketing-Studio:** Bild erzeugen, Video rendern, Export-Paket herunterladen, **Veröffentlichen anfragen**.
   - **Automatisierungen:** Die Anfrage freigeben. Sie wird nur simuliert ausgeführt.
   - **Not-Aus** oben rechts ausprobieren.
4. Testdaten wieder entfernen: Einstellungen → **Testdaten löschen**. Das entfernt auch den Demo-Shop; echte Daten bleiben erhalten. Eine neue Demo lässt sich erst anlegen, wenn die alte gelöscht ist.

---

## Lokale KI mit Ollama (optional)

Ohne KI nutzt DropAI geprüfte Textvorlagen. Damit funktioniert alles, die Texte sind aber weniger abwechslungsreich.

```powershell
winget install Ollama.Ollama
```

Modell laden (einmalig, Download etwa 2 GB):

```powershell
ollama pull llama3.2:3b
```

Für bessere Texte, wenn dein PC mindestens 16 GB RAM oder eine Grafikkarte mit 8 GB hat (Download etwa 4,7 GB):

```powershell
ollama pull qwen2.5:7b
```

Beide Modelle liefen auf einem Laptop mit RTX 4060 (8 GB) mit denselben Aufgaben und Einstellungen, die Kampagne jeweils für ein anderes Produkt:

| | `llama3.2:3b` | `qwen2.5:7b` |
|---|---|---|
| Morgen-Briefing (inkl. Laden des Modells) | 56 s | 40 s |
| Kampagne: 10 Posts (2 Varianten, 3 Tage) | 49 s | 78 s |
| davon von der Werbetext-Prüfung markiert | 4 von 10 (Umweltaussagen) | 1 von 10 („garantiert“) |
| Support: Lieferfrage auf Französisch ohne Bestellnummer | fragt nach der Bestellnummer, nennt kein Lieferdatum | ebenso, beruft sich aber auf eine nicht belegte „Versandrichtlinie“ |
| Support: Produktfrage auf Spanisch | eskaliert, keine erfundenen Eigenschaften | eskaliert, keine erfundenen Eigenschaften |
| Deutsch in Werbetexten | brauchbar, mischt du und Sie | flüssiger, mischt aber ebenfalls du, Sie und ihr |

Im Dashboard unter Einstellungen → **Lokale KI** das Modell eintragen und speichern (voreingestellt ist `llama3.2:3b`, weil es auf mehr Rechnern läuft). Die Statusanzeige zeigt, ob die Verbindung steht. Jeder Text vermerkt, ob er von der KI oder aus einer Vorlage stammt.

Ollama muss laufen, wenn DropAI Texte erzeugen soll: Die Desktop-App startet den Dienst automatisch, sonst `ollama serve` in einem eigenen Fenster. Die erste Anfrage nach dem Start dauert etwa eine Minute, weil das Modell geladen wird, danach wenige Sekunden.

Lokale Modelle machen Fehler, kleine mehr als große: holpriges Französisch, erfundene Details, gemischtes Du und Sie. DropAI fängt das so ab:

- Alle KI-Texte laufen durch die Werbetext-Prüfung.
- Support-Fragen ohne belegte Fakten werden eskaliert.
- Nichts geht ohne deine Freigabe hinaus.

Lies KI-Entwürfe trotzdem vor dem Freigeben.

Alternativ kannst du eine **OpenAI-kompatible API** nutzen (z. B. LM Studio lokal oder einen bezahlten Anbieter). Adresse und Modell trägst du unter „Lokale KI“ ein, den Schlüssel unter Integrationen.

---

## Integrationen einrichten

Alle Schlüssel trägst du im Dashboard unter **Einstellungen → Integrationen** ein. Sie werden verschlüsselt gespeichert und nie im Klartext an den Browser zurückgegeben. Nach dem Speichern **Verbindung testen** klicken.

| Integration | Wo bekomme ich den Zugang? |
|---|---|
| **CJdropshipping** | Konto auf cjdropshipping.com → Developer → API-Key erzeugen. DropAI legt Lieferantenbestellungen nur an; **bezahlt wird von dir im CJ-Konto**. |
| **AliExpress** | openservice.aliexpress.com → App anlegen und Freigabe abwarten (App-Key, App-Secret, Tracking-ID). |
| **eBay** | developer.ebay.com → Production-Keyset (Client ID, Client Secret). |
| **YouTube Data API** | console.cloud.google.com → Projekt → „YouTube Data API v3“ aktivieren → API-Schlüssel. |
| **Pinterest** | developers.pinterest.com → App → Access-Token mit `pins:write`, `boards:read`; Board-ID des Ziel-Boards. |
| **Facebook/Instagram** | developers.facebook.com → App → Seiten-Token mit Veröffentlichungsrechten; Instagram-Business-Konto mit der Seite verbunden. Instagram lädt Bilder über eine öffentliche URL, deshalb muss `DROPAI_PUBLIC_BASE_URL` aus dem Internet erreichbar sein. |
| **YouTube Shorts** | Google Cloud → OAuth-Client (Desktop) → einmalig Refresh-Token erzeugen (z. B. mit dem OAuth Playground, Scope `youtube.upload`). |
| **Shopify** | Shopify-Admin → Einstellungen → Apps → App entwickeln → Admin-API-Token mit `write_products`, `read_orders`. Webhook „Bestellerstellung“ auf DropAI zeigen lassen (siehe unten). |
| **WooCommerce** | WordPress → WooCommerce → Einstellungen → Erweitert → REST-API → Schlüssel (Lesen/Schreiben). Webhook „Order created“ einrichten. |
| **Stripe** | dashboard.stripe.com → Entwickler → API-Schlüssel. Zuerst mit **Testschlüsseln** (`sk_test_…`) arbeiten. Webhook-Endpunkt anlegen und Signing-Secret eintragen. |
| **E-Mail** | SMTP/IMAP-Daten deines Postfachs. Bei Gmail/Outlook ein App-Passwort verwenden. |

Hinweise:

- Mit Shopify oder WooCommerce legt DropAI Produkte **als Entwurf** an. Sichtbar schaltest du sie in deiner Plattform.
- Für TikTok gibt es keine erlaubte Automatik. Lade das Export-Paket herunter und poste manuell.

---

## Modi, Freigaben und Not-Aus

| Modus | Verhalten |
|---|---|
| **Manuell** | Agenten laufen nur, wenn du sie startest. Jede Aktion nach außen wartet auf Freigabe. |
| **Copilot** (Standard) | Geplante Abläufe laufen (Trends, Lieferanten- und Bestellprüfung, Support-Entwürfe, Finanzbericht, Briefing). Jede Aktion nach außen wartet auf Freigabe. |
| **Autopilot** | Wie Copilot, aber Aktionen auf deiner **Erlaubnisliste** mit geringem oder mittlerem Risiko laufen ohne Rückfrage. Infrage kommen nur: Bestellbestätigungen, E-Mails an Kund:innen und Produkte als Entwurf zu Shopify/WooCommerce übertragen. Jeder Schalter auf der Erlaubnisliste ist eine dauerhafte Freigabe von dir; standardmäßig sind nur Bestellbestätigungen aktiv. |

Diese Aktionen haben **hohes Risiko** und brauchen **immer** deine Freigabe. Sie lassen sich nicht auf die Erlaubnisliste setzen:

- Bestellung beim Lieferanten
- Rückerstattung
- Lieferantenwechsel
- Verkaufspreis ändern
- Shop veröffentlichen
- Beitrag in sozialem Netzwerk veröffentlichen

**Not-Aus** (oben rechts): stoppt alle geplanten Abläufe sofort, blockiert offene Freigaben und lässt keine neue Aktion nach außen mehr zu. Manuelle Analysen wie Recherche oder Berechnungen bleiben möglich. Aufheben nur mit Bestätigung; blockierte Aktionen musst du danach bewusst neu anstoßen.

Jede Aktion steht mit Zeitpunkt, Entscheidung und Ergebnis im Verlauf (Automatisierungen → Verlauf der Aktionen).

---

## Rechtliche Checkliste

Diese Liste ist eine Orientierung für Deutschland und ersetzt keine Beratung. Kläre Unsicherheiten mit einer IHK, Steuerberatung oder Anwaltskanzlei. Viele IHKs bieten kostenlose Gründungsberatung an.

**Wenn du minderjährig bist**

Für ein eigenes Gewerbe brauchst du die Zustimmung deiner Erziehungsberechtigten und in der Regel eine Genehmigung des Familiengerichts (§ 112 BGB). Ohne sie sind viele Verträge (Lieferanten, Zahlungsanbieter, Plattformen) schwebend unwirksam. DropAI lässt den Live-Modus erst zu, wenn du das in den Einstellungen bestätigt hast. Kläre das gemeinsam mit deinen Eltern, bevor du echte Verkäufe startest.

**Vor dem ersten echten Verkauf**

- [ ] **Gewerbe anmelden** beim Gewerbeamt; danach den Fragebogen zur steuerlichen Erfassung über ELSTER ausfüllen.
- [ ] **Umsatzsteuer:** entscheiden, ob du die Kleinunternehmerregelung (§ 19 UStG) nutzt. In DropAI unter Einstellungen → Geschäftsdaten einstellen; die Gewinnrechnung passt sich an.
- [ ] **Rechtstexte:** Impressum (§ 5 DDG), Datenschutzerklärung (DSGVO), AGB, Widerrufsbelehrung mit Muster-Widerrufsformular, Versand- und Zahlungsinformationen. Die Entwürfe in DropAI enthalten Lücken (`[FEHLT: …]`). Nutze geprüfte Texte (z. B. von einem Rechtstexte-Dienst oder Händlerbund) und bestätige erst dann im Shop-Builder „Als geprüft bestätigen“.
- [ ] **Verpackungsgesetz:** Registrierung im Verpackungsregister **LUCID** und Beteiligung an einem dualen System, bevor du verpackte Ware an Privatkunden in Deutschland verkaufst. Kläre, ob du oder dein Lieferant als Erstinverkehrbringer gilt.
- [ ] **Elektrogeräte (ElektroG) und Batterien:** Registrierung bei der stiftung ear, bevor du solche Produkte anbietest. Importierst du aus Nicht-EU-Ländern, giltst du oft selbst als Hersteller.
- [ ] **Produktsicherheit (GPSR, EU 2023/988):** Für jedes Produkt braucht es einen verantwortlichen Wirtschaftsakteur in der EU und Angaben zu Hersteller und Sicherheit im Angebot. Für Spielzeug, Elektronik und Kosmetik gelten zusätzliche Pflichten (CE-Kennzeichnung, Konformitätserklärung). DropAI zeigt dazu je Produkt Hinweise an.
- [ ] **Zoll und Einfuhrumsatzsteuer:** Seit Juli 2021 ist jede Einfuhr aus Nicht-EU-Ländern umsatzsteuerpflichtig. Kläre mit deinem Lieferanten, wer verzollt (IOSS bei Sendungen bis 150 €). Kunden dürfen nicht unerwartet Zoll zahlen müssen.
- [ ] **EU-Auslandsverkäufe:** Ab 10.000 € Umsatz pro Jahr mit Privatkunden in anderen EU-Ländern gilt die Umsatzsteuer des Ziellandes (OSS-Verfahren).
- [ ] **Preisangaben:** Endpreise inklusive Umsatzsteuer und Versandkosten nennen. Der Bestellbutton muss „zahlungspflichtig bestellen“ heißen (§ 312j BGB). Das ist im eigenen Shop bereits so umgesetzt.
- [ ] **Lieferzeiten:** Nur realistische Angaben machen. DropAI zeigt die Spanne des Lieferanten und verspricht keine Termine.
- [ ] **Bilder und Marken:** Nur Bilder verwenden, die du nutzen darfst. Keine Markennamen fremder Hersteller im Titel, wenn du kein autorisierter Händler bist.
- [ ] **Werbung (UWG):** Keine gefälschten Bewertungen, keine Heilversprechen, keine unbelegten Umweltaussagen, keine künstliche Verknappung. DropAI prüft Werbetexte automatisch, die Verantwortung bleibt bei dir. Bezahlte Kooperationen als „Werbung“ kennzeichnen.
- [ ] **Datenschutz:** Auftragsverarbeitungsverträge mit Hosting, E-Mail- und Zahlungsanbieter abschließen. Der eigene Shop setzt keine Tracking-Cookies.
- [ ] **Aufbewahrung:** Rechnungen und Buchungsbelege 8–10 Jahre aufbewahren; eine Buchhaltung bzw. Einnahmenüberschussrechnung führen. Die Finanzübersicht in DropAI ersetzt sie nicht.

---

## Live gehen

1. Rechtliche Checkliste abarbeiten.
2. Einstellungen → **Betreiber und Live-Modus**: Angaben machen und speichern. Solange etwas fehlt, zeigt DropAI dort, was noch fehlt, und lässt den Live-Modus nicht zu.
3. Einstellungen → **Geschäftsdaten** sowie **Kosten, Preise und Budget** mit deinen echten Konditionen ausfüllen.
4. Integrationen eintragen und testen: mindestens einen Lieferanten (CJ), Stripe (zuerst Testschlüssel) und E-Mail.
5. Shop-Builder: Rechtstexte vervollständigen, prüfen lassen, bestätigen. Dann **Veröffentlichen anfragen** und unter Automatisierungen freigeben.
6. Eine eigene Testbestellung mit Stripe-Testkarte durchspielen. Erst danach echte Stripe-Schlüssel eintragen.
7. Einstellungen → Live-Modus einschalten. Simulierte Testdaten werden dann aus allen Auswertungen ausgeblendet.

Ein Lieferantenmuster selbst zu bestellen ist dringend empfohlen, bevor du ein Produkt bewirbst. Trage die Kosten unter Finanzen → Ausgaben („Muster/Testkäufe“) ein.

---

## Webhooks und öffentliche Adresse

Für Zahlungen und Bestellungen von außen muss das Backend per HTTPS erreichbar sein. Kostenlose Möglichkeit ohne eigenen Server: ein Tunnel wie *Cloudflare Tunnel*. Setze dann:

- `DROPAI_PUBLIC_BASE_URL=https://deine-adresse.example` in der `.env`
- `DROPAI_API_TOKEN` auf einen langen Zufallswert und denselben Wert im Dashboard unter Einstellungen → Zugang zum Dashboard

| Dienst | Webhook-Adresse | Ereignis |
|---|---|---|
| Stripe | `https://…/webhooks/stripe` | `checkout.session.completed` |
| Shopify | `https://…/webhooks/shopify/orders` | Bestellerstellung |
| WooCommerce | `https://…/webhooks/woocommerce/orders` | Order created |

Alle Webhooks prüfen die Signatur mit dem jeweiligen Secret. Ohne gültige Signatur wird nichts gebucht.

Der eigene Shop ist unter `https://…/store/<shop-name>/` erreichbar. Solange er nicht veröffentlicht ist, zeigt er ein Vorschau-Banner und bucht Bestellungen nur als Simulation.

---

## Sicherheit und Datenschutz

- **API-Schlüssel** werden mit Fernet (AES) verschlüsselt in der Datenbank gespeichert. Der Schlüssel dazu liegt in `backend/data/.secret_key` oder in `DROPAI_SECRET_KEY`. **Sichere diese Datei.** Ohne sie sind gespeicherte Zugangsdaten nicht mehr lesbar.
- **Zugang:** Ohne `DROPAI_API_TOKEN` ist das Dashboard-API offen. Das ist nur in Ordnung, solange Backend und Dashboard ausschließlich auf deinem Rechner laufen (Standard: `127.0.0.1`).
- **Kundendaten** bleiben in deiner lokalen Datenbank `backend/data/dropai.db`. Löschanfragen setzt du unter Kunden → **Löschen (DSGVO)** um: Name, E-Mail und Adresse werden anonymisiert, Rechnungsbeträge bleiben für die Aufbewahrungspflicht erhalten.
- **Backups:** den Ordner `backend/data` regelmäßig sichern (Datenbank, Medien, Schlüssel).
- Der Shop nutzt keine Cookies für Tracking. Besuche werden ohne personenbezogene Daten gezählt.

---

## Docker (ungetestet)

`docker-compose.yml`, `backend/Dockerfile` und `frontend/Dockerfile` liegen bei, wurden in dieser Version aber **nicht gebaut oder getestet**. Die Installation ohne Docker oben ist der geprüfte Weg.

```bash
cp .env.example .env
docker compose up -d --build                 # Backend + Dashboard
docker compose --profile ai up -d --build    # zusätzlich Ollama
docker compose --profile n8n up -d --build   # zusätzlich n8n
```

Mit Docker-Ollama trägst du im Dashboard die Adresse `http://ollama:11434` ein und lädst das Modell mit `docker compose exec ollama ollama pull llama3.2:3b`.

---

## n8n-Workflows (optional)

DropAI braucht n8n nicht: Die Zeitsteuerung ist eingebaut. Wenn du n8n ohnehin nutzt, liegen in `n8n/workflows/` zwei Beispiele (ungetestet). Du importierst sie in n8n über **Workflows → Import from File**.

- `dropai-morgen-briefing.json`: lässt täglich um 8 Uhr das Manager-Briefing erstellen und bereitet den Text auf.
- `dropai-freigaben-erinnerung.json`: prüft alle 30 Minuten, ob Freigaben warten, und bereitet eine Erinnerung vor. Der Workflow gibt bewusst **nichts frei**.

Anpassen musst du:

- die Adresse `http://backend:8000` (Docker) bzw. `http://host.docker.internal:8000` oder `http://127.0.0.1:8000`,
- den Header `Authorization` (oder ihn ohne Token entfernen),
- einen eigenen Benachrichtigungs-Knoten am Ende anhängen.

---

## Kosten

| Posten | Kosten |
|---|---|
| DropAI, Ollama, SQLite, FFmpeg, n8n (selbst gehostet) | 0 € |
| Google Trends, Wikimedia, EZB, eBay-, YouTube-, Pinterest-, Meta-APIs | 0 € |
| Domain (optional, für den eigenen Shop) | ca. 1–2 € pro Monat |
| Stripe | Gebühr pro Zahlung, keine Grundgebühr |
| Shopify (optional) | Monatsabo |
| Gewerbeanmeldung, LUCID-Systembeteiligung | einmalig bzw. je nach Menge, meist im niedrigen zweistelligen Bereich |
| Muster-Bestellungen | je nach Produkt |

Das Monatsbudget stellst du unter Einstellungen ein (Standard 100 €). DropAI warnt ab 80 % und bei einer Hochrechnung über dem Budget.

---

## Tests und Entwicklung

```powershell
cd C:\DropAI\backend; uv run pytest
```

44 Tests decken unter anderem ab:

- Freigabe-Logik, Modi und Not-Aus
- Live-Modus-Sperre und Minderjährigen-Regel
- Gewinnrechnung (auch Kleinunternehmer)
- Produktausschlüsse und Werbetext-Prüfung
- Ablauf in der Simulation von Demo-Daten bis Checkout

Die Tests laufen ohne Internet.

```powershell
cd C:\DropAI\frontend; npx tsc --noEmit; npx eslint app components lib; npm run build
```

API-Dokumentation des Backends: http://127.0.0.1:8000/docs

---

## Projektstruktur

```
backend/
  app/
    agents/         zehn Agenten (research, creative, operations, manager)
    integrations/   Anbindungen an externe Dienste + Status-Register
    services/       Freigaben, Bewertung, Rechtsprüfung, Finanzen, Medien, Simulation, Zeitsteuerung
    routers/        API für das Dashboard, öffentlicher Shop und Webhooks
    templates/store eigener Shop (HTML)
  tests/
  data/             Datenbank, Medien, Schlüssel (nicht ins Git!)
frontend/
  app/              die 12 Dashboard-Bereiche
  components/       gemeinsame Bausteine (Freigaben, Diagramme, Agenten-Dialoge)
n8n/workflows/      Beispiel-Workflows
docker-compose.yml, .env.example
```

---

## Bekannte Grenzen

- **Die lokale KI ist klein.** Texte von `llama3.2:3b` und `qwen2.5:7b` sind brauchbare Entwürfe, aber keine fertigen Texte. `qwen2.5:7b` schreibt flüssiger, braucht aber mehr Arbeitsspeicher und Grafikspeicher.
- **Nachfrage-Signale sind Näherungen.** Ohne bezahlte Marktdaten nutzt DropAI Google-Trends-Treffer und Wikipedia-Seitenaufrufe. Das misst Interesse, keine Verkäufe. Ohne passenden Artikel steht dort „keine Daten“.
- **Keine Verkaufszahlen von Wettbewerbern.** Plattformen geben sie nicht heraus, und DropAI schätzt sie nicht.
- **Lieferantenbestellungen werden nicht bezahlt.** Bei CJ legt DropAI die Bestellung an (nach deiner Freigabe); die Zahlung erfolgt durch dich im Lieferantenkonto.
- **Videos ohne Musik und Sprecher.** Für Musik brauchst du lizenzfreie Titel; füge sie beim Posten in der App hinzu.
- **Bilder ohne Produktfoto** zeigen einen Platzhalter, bis du eine Bild-URL des Lieferanten hinterlegst. Prüfe, ob du die Lieferantenbilder verwenden darfst.
- **Ein Benutzer.** Es gibt keine Benutzerverwaltung; der Zugang ist über das API-Token geschützt.
- Die ungetesteten Integrationen (siehe Tabelle oben) können beim ersten echten Aufruf Anpassungen brauchen. Fehlermeldungen erscheinen in den Agenten-Protokollen.

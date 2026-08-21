# Trainingstracking & Analyse - Mittelstrecke

Trainingstracking, COROS-Import und wissenschaftlich fundierte Analyse fuer den
Mittelstrecken-Saisonaufbau. Eigenstaendige Instanz fuer Liane (eigenes Repo/DB/Deployment,
kein gemeinsamer Code/keine gemeinsame Datenbank mit anderen Instanzen dieser App).

## Setup

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
# .env ausfuellen: COROS_EMAIL/PASSWORD (optional, Login geht auch direkt in der App),
# CONTACT_EMAIL, WEATHER_LAT/WEATHER_LON
```

## Phase 1: Literaturdatenbank befuellen

```powershell
.\.venv\Scripts\python.exe scripts\run_literature_search.py
```

Durchsucht Semantic Scholar, OpenAlex, PubMed und CrossRef systematisch zu den 10
Themenbloecken (siehe `src/tracking/literature/topics.py`), dedupliziert (DOI +
Fuzzy-Titel-Match) und ergaenzt per Snowballing (Referenzen/Zitationen der 9 Kernarbeiten
in `src/tracking/literature/seeds.py`). Ergebnis: `data/literature.db` (SQLite + FTS5).

## App starten

```powershell
.\.venv\Scripts\python.exe -m streamlit run Home.py
```

Seiten: Literatur-Suche, Training Log (manuelle Eintraege, Kategorisierung, Einheiten-
Einschaetzung), COROS Import (Login-Sync oder .FIT-Upload), Analyse Dashboard (Ampel,
Trainingsstatus/Fitness-Fatigue-Form, Wochenvolumen, ACWR/Monotony/Strain,
Trainingsintensitaetsverteilung + Wochentrend, aerobe Effizienz-Trend, Zielpaces).

## Einheiten-Einschaetzung (Training Log, kein LLM)

Auf der Training-Log-Seite hat jede synchronisierte Aktivitaet einen 📊-Button, der eine rein
regelbasierte "Baustein"-Einschaetzung oeffnet (kein generierter Text, feste Textbausteine
je nach berechnetem Wert):

- **Baustein 1: Leistungsvergleich** (`analysis/session_comparison.py`) - vergleicht die
  aktuelle Einheit (nur Arbeits-Laps, siehe `analysis/interval_extraction.py`) mit den
  letzten gleichartigen Einheiten (Dauerlauf: letzte 5 mit gleicher Kategorie; Schwelle/
  VO2max/Laktatbildung: letzte 3 mit gleicher Kategorie + Wiederholungsdistanz ueber
  `analysis/unit_matching.py`, Wiederholungsanzahl ist kein Matching-Kriterium). Liefert
  konkrete Pace-/Puls-Deltas (Pace als "Ø Arbeits-Rep-Zeit (min/km)", Puls als Ø UND Max)
  plus ein festes Label+Ampel-Farbe aus einer 9-Felder-Tabelle (schneller/gleich/langsamer
  x niedriger/gleich/hoeherer Puls).
- **Laktat-Schaetzung** (`analysis/lactate_estimation.py`) - falls fuer eine Schwelle-/
  VO2max-/Laktatbildungs-Einheit kein echter Messwert eingetragen ist: log-lineare
  Regression (Laktat = exp(a+b*HF)) aus frueheren Einheiten DERSELBEN Kategorie+Distanz mit
  echten Laktatwerten. Braucht mindestens 2 Kalibrierpunkte je Gruppe - realistisch also erst
  nach ein paar dokumentierten Laktatmessungen nutzbar. Immer klar als Schaetzung markiert.

Voraussetzung fuer beide: die Einheit braucht im Tagebuch (📔) eine Kategorie (und bei den
drei Intervall-Kategorien Wiederholungen mit erkannten Arbeits-Laps).

## Trainingsstatus-Graphen (Analyse Dashboard)

Vier Graphen laufen direkt auf den synchronisierten Aktivitaeten (`activities`-Tabelle,
kein manueller Log-Eintrag noetig):

- **Fitness/Fatigue/Form** (`analysis/trimp.py` + `analysis/fitness_fatigue.py`): Banister-TRIMP
  aus HF-Daten je Aktivitaet, aggregiert per EWMA zu CTL ("Fitness", ~42-Tage-Zeitkonstante),
  ATL ("Fatigue", ~7 Tage) und TSB = CTL-ATL ("Form"). Klassisches Performance-Management-Chart,
  siehe Foster/Rodriguez-Marroyo/de Koning (2017) und Akubat et al. (2012) in der Literatur-DB.
  Braucht ~42 Tage Historie, um "eingeschwungen" zu sein - vorher unterschaetzt CTL die
  tatsaechliche chronische Last.
- **Wochenvolumen** (`analysis/volume.py`): km/Woche gestapelt nach Aktivitaetstyp
  (Laufen/Radfahren getrennt, sonst waere die Summe irrefuehrend).
- **TID-Trend pro Woche** (`analysis/tid.py:calculate_tid_weekly`): Zeit-in-Zone (Z1/Z2/Z3)
  je Woche gegen das 80/20-Polarized-Ziel (Seiler 2010).
- **Aerobe Effizienz-Trend** (`analysis/efficiency.py`): Pace/HF-Verhaeltnis nur fuer
  Lauf-Aktivitaeten, steigender Trend deutet auf verbesserte aerobe Kapazitaet hin.

TRIMP nutzt `PHYSIO_PROFILE["sex"]` fuer den Geschlechtsfaktor in der Banister-Formel -
aktuell auf "f" gesetzt, in `config.py` anpassen falls falsch.

## Tests / Sanity Checks

```powershell
.\.venv\Scripts\python.exe tests\sanity_check_analysis.py
```

## Projektstruktur

- `src/tracking/literature/` - API-Clients, Dedup, Suche, Snowballing (Phase 1)
- `src/tracking/coros/` - COROS-Training-Hub-Sync (inoffizielles `corosexport`-Paket,
  ungetestet gegen einen echten Account)
- `src/tracking/garmin/` - trotz Namens geraeteunabhaengig (historisch benannt): generischer
  .FIT-Import, persistenter Aktivitaets-Store (`store.py`, Tabelle `activities` in Postgres)
- `src/tracking/entries/` - Manuelle Trainingseintraege (RPE/Laktat/Schlaf/Verletzungen), Wetter
- `src/tracking/competitions/` - Wettkaempfe (eigene Tabelle, Splits, Negative-Split-Erkennung)
- `src/tracking/db.py` - gemeinsame Postgres-Verbindung (`entries`/`garmin`/`competitions`
  teilen sich dieselbe Supabase-DB, `literature/db.py` bleibt separat auf SQLite)
- `src/tracking/analysis/` - Regelbasierte Kennzahlen (ACWR, Monotony/Strain, TID, Zielpaces,
  Ampel, Makrozyklus, Session-Vergleich, Laktat-Schaetzung, Intervall-Extraktion) - alles
  rein regelbasiert, kein LLM
- `Home.py` + `pages/` (Repo-Root) - Streamlit-Einstiegspunkt + Unterseiten (Streamlit-
  Cloud-Konvention: automatische Navigation aus `pages/`); jede Datei setzt `src/` selbst
  auf den Pythonpfad, keine Installation/`.pth`-Datei noetig

## Physiologisches Profil

`src/tracking/config.py:PHYSIO_PROFILE` haelt Ruhepuls, Maxpuls und Schwellenwerte (Schwellenpuls
sowie eine Pace-Naeherung aus zwei Tempolauf-Sessions bei ca. 2.9mmol Laktat, kein klassischer
Laktatstufentest). Werte dort direkt anpassen, sobald neue Tests vorliegen.

## COROS-Aktivitaeten synchronisieren

Auf der COROS-Import-Seite (Tab "COROS Training Hub Sync") direkt mit Email/Passwort verbinden -
das Formular nutzt die Zugangsdaten nur fuer den einmaligen Login-Aufruf und speichert sie
nirgends. Anders als der fruehere Garmin/garth-Client cached `corosexport` (Stand jetzt) keinen
Session-Token dauerhaft - Login ist einmal pro App-Neustart noetig. Der Sync laedt neue
Aktivitaeten als .FIT herunter (inkrementell) und importiert sie ueber denselben Store wie der
manuelle .FIT-Upload-Tab. `corosexport` ist ein inoffizielles, jederzeit aenderbares Paket
(kein oeffentliches COROS-API), siehe `src/tracking/coros/connect_client.py`. Import-Pfade/
Signaturen wurden gegen die installierte Bibliothek verifiziert und der Login erreicht
nachweislich den echten COROS-Server (Auth-Fehler bei Falsch-Login korrekt erkannt) - der
volle Datenfluss mit echten Zugangsdaten ist aber ungetestet.
Die Trainingsintensitaetsverteilung auf dem Analyse Dashboard aggregiert automatisch alle
gespeicherten Aktivitaeten im gewaehlten Zeitraum (Default 28 Tage).

Taegliche Wellness-Werte (Ruhepuls/HRV/Schlaf) laufen ueber eine zweite, unabhaengige
inoffizielle Bibliothek (`coros-mcp`, git-only-Dependency, siehe
`src/tracking/coros/wellness_client.py`, Tab "Ruhepuls / HRV / Schlaf" auf der COROS-Import-
Seite) - eigener Login gegen denselben Account. Ruhepuls/HRV brauchen nur den normalen
Web-Login; Schlafdaten brauchen einen zusaetzlichen mobilen Login, der laut coros-mcp-Doku
das bestehende COROS-Handy-App-Login trennen kann - deshalb in der UI bewusst als separate,
gewarnte Aktion. Alternativ weiterhin die manuellen Felder im Training Log nutzen.

## Deployment (Streamlit Community Cloud)

Projektstruktur ist bewusst deploy-fertig: `Home.py` + `pages/` liegen im Repo-Root (von
Streamlit automatisch als Multipage-Navigation erkannt), `requirements.txt` ebenfalls im
Root und aktuell gehalten.

**Ablauf:**
1. Lokales Repo zu einem (privaten) GitHub-Repository pushen (siehe unten).
2. Auf [share.streamlit.io](https://share.streamlit.io) einloggen, "New app", das
   GitHub-Repo auswaehlen, Main file path: `Home.py`.
3. Im App-Dashboard unter "Settings -> Secrets" die Keys aus
   `.streamlit/secrets.toml.example` eintragen (TOML-Format, siehe Datei) -
   `coros_email` + `coros_password`, `db_host`/`db_port`/`db_name`/`db_user`/
   `db_password` (siehe Abschnitt "Datenbank" unten), optional `contact_email`,
   `weather_lat`, `weather_lon`.
4. Deploy - kein manueller Ordner-Upload, Streamlit Cloud baut direkt aus dem Repo.

**Zugangsdaten:** `config.py` liest ueberall zuerst `st.secrets`, dann `.env` als Fallback
(siehe `_get_secret()`) - im Code steht nie ein Klartext-Zugangsdatum. Lokal entweder
`.env` (bestehender Weg) oder `.streamlit/secrets.toml` (Kopie von `.streamlit/secrets.toml.example`,
per `.gitignore` von Commits ausgeschlossen) nutzen - beide funktionieren gleichwertig.

## Git-Setup

Lokales Repo ist initialisiert. Zu einem neuen privaten GitHub-Repository pushen:

```powershell
# Einmalig: leeres privates Repo auf github.com anlegen (oder `gh repo create` mit GitHub CLI),
# dann hier den echten Remote-URL eintragen:
git remote add origin https://github.com/<dein-user>/<dein-repo>.git
git branch -M main
git push -u origin main
```

## Datenbank

`activities`, `entries` und `competitions` liegen in **Postgres (Supabase)**, nicht mehr in
SQLite - Streamlit Community Cloud haelt den Dateisystem-Zustand nicht zuverlaessig ueber
Redeploys hinweg, eine externe DB ist deshalb fuer dauerhaft wichtige Trainingsdaten
Voraussetzung. `literature.db` (reiner Recherche-Cache aus API-Abfragen, unkritisch bei
Verlust) bleibt bewusst lokales SQLite unter `data/literature.db`.

**Wichtig - Session Pooler statt Direktverbindung:** Supabase' direkter DB-Host
(`db.<projekt-ref>.supabase.co`) ist IPv6-only; auf Netzwerken/Rechnern ohne funktionierendes
IPv6 (wie hier bei der Einrichtung) schlaegt die Verbindung mit "could not translate host
name" fehl. Stattdessen den **Session Pooler** verwenden (Supabase-Dashboard -> Project
Settings -> Database -> Connection Pooling): Host im Format
`aws-0-<region>.pooler.supabase.com`, Port 5432, User im Format `postgres.<projekt-ref>`
(mit Punkt, nicht nur `postgres`). Alle vier Werte + Passwort kommen ueber `st.secrets`/
`.streamlit/secrets.toml` rein (`db_host`, `db_port`, `db_name`, `db_user`, `db_password`,
siehe `.streamlit/secrets.toml.example`) - niemals hartkodiert.

Verbindungsschicht: `src/tracking/db.py` (gemeinsame `connect()`-Funktion fuer alle drei
Tabellen, `psycopg2` mit `RealDictCursor` - Zeilen verhalten sich wie `sqlite3.Row`, sodass
der Rest des Codes unveraendert bleibt). `scripts/migrate_to_postgres.py` diente in der
Vorgaenger-Instanz (anderer Athlet) zur Migration einer bestehenden SQLite-Datenbank - fuer
diese Instanz startet die Supabase-DB komplett leer, das Skript ist hier nicht relevant.

## Bekannte Einschraenkungen (naechste Schritte)

- COROS-Sync (`src/tracking/coros/connect_client.py`) ist **ungetestet gegen einen echten
  Account** - nutzt das inoffizielle `corosexport`-Paket (kein oeffentliches COROS-API), bei
  Login-/Sync-Fehlern dort zuerst nachsehen. Der .FIT-Datei-Upload-Tab funktioniert unabhaengig
  davon als Fallback.
- LLM-Layer (Anthropic API) wurde in der Vorgaenger-Instanz bewusst wieder entfernt -
  Einheiten-Einschaetzung ist vollstaendig regelbasiert (siehe oben).
- `threshold_hr_1_estimate_bpm` in `PHYSIO_PROFILE` ist eine ungetestete Heuristik (kein
  echter Stufentest fuer die aerobe Schwelle) - durch einen echten Wert ersetzen, sobald
  verfuegbar.
- Semantic Scholar rate-limitet unauthenticated Requests strenger als die anderen drei
  APIs; einzelne 429-Fehler werden geloggt, aber nicht blockierend behandelt (die anderen
  drei Quellen liefern in der Praxis den Grossteil der Treffer).

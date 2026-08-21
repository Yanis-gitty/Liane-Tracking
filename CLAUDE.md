# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Was das Projekt ist

Streamlit-App fuer Trainingstracking und wissenschaftlich fundierte Analyse einer
Mittelstreckenlaeuferin (Einzelnutzer-App, kein Multi-User) — eigenstaendige Instanz fuer
Liane, urspruenglich als Duplikat einer Vorgaenger-App (anderer Athlet, Garmin-basiert)
entstanden, seither komplett getrennter Code/DB/Deployment. Kombiniert COROS-Training-Hub-
Sync, manuelles Trainingstagebuch und eine rein regelbasierte Analyse-Engine (kein LLM im
Kernprodukt). Codebase, Kommentare und UI-Texte sind durchgehend Deutsch.

## Setup & Commands

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # oder .streamlit/secrets.toml, siehe "Secrets" unten
```

App starten:
```powershell
.\.venv\Scripts\python.exe -m streamlit run Home.py
```

Sanity-Checks fuer die Analyse-Engine (kein pytest, ein Skript mit `assert`-Funktionen,
per Namenskonvention `test_*` gesammelt und am Ende ausgefuehrt):
```powershell
.\.venv\Scripts\python.exe tests\sanity_check_analysis.py
```
Einzelnen Test debuggen: Funktion in `tests\sanity_check_analysis.py` aufrufen/isolieren,
es gibt keinen Testrunner mit `-k`-Filter.

Literaturdatenbank befuellen (Phase 1, separat von der Trainings-App):
```powershell
.\.venv\Scripts\python.exe scripts\run_literature_search.py
```

## Architektur

**Einstiegspunkt:** `Home.py` (Repo-Root) + `pages/*.py` — Streamlit-Multipage-Convention
(automatische Navigation aus `pages/`, Reihenfolge per Dateinamens-Praefix `1_`..`4_`).
Jede Seite haengt `src/` selbst an `sys.path` (kein Package-Install/`.pth` noetig — funktioniert
identisch lokal und auf Streamlit Community Cloud, wo bei jedem Deploy eine frische venv
gebaut wird). `Home.py` laeuft bei *jeder* Navigation (nicht nur auf der Startseite) und
injiziert dort das globale Karten-CSS (`tracking.ui.inject_theme_css()`) sowie die Sidebar.

**Seiten:** `1_Literatur.py` (Recherche, aus Sidebar ausgeblendet, unter `/Literatur`
erreichbar), `2_Training_Log.py` (manuelle Eintraege, Kategorisierung, Einheiten-Einschaetzung),
`3_Coros_Import.py` (COROS-Training-Hub-Sync oder .FIT-Upload), `4_Analyse_Dashboard.py`
(Readiness-Score, Fitness/Fatigue/Form, Wochenvolumen, ACWR/Monotony/Strain, TID, Zielpaces, Trends).

**`src/tracking/`** — Package-Root:
- `coros/` — zwei unabhaengige inoffizielle Bibliotheken, COROS hat kein oeffentliches API:
  `connect_client.py` (Aktivitaeten-Sync via `corosexport`, Import-Pfade/Signaturen gegen die
  installierte Bibliothek verifiziert) und `wellness_client.py` (Ruhepuls/HRV/Schlaf via
  `coros-mcp`, git-only-Dependency, ebenfalls verifizierte Signaturen). Beide Logins reichen
  nachweislich bis zum echten COROS-Server durch (Auth-Fehler bei Falsch-Login korrekt
  erkannt), aber der volle Datenfluss mit echten Zugangsdaten ist ungetestet.
- `garmin/` — trotz Namens geraeteunabhaengige Speicher-/Import-Schicht (historisch benannt,
  als das Projekt nur Garmin unterstuetzte): `fit_import.py` (generischer .FIT-Parser, nutzt
  jede Uhr inkl. COROS), `store.py` (persistenter `activities`-Store inkl. HF-Samples/Laps),
  `daily_metrics.py`/`daily_metrics_store.py` (taegliche RHR/Schlaf-Werte-Tabelle — bleibt fuer
  COROS ungenutzt, da corosexport keine Wellness-Metriken liefert; RHR/Schlaf laufen fuer
  diese Instanz ausschliesslich ueber die manuellen Felder im Training Log, siehe
  `readiness.py`-Fallback-Logik)
- `entries/` — manuelle Trainingseintraege (RPE Beine/Kreislauf, Laktat, Schlaf,
  Verletzungen), Wetter-Anreicherung (`weather.py`, Open-Meteo)
- `competitions/` — Wettkaempfe, eigene Tabelle, Splits, Negative-Split-Erkennung
- `analysis/` — **alles regelbasiert, kein LLM.** ACWR (`acwr.py`), Monotony/Strain inkl.
  taeglicher Strain (`monotony_strain.py`), Fitness/Fatigue/Form via Banister-TRIMP
  (`trimp.py` + `fitness_fatigue.py`), TID/80-20-Polarized (`tid.py`), Readiness-Ampel +
  0-100-Score (`readiness.py`), Sleep-Need/Sleep-Performance (`sleep_need.py`), RPE-Trend/
  Divergenz Beine-vs-Kreislauf (`rpe_trend.py`), Zielpaces per Power-Law-Fit auf Bestzeiten
  (`target_paces.py`), Makrozyklus-Phasen (`macrocycle.py`), Session-Vergleich
  (`session_comparison.py` + `unit_matching.py`), Laktat-Schaetzung per log-linearer
  Regression (`lactate_estimation.py`), Intervall-Extraktion aus Laps (`interval_extraction.py`),
  feste Text-Bausteine/Empfehlungsregeln (`coaching_text.py` — Lookup-Tabellen, nichts generiert)
- `literature/` — API-Clients (Semantic Scholar, OpenAlex, PubMed, CrossRef), Dedup
  (DOI + Fuzzy-Titel), Snowballing ueber Seed-Arbeiten (`seeds.py`), Themenbloecke
  (`topics.py`) — komplett separat von der Trainings-Datenhaltung
- `db.py` — gemeinsame Postgres-Connect-Funktion fuer `garmin/entries/competitions`
- `config.py` — Secrets-Aufloesung, `PHYSIO_PROFILE`, `PERSONAL_BESTS`, `ATHLETE_PROFILE`,
  `SEASON_PHASES` (siehe unten)
- `ui.py` — gemeinsames Dark-Theme-Karten-/Style-System (`st.container(key=...)` erzeugt
  CSS-Klasse `st-key-<key>`, darauf zielt injiziertes CSS)

**Datenhaltung — bewusst gesplittet:**
- `activities`, `entries`, `competitions`, `daily_metrics` liegen in **Postgres (Supabase)**
  — Streamlit Community Cloud haelt kein Dateisystem zuverlaessig ueber Redeploys, daher
  extern und persistent. Verbindungsschicht `db.py`: `psycopg2` + `RealDictCursor`, per
  `_ConnWrapper` auf die `sqlite3.Connection`-API (`execute()`/`executescript()`) gemappt,
  damit der Rest des Codes wie gegen SQLite programmiert bleibt.
- `literature.db` bleibt bewusst lokales **SQLite** (`data/literature.db`, reiner
  API-Recherche-Cache, unkritisch bei Verlust, jederzeit neu abrufbar).
- `data/training.db` ist die alte SQLite-Datei (Migrationsquelle, per
  `scripts/migrate_to_postgres.py` nach Postgres migriert), wird von der App nicht mehr gelesen.

**Secrets:** `config._get_secret()` liest ueberall zuerst `st.secrets`
(Streamlit-Cloud-Dashboard oder lokal `.streamlit/secrets.toml`), dann `.env`/Env-Var als
Fallback. Nie Klartext-Zugangsdaten im Code. COROS-Login kann auch direkt interaktiv auf
der COROS-Import-Seite erfolgen — Passwort wird nirgends gespeichert, aber (anders als beim
frueheren Garmin/garth-Client) auch kein Session-Token dauerhaft gecacht: Login ist einmal
pro App-Neustart noetig.

**Supabase-Connection:** Direkter DB-Host ist IPv6-only und schlaegt auf IPv4-only-Netzwerken
fehl. Immer den **Session Pooler** nutzen (`aws-0-<region>.pooler.supabase.com`, Port 5432,
User-Format `postgres.<projekt-ref>` mit Punkt).

## Konventionen

- Kommentare/Docstrings erklaeren durchgehend das **Warum** (Datenquelle, Formel-Referenz,
  Grund fuer eine Design-Entscheidung), nicht das Was — dieses Muster bei neuem Code
  fortsetzen, nicht mit oberflaechlichen Kommentaren verduennen.
- Analyse-Ergebnisse sind Dicts mit `reference`/`detail`-Feldern, die die verwendete
  Formel/Studie benennen (z.B. Foster 1998, Seiler 2010, Banister TRIMP, Gabbett 2016) —
  bei neuen Kennzahlen dieses Muster beibehalten, damit die UI die Herleitung anzeigen kann.
- Persoenliche/physiologische Konstanten (Bestzeiten, Ruhepuls/Maxpuls, Schwellenwerte,
  Saisonphasen) leben zentral in `config.py`, nicht verstreut im Code.
- `requirements.txt`: `streamlit==1.61.0` und `starlette==0.47.2` sind **exakt gepinnt**
  (Kommentare dort erklaeren warum — Streamlit-Verhalten bzw. ein Streamlit/Starlette-
  Kompatibilitaetsbruch) — nicht ungeprüft hochziehen.

## Bekannte Einschraenkungen

- `threshold_hr_1_estimate_bpm` (aerobe Schwelle) ist eine ungetestete Heuristik, kein
  echter Stufentest. `threshold_pace_s_per_km` ist aus zwei Tempolauf-Sessions (kein
  klassischer Laktatstufentest) abgeleitet, siehe Kommentar in `config.py`.
- Fitness/Fatigue/Form (CTL/ATL) braucht ~42 Tage Historie zum Einschwingen; bei kurzer
  Aktivitaets-Historie unterschaetzt CTL die tatsaechliche chronische Last.
- `coros/connect_client.py` und `coros/wellness_client.py` sind gegen die installierten
  Bibliotheken verifiziert (Import-Pfade/Signaturen per `inspect`, Login erreicht nachweislich
  den echten COROS-Server), aber UNGETESTET mit echten Zugangsdaten - bei Sync-Fehlern zuerst
  dort nachsehen, die inoffiziellen APIs koennen sich jederzeit aendern.
- Schlafdaten-Sync (`wellness_client.sync_sleep()`) braucht einen mobilen Login, der laut
  coros-mcp-Doku das bestehende COROS-Handy-App-Login trennen kann - deshalb in der UI
  bewusst als separate, gewarnte Aktion (siehe `pages/3_Coros_Import.py`).
- Semantic-Scholar-API rate-limitet unauthenticated Requests staerker als die anderen drei
  Literatur-Quellen — 429-Fehler werden geloggt, aber nicht blockierend behandelt.

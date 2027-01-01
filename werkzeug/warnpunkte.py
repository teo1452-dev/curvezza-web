"""
Erneuert daten/warnpunkte.tsv: Standorte fester Blitzer in neun Ländern aus OpenStreetMap, für die App Curvezza.
Läuft wöchentlich über .github/workflows/warnpunkte.yml, ohne Zusatzpakete.

  python werkzeug/warnpunkte.py [DE AT …]     alle oder einzelne Länder erneuern
  python werkzeug/warnpunkte.py --selbsttest  nur die Prüfungen testen, ohne Internet

Format: „#Datum“, „# Quelle“, dann je Land „@DE 2027-01-01“ und Zeilen „Breite⇥Länge⇥Blickrichtung“.
Antwortet der Server für ein Land nicht oder fehlen plötzlich viele Einträge, bleibt dessen alter Stand.
Endet mit Fehler (GitHub schickt dann eine E-Mail), wenn ein Land länger als 28 Tage nicht erneuert werden konnte.
"""
import datetime, pathlib, re, sys, time, urllib.parse, urllib.request

LAENDER = ["DE", "AT", "IT", "CH", "ES", "PT", "PL", "CZ", "HR"]
DATEI = pathlib.Path(__file__).resolve().parents[1] / "daten" / "warnpunkte.tsv"
SERVER = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
QUELLE = "# Feste Blitzer. Daten © OpenStreetMap-Mitwirkende, Open Database License (ODbL) 1.0, openstreetmap.org/copyright"
MINDESTENS, ZU_ALT, RUNDEN = 0.7, 28, 6


def lesen(text):
    """Land → (Datum, Zeilen)"""
    land, r = None, {}
    for z in text.splitlines():
        if z.startswith("@"): land, datum = z[1:].split(); r[land] = (datum, [])
        elif land and z and z[0] != "#": r[land][1].append(z)
    return r


def schreiben(stand, heute):
    z = [f"#{heute}", QUELLE]
    for l in LAENDER:
        if l in stand: z += [f"@{l} {stand[l][0]}", *stand[l][1]]
    return "\n".join(z) + "\n"


def saubern(antwort):
    """Zeilen der Serverantwort; None bei Fehlerseite oder unbrauchbarem Inhalt."""
    if "<html" in antwort or "<?xml" in antwort: return None
    out = set()
    for z in antwort.splitlines():
        p = (z.split("\t") + ["", ""])[:3]
        try: out.add(f"{float(p[0]):.5f}\t{float(p[1]):.5f}\t{re.sub(r'[^0-9A-Za-z;.+-]', '', p[2])}".rstrip())
        except ValueError:
            if z.strip(): return None
    return sorted(out) or None


def uebernehmen(alt, neu): return bool(neu) and len(neu) >= MINDESTENS * len(alt)


def holen(land):
    q = f'[out:csv(::lat,::lon,direction;false;"\\t")][timeout:120];area["ISO3166-1"="{land}"][admin_level=2]->.a;node[highway=speed_camera](area.a);out;'
    for runde in range(RUNDEN):
        for s in SERVER:
            try:
                r = urllib.request.Request(s, urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "weekly-osm-export/1.0"})
                if neu := saubern(urllib.request.urlopen(r, timeout=130).read().decode("utf-8")): return neu
                print(f"{land}: Server überlastet", flush=True)
            except Exception as e: print(f"{land}: {str(e)[:80]}", flush=True)
            time.sleep(10 * (runde + 1))
    return None


def main(laender):
    heute = datetime.date.today(); stand = lesen(DATEI.read_text(encoding="utf-8")) if DATEI.exists() else {}; geaendert = False
    for l in laender:
        alt = stand.get(l, ("2000-01-01", []))[1]; neu = holen(l)
        if neu and uebernehmen(alt, neu): stand[l] = (str(heute), neu); geaendert = True; print(f"{l}: {len(alt)} → {len(neu)}", flush=True)
        else: print(f"{l}: alter Stand bleibt ({len(alt)}, geliefert {len(neu or [])})", flush=True)
        time.sleep(5)  # Server schonen
    if geaendert: DATEI.parent.mkdir(exist_ok=True); DATEI.write_text(schreiben(stand, heute), encoding="utf-8", newline="\n")
    alt = [l for l in LAENDER if l not in stand or (heute - datetime.date.fromisoformat(stand[l][0])).days > ZU_ALT]
    if alt: print("Zu alt oder fehlend: " + ", ".join(alt)); return 1
    return 0


def selbsttest():
    assert saubern("48.1\t11.2\t210;360\n48.2\t11.3\t\n") == ["48.10000\t11.20000\t210;360", "48.20000\t11.30000"]
    assert saubern('<?xml version="1.0"?><html>busy</html>') is None and saubern("") is None and saubern("48.1\t11.2\nruntime error") is None
    assert uebernehmen(["x"] * 100, ["x"] * 71) and not uebernehmen(["x"] * 100, ["x"] * 60) and not uebernehmen([], None)
    s = {"DE": ("2027-01-01", ["48.1\t11.2"]), "AT": ("2026-12-01", ["47.1\t12.2\t90"])}
    assert lesen(schreiben(s, "2027-01-08")) == s
    print("Selbsttest bestanden")


if __name__ == "__main__":
    if "--selbsttest" in sys.argv: selbsttest()
    else: sys.exit(main(sys.argv[1:] or LAENDER))

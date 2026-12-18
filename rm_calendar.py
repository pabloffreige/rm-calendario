#!/usr/bin/env python3
"""
Genera docs/realmadrid.ics con los partidos del primer equipo masculino del
Real Madrid cuya fecha y hora ya están confirmadas en realmadrid.com.

Fuente: el mismo endpoint JSON que usa el calendario de realmadrid.com.
Solo usa la librería estándar de Python (no hay que instalar nada).

Salidas:
  docs/realmadrid.ics   el calendario al que se suscribe el iPhone
  docs/last_run.txt     fecha de la última ejecución y resumen
  warnings.txt          solo si hay algo que revisar (provoca aviso en GitHub)
"""
import datetime as dt
import hashlib
import json
import sys
import unicodedata
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
ICS_PATH = DOCS / "realmadrid.ics"
LAST_RUN_PATH = DOCS / "last_run.txt"
WARNINGS_PATH = ROOT / "warnings.txt"

ENDPOINT = (
    "https://publish.realmadrid.com/graphql/execute.json/realmadridmastersite/"
    "diaryV2%3BfromDate={frm}T00:00:00.000Z%3BtoDate={to}T23:59:00.000Z"
    "%3Balang=/content/dam/portals/realmadrid-com/es-es/sports/football/"
)
FIRST_TEAM_TAG = "realmadrid-com:sports/futbol/primer-equipo-masculino"

# Competiciones incluidas: slug de la web -> sigla en el título del evento.
# Para las que aún no han aparecido esta temporada, también se reconoce por nombre.
COMPETITIONS = {
    "la-liga": "LIGA",
    "champions-league": "UCL",
    "copa-del-rey": "CR",
    "supercopa-de-espana": "SCE",
    "supercopa-de-europa": "SCU",
    "uefa-super-cup": "SCU",
    "mundial-de-clubes": "MDC",
    "fifa-club-world-cup": "MDC",
    "club-world-cup": "MDC",
}
COMPETITION_NAME_KEYWORDS = [  # (texto en el nombre, sigla), en minúsculas y sin tildes
    ("copa del rey", "CR"),
    ("supercopa de espana", "SCE"),
    ("supercopa de europa", "SCU"),
    ("super cup", "SCU"),
    ("supercup", "SCU"),
    ("mundial de clubes", "MDC"),
    ("club world cup", "MDC"),
    ("champions league", "UCL"),
    ("la liga", "LIGA"),
    ("laliga", "LIGA"),
]
# Competiciones del primer equipo que se ignoran a propósito (no generan aviso).
IGNORED_COMPETITION_HINTS = ["amistoso", "soccer-champions-tour", "trofeo", "friendly"]

MATCH_DURATION = dt.timedelta(hours=2)
ALARM_BEFORE = "-PT1H"


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def season_window(today: dt.date):
    """Desde el 1 de julio de la temporada en curso hasta el 15 de agosto siguiente."""
    start_year = today.year if today.month >= 7 else today.year - 1
    return dt.date(start_year, 7, 1), dt.date(start_year + 1, 8, 15)


def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (rm-calendario; uso personal)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def collect_matches(obj, out):
    """Recorre el JSON y recoge cualquier objeto con forma de partido."""
    if isinstance(obj, dict):
        if "homeTeam" in obj and "awayTeam" in obj and "dateTime" in obj:
            out.append(obj)
        for v in obj.values():
            collect_matches(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect_matches(v, out)
    return out


def competition_code(comp: dict):
    slug = (comp.get("slug") or "").lower()
    name = strip_accents((comp.get("name") or "").lower())
    if slug in COMPETITIONS:
        return COMPETITIONS[slug]
    for kw, code in COMPETITION_NAME_KEYWORDS:
        if kw in name or kw.replace(" ", "-") in slug:
            return code
    return None


def norm(s: str) -> str:
    return " ".join(strip_accents(s).lower().replace(".", " ").replace("-", " ").split())


def load_teams(path: Path) -> dict:
    """Devuelve {nombre_normalizado: {"sigla":..., "estadio":...}} incluyendo alias."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    index = {}
    for name, info in raw.items():
        if name.startswith("_"):
            continue
        for n in [name] + list(info.get("alias") or []):
            index[norm(n)] = info
    return index


def team_info(name: str, teams: dict):
    return teams.get(norm(name))


VENUE_STOPWORDS = {
    "estadio", "estadi", "estadium", "stadium", "stadio", "stade", "stadion", "stadyumu", "arena", "park",
    "campo", "campos", "sport", "municipal", "nuevo", "new", "the", "de", "del", "la", "el", "los", "las",
}


def venue_words(name: str) -> set:
    return {w for w in norm(name).split() if len(w) >= 4 and w not in VENUE_STOPWORDS}


def choose_venue(web_venue: str, home_stadium):
    """
    Nombre corto del JSON si el partido es en el campo del equipo local;
    nombre de la web si es en sede neutral (finales, Supercopa, Shakhtar...) o el local no tiene estadio en el JSON.
    """
    if not home_stadium:
        return web_venue
    if not web_venue:
        return home_stadium
    if venue_words(web_venue) & venue_words(home_stadium):
        return home_stadium
    return web_venue


def team_code(name: str, teams: dict, warnings: list):
    info = team_info(name, teams)
    if info:
        return info["sigla"]
    plain = strip_accents(name)
    # Sigla provisional: primera palabra significativa, 3 letras.
    skip = {"real", "club", "cf", "fc", "cd", "ud", "sd", "rc", "rcd", "ca", "de", "del", "la", "el"}
    words = [w for w in plain.replace(".", " ").split() if w.lower() not in skip] or plain.split()
    guess = (words[0][:3] if words else "XXX").upper()
    warnings.append(f"Equipo sin sigla en teams.json: '{name}' (uso provisional '{guess}')")
    return guess


def ics_escape(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line: str) -> str:
    """Corta líneas a 75 octetos como pide RFC 5545."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    parts, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        limit = 75 if not parts else 74
        if len(cur) + len(b) > limit:
            parts.append(cur.decode("utf-8"))
            cur = b""
        cur += b
    parts.append(cur.decode("utf-8"))
    return "\r\n ".join(parts)


def build_events(items, codes, warnings):
    events, seen = [], set()
    for m in items:
        tags = (m.get("squad") or {}).get("tag") or []
        if FIRST_TEAM_TAG not in tags:
            continue
        comp = m.get("competition") or {}
        code = competition_code(comp)
        if code is None:
            hint = f"{comp.get('slug')} {comp.get('name')}".lower()
            if not any(h in hint for h in IGNORED_COMPETITION_HINTS):
                warnings.append(
                    f"Competición no reconocida (no incluida): slug='{comp.get('slug')}' nombre='{comp.get('name')}'"
                )
            continue
        if not m.get("isScheduled"):
            continue  # fecha y hora por confirmar: se recogerá en una ejecución posterior
        if (m.get("status") or "").lower() in {"cancelled", "canceled", "postponed", "suspended"}:
            continue

        start = dt.datetime.strptime(m["dateTime"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
        home = m["homeTeam"]["name"]
        away = m["awayTeam"]["name"]
        summary = f"{team_code(home, codes, warnings)} - {team_code(away, codes, warnings)} | {code}"
        web_venue = (m.get("venue") or {}).get("name") or ""
        venue = choose_venue(web_venue, (team_info(home, codes) or {}).get("estadio"))

        week = m.get("week")
        desc_parts = [f"{home} - {away}", comp.get("name") or code]
        if week:
            desc_parts.append(f"Jornada {week}" if str(week).isdigit() else str(week))
        if venue:
            desc_parts.append(venue)

        uid_src = m.get("_path") or m.get("slug") or f"{home}-{away}-{m['dateTime']}"
        uid = hashlib.sha1(uid_src.encode("utf-8")).hexdigest()[:20] + "@rm-calendario"
        if uid in seen:
            continue
        seen.add(uid)
        events.append(
            {
                "uid": uid,
                "start": start,
                "end": start + MATCH_DURATION,
                "summary": summary,
                "location": venue,
                "description": "\n".join(desc_parts),
            }
        )
    events.sort(key=lambda e: e["start"])
    return events


def render_ics(events, now):
    fmt = "%Y%m%dT%H%M%SZ"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//rm-calendario//ES",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Real Madrid",
        "X-WR-CALDESC:Partidos del primer equipo con fecha y hora confirmadas (fuente: realmadrid.com)",
        "X-WR-TIMEZONE:Europe/Madrid",
        "REFRESH-INTERVAL;VALUE=DURATION:PT12H",
        "X-PUBLISHED-TTL:PT12H",
    ]
    for e in events:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{e['uid']}",
            f"DTSTAMP:{now.strftime(fmt)}",
            f"DTSTART:{e['start'].strftime(fmt)}",
            f"DTEND:{e['end'].strftime(fmt)}",
            f"SUMMARY:{ics_escape(e['summary'])}",
            f"LOCATION:{ics_escape(e['location'])}",
            f"DESCRIPTION:{ics_escape(e['description'])}",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{ics_escape(e['summary'])}",
            f"TRIGGER:{ALARM_BEFORE}",
            "END:VALARM",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n"


def main():
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    frm, to = season_window(now.date())
    url = ENDPOINT.format(frm=frm.isoformat(), to=to.isoformat())
    codes = load_teams(ROOT / "teams.json")
    warnings = []

    try:
        data = fetch_json(url)
    except Exception as exc:  # la web no responde o ha cambiado la URL
        print(f"ERROR: no se pudo descargar el calendario: {exc}")
        sys.exit(1)

    items = collect_matches(data, [])
    first_team = [m for m in items if FIRST_TEAM_TAG in ((m.get("squad") or {}).get("tag") or [])]

    # Controles de formato: si la web cambia, fallamos en vez de publicar un calendario vacío.
    if not items:
        print("ERROR: la respuesta no contiene partidos. Puede que haya cambiado el formato de la web.")
        sys.exit(1)
    if not first_team:
        print("ERROR: no hay partidos del primer equipo masculino. Puede que haya cambiado la etiqueta del equipo.")
        sys.exit(1)
    required = ["dateTime", "isScheduled", "competition", "venue"]
    missing = sorted({k for m in first_team for k in required if k not in m})
    if missing:
        print(f"ERROR: faltan campos esperados en los partidos: {missing}. Ha cambiado el formato de la web.")
        sys.exit(1)

    events = build_events(items, codes, warnings)
    if not events:
        print("ERROR: ningún partido confirmado en las competiciones elegidas. Revisa si ha cambiado el formato.")
        sys.exit(1)

    DOCS.mkdir(exist_ok=True)
    new_ics = render_ics(events, now)
    old_ics = ICS_PATH.read_text(encoding="utf-8") if ICS_PATH.exists() else ""

    def strip_stamp(s):  # DTSTAMP cambia en cada ejecución; no cuenta como cambio real
        return "\n".join(l for l in s.splitlines() if not l.startswith("DTSTAMP:"))

    changed = strip_stamp(new_ics) != strip_stamp(old_ics)
    if changed:
        ICS_PATH.write_text(new_ics, encoding="utf-8", newline="")

    upcoming = [e for e in events if e["start"] >= now]
    furthest = events[-1]["start"].astimezone(dt.timezone(dt.timedelta(hours=1)))
    summary = [
        f"Última ejecución: {now.isoformat()}",
        f"Partidos en el calendario: {len(events)} ({len(upcoming)} próximos)",
        f"Partido confirmado más lejano: {events[-1]['summary']} ({furthest:%d/%m/%Y})",
        f"Calendario modificado en esta ejecución: {'sí' if changed else 'no'}",
    ]
    LAST_RUN_PATH.write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("\n".join(summary))

    if warnings:
        unique = list(dict.fromkeys(warnings))
        WARNINGS_PATH.write_text("\n".join(unique) + "\n", encoding="utf-8")
        print("\nAVISOS:\n" + "\n".join(unique))
    elif WARNINGS_PATH.exists():
        WARNINGS_PATH.unlink()


if __name__ == "__main__":
    main()

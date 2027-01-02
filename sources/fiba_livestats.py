"""Adaptador de FIBA LiveStats (Genius Sports): el JSON público de cada partido.

Para qué: las federaciones de Uruguay (FUBB), Chile (FEBACHILE) y Venezuela (SPB) cargan sus partidos
en FIBA LiveStats, el mismo sistema que captura la LNB. Cada partido tiene un JSON en
`/data/<id>/data.json` con box score de los dos equipos, parciales, mapa de tiro y play-by-play.
Sondeo del 9-dic-2026: responde sin clave y el host no publica robots.txt (404).

Lo devuelve en el mismo modelo que la LNB (`sources.lnb.MatchData`), con los tipos de jugada de la LNB,
así el validador del play-by-play y todos los cálculos de la temporada sirven igual. Licencia: el dato
es de Genius Sports y la federación, como el de la LNB: el crudo va solo al dataset privado y se
publican derivados con atribución (docs/plan-escala-conmebol.md).
"""

from __future__ import annotations

import re
import unicodedata
import zlib
from datetime import datetime
from typing import Any, Literal
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup

from sources.http_client import PoliteClient
from sources.lnb import FixtureGame, MatchData, ParseError, PbpEvent, PeriodScore, PlayerLine, Shot, TeamBox

SOURCE = "fiba_livestats"
BASE_URL = "https://fibalivestats.dcd.shared.geniussports.com"
HOSTED_URL = "https://hosted.dcd.shared.geniussports.com"

# Liga -> (organización en Genius Sports, nombre de la competición de cada temporada). La temporada en
# curso es la competición de id más alto cuyo nombre encaja: no hay que tocar el código cada año. Las
# pasadas se eligen por el primer año del nombre.
# Chile (fdbch) no tiene todavía una «LNB 2026»: la 2025 figura con el nombre del sponsor.
LEAGUES = {
    "lub": (
        "fubb",
        re.compile(r"^(LUB (\d\d/\d\d|\d{4}/\d{4})|Liga Uruguaya de Basquetbol \d{4}([-/]\d{4})?)$"),
    ),
    "spb": ("spb", re.compile(r"^SPB ?\d{4}$")),
}
_MONTHS = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9,
           "sept": 9, "oct": 10, "nov": 11, "dic": 12}  # fmt: skip

# (actionType, éxito) -> tipo de jugada de la LNB. Lo que no está acá va como ACTIONTYPE-SUBTYPE.
_EVENTS = {
    ("2pt", 1): "CANASTA-2P",
    ("2pt", 0): "TIRO2-FALLADO",
    ("3pt", 1): "CANASTA-3P",
    ("3pt", 0): "TIRO3-FALLADO",
    ("freethrow", 1): "CANASTA-1P",
    ("freethrow", 0): "TIRO1-FALLADO",
    ("assist", 1): "ASISTENCIA",
    ("steal", 1): "RECUPERACION",
    ("turnover", 1): "PERDIDA",
    ("block", 1): "TAPON-COMETIDO",
    ("foul", 1): "FALTA-COMETIDA",
    ("foulon", 1): "FALTA-RECIBIDA",
    ("timeout", 1): "TIEMPO-MUERTO-SOLICITADO",
}


def data_url(game_id: int | str) -> str:
    return f"{BASE_URL}/data/{game_id}/data.json"


def stable_id(*parts: str) -> str:
    """Id numérico estable para un nombre: el JSON solo trae el número del jugador en ese partido.

    shortcut: dos jugadores con el mismo nombre en el mismo equipo se mezclan; si pasa, sumar la fecha
    de nacimiento de la ficha del jugador.
    """
    key = "|".join(re.sub(r"\s+", " ", p).strip().upper() for p in parts)
    return str(zlib.crc32(key.encode("utf-8")))


def _seconds(text: object) -> int:
    match = re.fullmatch(r"(\d+):(\d{2})", str(text or "0:00"))
    return int(match.group(1)) * 60 + int(match.group(2)) if match else 0


def _line(raw: dict[str, Any], prefix: str, *, pid: str, name: str, started: bool, seconds: int,
          shirt: int | None) -> PlayerLine:  # fmt: skip
    def g(key: str) -> int:
        return round(float(raw.get(f"{prefix}{key}") or 0))

    return PlayerLine(
        source_player_id=pid,
        name=name,
        shirt_number=shirt,
        started=started,
        seconds=seconds,
        pts=g("sPoints"),
        fg2m=g("sTwoPointersMade"),
        fg2a=g("sTwoPointersAttempted"),
        fg3m=g("sThreePointersMade"),
        fg3a=g("sThreePointersAttempted"),
        ftm=g("sFreeThrowsMade"),
        fta=g("sFreeThrowsAttempted"),
        orb=g("sReboundsOffensive"),
        drb=g("sReboundsDefensive"),
        ast=g("sAssists"),
        stl=g("sSteals"),
        tov=g("sTurnovers"),
        blk=g("sBlocks"),
        blk_against=g("sBlocksReceived"),
        pf=g("sFoulsPersonal"),
        pf_drawn=g("sFoulsOn"),
        efficiency=g("eff_1"),
        plus_minus=g("sPlusMinusPoints"),
    )


def _team(tm: dict[str, Any]) -> tuple[TeamBox, dict[str, str]]:
    """Box score de un equipo y el mapa número del partido (pno) -> id estable del jugador."""
    name = str(tm["name"]).strip()
    team_id = int(stable_id(name))
    pno_to_id: dict[str, str] = {}
    players = []
    for pno, raw in (tm.get("pl") or {}).items():
        full = f"{raw.get('firstName', '')} {raw.get('familyName', '')}".strip()
        pid = stable_id(name, full)
        pno_to_id[str(pno)] = pid
        shirt = str(raw.get("shirtNumber", ""))
        players.append(
            _line(raw, "", pid=pid, name=full or str(raw.get("name", "")), started=bool(raw.get("starter")),
                  seconds=_seconds(raw.get("sMinutes")), shirt=int(shirt) if shirt.isdigit() else None)
        )  # fmt: skip
    # Como la fila «Totales» de la LNB: la duración del partido (minutos de los cinco / 5).
    totals = _line(tm, "tot_", pid="0", name="Totales", started=False,
                   seconds=round(sum(p.seconds for p in players) / 5), shirt=None)  # fmt: skip
    return TeamBox(club_id=team_id, team_id=team_id, name=name, coach=tm.get("coach") or None,
                   players=players, totals=totals), pno_to_id  # fmt: skip


def _periods(home: dict[str, Any], away: dict[str, Any]) -> list[PeriodScore]:
    numbers = sorted(int(m.group(1)) for k in home if (m := re.fullmatch(r"p(\d+)_score", k)))
    periods = [PeriodScore(period=n, home_points=home[f"p{n}_score"], away_points=away[f"p{n}_score"])
               for n in numbers]  # fmt: skip
    # Suplementarios: lo que falta para el resultado final, en un solo período (el JSON no los separa).
    extra_home = int(home["score"]) - sum(p.home_points for p in periods)
    extra_away = int(away["score"]) - sum(p.away_points for p in periods)
    if extra_home or extra_away:
        periods.append(PeriodScore(period=len(periods) + 1, home_points=extra_home, away_points=extra_away))
    return periods


def _period(number: object, kind: object) -> int:
    """El suplementario viene como período 1, 2… de tipo OVERTIME: acá es el 5, 6…"""
    return int(str(number or 0)) + (4 if kind == "OVERTIME" else 0)


def _order(raw: dict[str, Any]) -> tuple[int, bool, int]:
    """Orden por reloj: el JSON deja fuera de lugar las jugadas que se anotaron tarde."""
    action, sub = raw.get("actionType"), raw.get("subType")
    end = (action, sub) in (("period", "end"), ("game", "end"))
    return _period(raw.get("period"), raw.get("periodType")), end, -_seconds(raw.get("gt"))


def _events(pbp: list[dict[str, Any]], ids: dict[str, dict[str, str]], starters: dict[str, set[str]],
            period_s: int) -> list[PbpEvent]:  # fmt: skip
    """Jugadas en orden cronológico con los tipos de la LNB.

    La LNB «hace entrar» a los cinco de cada equipo al empezar cada período y no tiene salidas al final;
    FIBA LiveStats solo registra los cambios. Para que el validador sirva igual, se agregan esas
    entradas con los que estaban en cancha.
    """
    sides = {"1": "local", "2": "visitante"}
    on_court = {side: set(players) for side, players in starters.items()}
    events: list[PbpEvent] = []
    current = 0

    def add(**fields: Any) -> None:
        events.append(PbpEvent(seq=len(events), **fields))

    # El JSON lista de la más nueva a la más vieja; a igual reloj se respeta ese orden.
    for raw in sorted(reversed(pbp), key=_order):
        action, sub = str(raw.get("actionType", "")), str(raw.get("subType", ""))
        period = _period(raw.get("period"), raw.get("periodType")) or None
        if period and period != current:
            # Período nuevo (el JSON no siempre trae «period start»): entran los que estaban en cancha.
            current = period
            length = period_s if period <= 4 else 300
            for court_side, players in on_court.items():
                for player_id in sorted(players):
                    add(side=court_side, event_type="CAMBIO-JUGADOR-ENTRA", source_player_id=player_id,
                        period=period, clock_s=length, score_home=None, score_away=None)  # fmt: skip
        if action == "period" and sub == "start":
            continue
        if (action, sub) in (("period", "end"), ("game", "end")):  # el último período cierra con «game end»
            add(side=None, event_type="FINAL-PERIODO", source_player_id=None, period=period, clock_s=0,
                score_home=raw.get("s1"), score_away=raw.get("s2"))  # fmt: skip
            continue
        side = sides.get(str(raw.get("tno")))
        if side is None or not current:
            continue  # inicio y fin del partido, salto inicial: sin equipo
        pid = ids[side].get(str(raw.get("pno"))) if raw.get("pno") else None
        if action == "substitution" and pid:
            (on_court[side].add if sub == "in" else on_court[side].discard)(pid)
            event_type = "CAMBIO-JUGADOR-ENTRA" if sub == "in" else "CAMBIO-JUGADOR-SALE"
        elif action == "rebound":
            event_type = "REBOTE-OFENSIVO" if sub == "offensive" else "REBOTE-DEFENSIVO"
        else:
            fallback = re.sub(r"[^A-Z0-9]+", "-", f"{action}-{sub}".upper()).strip("-") or "OTRO"
            event_type = _EVENTS.get((action, 1 if raw.get("success") else 0), fallback)
        length = period_s if current <= 4 else 300
        add(side=side, event_type=event_type, source_player_id=pid, period=current,
            clock_s=min(_seconds(raw.get("gt")), length), score_home=raw.get("s1"),
            score_away=raw.get("s2"))  # fmt: skip
        if event_type == "TAPON-COMETIDO":
            # El bloqueado no tiene jugada propia: es el último tiro errado del rival.
            blocked = next(
                (
                    e
                    for e in reversed(events[:-1])
                    if e.side not in (side, None) and e.event_type.startswith("TIRO")
                ),
                None,
            )
            if blocked is not None:
                add(side=blocked.side, event_type="TAPON-RECIBIDO", source_player_id=blocked.source_player_id,
                    period=current, clock_s=events[-1].clock_s, score_home=None, score_away=None)  # fmt: skip
    return events


def parse_match(payload: object) -> MatchData:
    if not isinstance(payload, dict) or not isinstance(payload.get("tm"), dict):
        raise ParseError("el JSON de FIBA LiveStats no trae 'tm'")
    try:
        home_raw, away_raw = payload["tm"]["1"], payload["tm"]["2"]
        home, home_ids = _team(home_raw)
        away, away_ids = _team(away_raw)
        starters = {
            "local": {p.source_player_id for p in home.players if p.started},
            "visitante": {p.source_player_id for p in away.players if p.started},
        }
        values: dict[str, Literal[2, 3]] = {"2pt": 2, "3pt": 3}
        shots = [
            Shot(
                team_id=box.team_id,
                source_player_id=ids.get(str(s.get("pno"))),
                period=_period(s["per"], s.get("perType")),
                shot_value=values[s["actionType"]],
                made=bool(s["r"]),
                x_pct=float(s["x"]),
                y_pct=float(s["y"]),
                zone=None,
            )
            for raw, box, ids in ((home_raw, home, home_ids), (away_raw, away, away_ids))
            for s in raw.get("shot") or []
            if s.get("actionType") in values
        ]
        period_s = int(payload.get("periodLengthREGULAR") or 10) * 60
        events = _events(
            payload.get("pbp") or [], {"local": home_ids, "visitante": away_ids}, starters, period_s
        )
        return MatchData(
            home=home, away=away, periods=_periods(home_raw, away_raw), shots=shots, events=events
        )
    except (KeyError, TypeError, ValueError) as exc:  # ValueError incluye ValidationError
        raise ParseError(f"partido de FIBA LiveStats con forma inesperada: {exc!r}") from exc


# --- Fixture (páginas públicas de la competición) ------------------------------------------------


def _start_year(name: str) -> int:
    """«LUB 26/27» -> 2026; «Liga Uruguaya de Basquetbol 2018-2019» -> 2018; «SPB2026» -> 2026."""
    digits = re.findall(r"\d{4}|\d\d", name)[0]
    return int(digits) if len(digits) == 4 else 2000 + int(digits)


def current_competition(html: str, league: str, year: int | None = None) -> int:
    """Id de la competición de la temporada en curso (o de la que empieza en `year`), del desplegable."""
    pattern = LEAGUES[league][1]
    found = [(int(cid), name.strip())
             for cid, name in re.findall(r'competition/(\d+)/schedule"\s*>([^<]+)<', html)
             if pattern.match(name.strip())]  # fmt: skip
    if year is not None:
        found = [(cid, name) for cid, name in found if _start_year(name) == year]
        # «…2010» y «…2010-2011» conviven en el desplegable: vale la que nombra los dos años.
        found = [(cid, name) for cid, name in found if re.search(r"\d[-/]\d", name)] or found
    if not found:
        raise ParseError(f"{league}: sin competición en el fixture" + (f" para {year}" if year else ""))
    return max(cid for cid, _ in found)


def _played_at(text: str) -> datetime:
    match = re.search(r"(\d{1,2}) (\w+)\.? (\d{4}) (\d{1,2}):(\d{2})", text)
    if not match or match.group(2).lower() not in _MONTHS:
        raise ParseError(f"fixture: fecha ilegible {text!r}")
    day, month, year, hour, minute = match.groups()
    return datetime(int(year), _MONTHS[month.lower()], int(day), int(hour), int(minute))


def parse_schedule(html: str, league: str) -> list[FixtureGame]:
    """Los partidos terminados de una competición (los que no terminaron no tienen box score final)."""
    games = []
    for row in BeautifulSoup(html, "html.parser").select("div.match-wrap.STATUS_COMPLETE"):
        game_id = str(row.get("id", "")).removeprefix("extfix_")
        names = [n.get_text(strip=True) for n in row.select(".team-name-full")]
        scores = [s.get_text(strip=True) for s in row.select(".fake-cell")]
        when = row.select_one(".match-time span")
        if not game_id.isdigit() or len(names) != 2 or len(scores) < 2 or when is None:
            raise ParseError(f"fixture: fila ilegible {game_id!r}")
        if not any(scores[:2]):  # «terminado» sin resultado (Trouville-Atenas, LUB 2013): no hay dato
            continue
        home, away = names
        games.append(
            FixtureGame(
                source_game_id=f"fls-{game_id:0>6}", played_at=_played_at(when.get_text(" ", strip=True)),
                home_name=home, away_name=away,
                home_team_id=int(stable_id(home)), away_team_id=int(stable_id(away)),  # como en _team
                home_route=_route(home), away_route=_route(away),
                home_points=int(scores[0]), away_points=int(scores[1]), league=league,
            )
        )  # fmt: skip
    return sorted(games, key=lambda g: g.played_at)


def _route(name: str) -> str:
    plain = unicodedata.normalize("NFD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or "equipo"


def fetch_schedule(client: PoliteClient, league: str, year: int | None = None) -> list[FixtureGame]:
    """Partidos terminados de la temporada en curso (o la de `year`): toda la competición, sin ventana."""
    org = LEAGUES[league][0]
    index = client.get(f"{HOSTED_URL}/{org}/es/schedule", use_cache=False)
    if index.status != 200:
        raise ParseError(f"fixture {league}: HTTP {index.status}")
    competition = current_competition(index.text(), league, year)
    url = f"{HOSTED_URL}/{org}/es/competition/{competition}/schedule"

    def page(params: dict[str, str] | None = None) -> str:
        result = client.get(url, params=params, use_cache=False)
        if result.status != 200:
            raise ParseError(f"fixture {league}: HTTP {result.status}")
        return result.text()

    html = page()
    # La página muestra una sola fase (la última): la temporada se arma fase por fase.
    phases = phase_names(html)
    if not phases:
        return parse_schedule(html, league)
    pages = (page({"phaseName": name}) for name in phases)
    games = {g.source_game_id: g for text in pages for g in parse_schedule(text, league)}
    return sorted(games.values(), key=lambda g: g.played_at)


def phase_names(html: str) -> list[str]:
    """Las fases del menú de una competición (fase regular, playoffs…)."""
    links = BeautifulSoup(html, "html.parser").select('a[href*="/schedule?phaseName="]')
    queries = (parse_qs(urlsplit(str(a["href"])).query) for a in links)
    return list(dict.fromkeys(q["phaseName"][0] for q in queries if "phaseName" in q))

"""NBB (Brasil, primera), del sitio oficial de la Liga Nacional de Basquete (lnb.com.br).

Sondeo del 24-dic-2026: robots.txt permite todo a `User-agent: *` (señales: `ai-train=no`,
`use=reference`; bloquea a los rastreadores de IA por nombre). La tabla de jogos trae la temporada
entera y cada partido tiene el JSON público que usa su propia página. El dato es de la LNB: el crudo
va solo al dataset privado y se publican derivados con atribución.

El JSON no trae tapones recibidos: `blk_against` queda en None.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from sources.fiba_livestats import _events, _route, _seconds, stable_id
from sources.http_client import PoliteClient
from sources.lnb import FixtureGame, MatchData, ParseError, PeriodScore, PlayerLine, Shot, TeamBox

SOURCE = "lnb_brasil"
BASE_URL = "https://lnb.com.br"
CODE = "bra-nbb"
LEAGUES = {CODE: {"country": "BRA", "competition_uid": CODE, "name": "NBB", "calendar_year": False}}

# tipo de jugada del sitio -> (acción, subtipo, éxito) como las nombra FIBA LiveStats.
_ACTIONS = {
    "A2C": ("2pt", "", 1), "ENT": ("2pt", "", 1), "A2E": ("2pt", "", 0),
    "A3C": ("3pt", "", 1), "A3E": ("3pt", "", 0),
    "LLC": ("freethrow", "", 1), "LLE": ("freethrow", "", 0),
    "REO": ("rebound", "offensive", 1), "ROE": ("rebound", "offensive", 1),
    "RED": ("rebound", "defensive", 1), "RDE": ("rebound", "defensive", 1),
    "ASS": ("assist", "", 1), "BOR": ("steal", "", 1), "TOC": ("block", "", 1),
    "ERR": ("turnover", "", 1), "V24": ("turnover", "", 1), "VVC": ("turnover", "", 1),
    "VIA": ("turnover", "", 1),
    "FAC": ("foul", "", 1), "FAO": ("foul", "", 1), "FAT": ("foul", "", 1), "FAR": ("foulon", "", 1),
    "TET": ("timeout", "", 1), "SBE": ("substitution", "in", 1), "SBS": ("substitution", "out", 1),
    "IQU": ("period", "start", 1), "FIQ": ("period", "end", 1),
}  # fmt: skip


class _Line(PlayerLine):
    blk_against: int | None = None  # type: ignore[assignment]  # la fuente no lo publica


def parse_table(html: str, season: int) -> list[FixtureGame]:
    """Los partidos con resultado de la tabla de jogos."""
    games = []
    for row in BeautifulSoup(html, "html.parser").select("tbody tr"):
        score = [s.get_text(strip=True) for s in row.select(".score_value .home, .score_value .away")]
        if len(score) != 2 or not all(s.isdigit() for s in score) or score[0] == score[1]:
            continue  # sin jugar (o 0 a 0)
        try:
            home, away = (
                row.select(f".{c}_team_value .team-shortname")[0].get_text(strip=True)
                for c in ("home", "visitor")
            )
            when = row.select("td.date_value.show-for-medium")[0].get_text(" ", strip=True)
            game_id = int(str(row.select("[data-real-id]")[0]["data-real-id"]))
            games.append(
                FixtureGame(
                    source_game_id=f"nbb-jogo-{game_id}",
                    played_at=datetime.strptime(" ".join(when.split()), "%d/%m/%Y %H:%M"),
                    home_name=home, away_name=away,
                    home_team_id=int(stable_id(home)), away_team_id=int(stable_id(away)),
                    home_route=_route(home), away_route=_route(away),
                    home_points=int(score[0]), away_points=int(score[1]), league=CODE,
                )
            )  # fmt: skip
        except (IndexError, KeyError, ValueError) as exc:
            raise ParseError(f"tabla de la NBB {season}: fila ilegible ({exc!r})") from exc
    return sorted(games, key=lambda g: g.played_at)


def fetch_season(client: PoliteClient, league: str, season: int) -> list[FixtureGame]:
    """`season` es el año en que empieza: 2026 es la 2026/2027."""
    url = f"{BASE_URL}/nbb/tabela-de-jogos/"
    page = client.get(url, use_cache=False)
    if page.status != 200:
        raise ParseError(f"tabla de la NBB: HTTP {page.status}")
    soup = BeautifulSoup(page.text(), "html.parser")
    label = f"NBB {season}/{season + 1}"
    found = [
        box
        for box in soup.select('input[name="season[]"]')
        if (tag := soup.select_one(f'label[for="{box.get("id")}"]')) and tag.get_text(strip=True) == label
    ]
    if not found:
        raise ParseError(f"tabla de la NBB: no está la temporada {label}")
    if not found[0].has_attr("checked"):
        page = client.get(url, params={"season[]": str(found[0]["value"])}, use_cache=False)
        if page.status != 200:
            raise ParseError(f"tabla de la NBB {season}: HTTP {page.status}")
    return parse_table(page.text(), season)


def _line(raw: dict[str, Any], *, pid: str, name: str, shirt: int | None, started: bool,
          seconds: int) -> _Line:  # fmt: skip
    def total(key: str) -> str:
        return str(raw[key][0])  # [total, 1º, 2º, 3º, 4º cuarto]

    def number(key: str) -> int:
        return int(total(key).split()[0].split("/")[0])

    def made(key: str) -> tuple[int, int]:
        done, tried = total(key).split()[0].split("/")
        return int(done), int(tried)

    orb, drb = total("reb").split("+")
    fg2, fg3, ft = made("p2"), made("p3"), made("ll")
    return _Line(
        source_player_id=pid, name=name, shirt_number=shirt, started=started, seconds=seconds,
        pts=number("pontos"), fg2m=fg2[0], fg2a=fg2[1], fg3m=fg3[0], fg3a=fg3[1], ftm=ft[0], fta=ft[1],
        orb=int(orb), drb=int(drb), ast=number("ass"), stl=number("br"), tov=number("er"),
        blk=number("to"), pf=number("faltas"), pf_drawn=number("fr"), efficiency=number("ef"),
        plus_minus=number("pm"),
    )  # fmt: skip


def _lineup(plays: list[dict[str, Any]], period: int, players: list[dict[str, Any]],
            previous: set[str]) -> set[str]:  # fmt: skip
    """Quién arranca el cuarto: el sitio no anota los cambios hechos entre cuartos.

    Manda el primer cambio del cuarto (si sale, estaba; si entra, no). Sin cambios, los minutos del
    cuarto. En suplementario no hay minutos por cuarto: siguen los del cuarto anterior.
    """
    first: dict[str, bool] = {}
    for play in plays:
        if play["tipo"] in ("SBE", "SBS"):
            on = play["tipo"] == "SBS" or play["tempo"] == "10:00"
            first.setdefault(str(play["id_jogador"]), on)
    for player in players:
        pid = str(player["id"])
        if pid not in first:
            played = _seconds(player["tempo"][period]) > 0 if period <= 4 else pid in previous
            first[pid] = played
    return {pid for pid, on in first.items() if on}


def parse_match(payload: object, game: FixtureGame) -> MatchData:
    try:
        if not isinstance(payload, dict):
            raise TypeError("no es un objeto")
        teams = [payload["equipe1"], payload["equipe2"]]
        sides = ("local", "visitante")
        boxes: list[TeamBox] = []
        ids: dict[str, dict[str, str]] = {}
        for side, team, name, team_id in zip(
            sides, teams, (game.home_name, game.away_name), (game.home_team_id, game.away_team_id),
            strict=True,
        ):  # fmt: skip
            players: list[PlayerLine] = [
                _line(p, pid=str(p["id"]), name=str(p["nome"]).strip(),
                      shirt=int(p["numero"]) if str(p["numero"]).isdigit() else None,
                      started=bool(p["titular"]), seconds=_seconds(p["tempo"][0]))
                for p in payload["jogadores"]
                if str(p["equipe"]) == str(team["id"])
            ]  # fmt: skip
            totals = _line(team, pid="0", name="Totales", shirt=None, started=False,
                           seconds=round(sum(p.seconds for p in players) / 5))  # fmt: skip
            coach = team.get("tecnico") or None
            boxes.append(TeamBox(club_id=team_id, team_id=team_id, name=name, coach=coach,
                                 players=players, totals=totals))  # fmt: skip
            ids[side] = {p.source_player_id: p.source_player_id for p in players}

        tno = {str(teams[0]["id"]): "1", str(teams[1]["id"]): "2"}
        by_period: dict[int, list[dict[str, Any]]] = {}
        for play in reversed(payload["jogadas"]):  # el JSON lista de la más nueva a la más vieja
            by_period.setdefault(int(play["quarto"]), []).append(play)
        events, shots = [], []
        on_court: set[str] = set()
        for period, plays in sorted(by_period.items()):
            start = _lineup(plays, period, payload["jogadores"], on_court)
            on_court = set(start)  # termina el cuarto como quedó tras sus cambios
            pbp = []
            for play in plays:
                code = str(play["tipo"])
                if code == "SBE" and play["tempo"] == "10:00":
                    continue  # ya está en el quinteto inicial del cuarto
                action, sub, success = _ACTIONS.get(code, (code, "", 1))
                score = str(play["placar"]).split(" x ")
                pbp.append({"actionType": action, "subType": sub, "success": success, "period": period,
                            "gt": play["tempo"], "pno": play["id_jogador"],
                            "tno": tno.get(str(play["equipe"])),
                            "s1": int(score[0]), "s2": int(score[1])})  # fmt: skip
                if action in ("2pt", "3pt") and play.get("posXPerc") not in (None, ""):
                    box = boxes[0 if tno[str(play["equipe"])] == "1" else 1]
                    shots.append(
                        Shot(team_id=box.team_id, source_player_id=play["id_jogador"] or None,
                             period=period, shot_value=2 if action == "2pt" else 3, made=bool(success),
                             x_pct=float(play["posXPerc"]), y_pct=float(play["posYPerc"]), zone=None)
                    )  # fmt: skip
                if action == "substitution":
                    pid = str(play["id_jogador"])
                    (on_court.add if sub == "in" else on_court.discard)(pid)
            starters = {side: set(ids[side]) & start for side in sides}
            # Un llamado por cuarto: cada uno abre con su propio quinteto. `_events` lee de nueva a vieja.
            events += _events(pbp[::-1], ids, starters, 600)
        # TAPON-RECIBIDO lo deduce `_events`; acá no se publica y no se inventa.
        events = [e for e in events if e.event_type != "TAPON-RECIBIDO"]
        events = [e.model_copy(update={"seq": i}) for i, e in enumerate(events)]
        match = MatchData(
            home=boxes[0],
            away=boxes[1],
            periods=[
                PeriodScore(period=q["quarto"], home_points=q["pontos1"], away_points=q["pontos2"])
                for q in payload["placar"]["quartos"]
            ],
            shots=shots,
            events=events,
        )
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ParseError(f"partido {game.source_game_id} con forma inesperada: {exc!r}") from exc
    if (match.home.totals.pts, match.away.totals.pts) != (game.home_points, game.away_points):
        raise ParseError(f"partido {game.source_game_id}: el JSON no coincide con el resultado de la tabla")
    return match


def fetch_match(client: PoliteClient, game: FixtureGame) -> MatchData:
    number = game.source_game_id.removeprefix("nbb-jogo-")
    result = client.get(f"{BASE_URL}/ws/tempo_real_bybr/json/{number}_tempo_real.json")
    if result.status != 200:
        raise ParseError(f"partido {game.source_game_id}: HTTP {result.status}")
    return parse_match(json.loads(result.body.decode("utf-8-sig")), game)

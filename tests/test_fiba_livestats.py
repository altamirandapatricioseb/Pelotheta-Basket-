"""Pruebas del adaptador de FIBA LiveStats con un JSON sintético de la misma forma que el real.

Partido mínimo: cinco por lado juegan los 40 minutos. Q1 09:30 L1 triple (3-0); Q1 08:00 V1 doble (3-2).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest

from pipeline.pbp import validate
from sources import fiba_livestats
from sources.http_client import PoliteClient
from sources.lnb import ParseError


def _player(first: str, pts: int = 0, fg2: int = 0, fg3: int = 0, pm: int = 0) -> dict[str, Any]:
    return {
        "firstName": first, "familyName": "TEST", "shirtNumber": "7", "starter": 1, "sMinutes": "40:00",
        "sPoints": pts, "sTwoPointersMade": fg2, "sTwoPointersAttempted": fg2, "sThreePointersMade": fg3,
        "sThreePointersAttempted": fg3, "sPlusMinusPoints": pm, "eff_1": pts,
    }  # fmt: skip


def _team(name: str, scorer: dict[str, Any], pm: int, q1: int) -> dict[str, Any]:
    players = {"1": scorer, **{str(n): _player(f"P{n}", pm=pm) for n in range(2, 6)}}
    pts = scorer["sPoints"]
    return {
        "name": name, "coach": "DT", "score": pts,
        "p1_score": q1, "p2_score": 0, "p3_score": 0, "p4_score": 0,
        "pl": players, "tot_sPoints": pts, "tot_sTwoPointersMade": scorer["sTwoPointersMade"],
        "tot_sTwoPointersAttempted": scorer["sTwoPointersAttempted"],
        "tot_sThreePointersMade": scorer["sThreePointersMade"],
        "tot_sThreePointersAttempted": scorer["sThreePointersAttempted"], "tot_eff_1": pts,
        "shot": [{"x": 50.0, "y": 20.0, "r": 1, "per": 1, "pno": 1,
                  "actionType": "3pt" if scorer["sThreePointersMade"] else "2pt"}],
    }  # fmt: skip


def _event(period: int, gt: str, tno: int, pno: int, action: str, sub: str = "", s1: int = 0, s2: int = 0,
           success: int = 1) -> dict[str, Any]:  # fmt: skip
    return {"period": period, "gt": gt, "tno": tno, "pno": pno, "actionType": action, "subType": sub,
            "success": success, "s1": s1, "s2": s2}  # fmt: skip


def payload() -> dict[str, Any]:
    chronological = [
        *(_event(1, "10:00", tno, pno, "substitution", "in") for tno in (1, 2) for pno in range(1, 6)),
        _event(1, "10:00", 0, 0, "game", "start"),
        _event(1, "09:30", 1, 1, "3pt", s1=3),
        _event(1, "08:00", 2, 1, "2pt", "jumpshot", s1=3, s2=2),
        _event(1, "00:00", 0, 0, "period", "end", s1=3, s2=2),
        *(
            e
            for p in (2, 3)
            for e in (
                _event(p, "10:00", 0, 0, "period", "start", 3, 2),
                _event(p, "00:00", 0, 0, "period", "end", 3, 2),
            )
        ),
        _event(4, "10:00", 0, 0, "period", "start", 3, 2),
        _event(4, "00:00", 0, 0, "game", "end", 3, 2),  # el último período no trae «period end»
    ]
    return {
        "periodLengthREGULAR": 10,
        "tm": {
            "1": _team("LOCAL", _player("L1", pts=3, fg3=1, pm=1), pm=1, q1=3),
            "2": _team("VISITA", _player("V1", pts=2, fg2=1, pm=-1), pm=-1, q1=2),
        },
        "pbp": list(reversed(chronological)),  # el JSON real lista de la más nueva a la más vieja
    }


def test_parsea_y_el_play_by_play_cierra_con_el_box_score() -> None:
    match = fiba_livestats.parse_match(payload())
    assert (match.home.name, match.home.totals.pts, match.away.totals.pts) == ("LOCAL", 3, 2)
    assert match.home.totals.seconds == 2400  # la duración del partido, como la fila «Totales» de la LNB
    assert [p.home_points for p in match.periods] == [3, 0, 0, 0]
    assert {s.shot_value for s in match.shots} == {2, 3}
    check = validate(match)
    assert check.critical == [] and check.fouls == []


def test_id_estable_por_equipo_y_nombre() -> None:
    a = fiba_livestats.parse_match(payload()).home.players[0].source_player_id
    b = fiba_livestats.parse_match(payload()).home.players[0].source_player_id
    assert a == b == fiba_livestats.stable_id("LOCAL", "L1 TEST")


def test_forma_inesperada_es_parse_error() -> None:
    with pytest.raises(ParseError):
        fiba_livestats.parse_match({"tm": {"1": {}}})


_SCHEDULE = """
<select>
<option value = "https://x/fubb/es/competition/42104/schedule" >Liga Uruguaya de Basquetbol 2025/2026</option>
<option value = "https://x/fubb/es/competition/48785/schedule" >LUB 26/27</option>
<option value = "https://x/fubb/es/competition/50123/schedule" >Amistosos LUB 2026</option></select>
<div class="match-wrap STATUS_COMPLETE" id = "extfix_2919647">
  <div class="match-time"><h6>Fecha / Hora: </h6><span>21 oct. 2026 19:15</span></div>
  <span class="team-name-full">LARRAÑAGA</span><div class="fake-cell">78</div>
  <span class="team-name-full">BIGUA</span><div class="fake-cell">80</div>
</div>
<div class="match-wrap STATUS_SCHEDULED" id = "extfix_2919648">
  <div class="match-time"><span>1 dic. 2026 20:00</span></div>
</div>
"""


def test_fixture_toma_la_temporada_en_curso_y_solo_lo_terminado() -> None:
    assert fiba_livestats.current_competition(_SCHEDULE, "lub") == 48785  # no los amistosos
    (game,) = fiba_livestats.parse_schedule(_SCHEDULE, "lub")
    assert game.source_game_id == "fls-2919647"
    assert (game.played_at.month, game.played_at.day, game.home_route) == (10, 21, "larranaga")
    assert (game.home_points, game.away_points, game.league) == (78, 80, "lub")
    assert game.home_team_id == int(fiba_livestats.stable_id("LARRAÑAGA"))  # el mismo id que el box score


def test_fixture_saltea_el_terminado_sin_resultado() -> None:
    html = _SCHEDULE.replace(">78<", "><").replace(">80<", "><")
    assert fiba_livestats.parse_schedule(html, "lub") == []


def test_suplementario_es_el_periodo_5_y_las_jugadas_van_por_reloj() -> None:
    def play(clock: str, period: int, kind: str) -> dict[str, object]:
        return {
            "gt": clock,
            "period": period,
            "periodType": kind,
            "actionType": "steal",
            "success": 1,
            "tno": 1,
        }

    newest_first = [
        play("04:00", 1, "OVERTIME"),
        play("06:00", 4, "REGULAR"),  # con más reloj pero anotada después: va antes
        play("05:00", 4, "REGULAR"),
    ]
    events = fiba_livestats._events(newest_first, {"local": {}}, {"local": set()}, 600)
    assert [(e.period, e.clock_s) for e in events] == [(4, 360), (4, 300), (5, 240)]


def test_sin_anio_tambien_lee_todas_las_fases() -> None:
    menu = '<a href="/schedule?phaseName=Fase+regular">R</a><a href="/schedule?phaseName=Playoffs">P</a>'

    class Client:
        def __init__(self) -> None:
            self.phases: list[str] = []

        def get(self, url: str, params: dict[str, str] | None = None, use_cache: bool = True) -> object:
            if params:
                self.phases.append(params["phaseName"])
            return SimpleNamespace(status=200, text=lambda: _SCHEDULE + menu)

    client = Client()
    games = fiba_livestats.fetch_schedule(cast(PoliteClient, client), "lub")
    assert client.phases == ["Fase regular", "Playoffs"]
    assert len(games) == 1  # sin repetir el partido que sale en las dos

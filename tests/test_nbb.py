"""NBB: la tabla de jogos y el JSON de un partido, con el formato del sitio (nombres inventados)."""

from __future__ import annotations

from typing import Any

import pytest

from sources import nbb
from sources.lnb import ParseError


def _row(real_id: int, score: str) -> str:
    return f"""<tr class="with-hotel">
      <td class="position_value show-for-medium" data-real-id="{real_id}">1</td>
      <td class="date_value show-for-medium"> <span>17/10/2026</span> <span>16:00</span> </td>
      <td class="home_team_value show-for-medium"><span class="team-shortname">Local FC</span></td>
      <td class="score_value show-for-medium">{score}</td>
      <td class="visitor_team_value show-for-medium"><span class="team-shortname">Visita</span></td></tr>"""


TABLE = "<table><tbody>{}{}</tbody></table>".format(
    _row(27110, '<a><span class="home">8</span> X <span class="away">3</span></a>'), _row(27111, "")
)


def test_table_keeps_only_played_games() -> None:
    (game,) = nbb.parse_table(TABLE, 2026)
    assert game.source_game_id == "nbb-jogo-27110"
    assert (game.home_name, game.home_points, game.away_points) == ("Local FC", 8, 3)
    assert game.played_at.isoformat() == "2026-10-17T16:00:00"


def _stats(points: int, p2: str = "0/0", p3: str = "0/0") -> dict[str, Any]:
    zero = ["0"] * 3
    values = {"pontos": f"{points}/9 (1.0)", "p2": f"{p2} (0.0)", "p3": f"{p3} (0.0)", "ll": "0/0 (0.0)"}
    values |= {"reb": "0+0", "ass": "0", "br": "0", "to": "0", "er": "0", "faltas": "0", "fr": "0"}
    values |= {"ef": str(points), "pm": "0"}
    return {key: [value, *zero] for key, value in values.items()}


def _player(
    pid: int, team: str, starter: bool, minutes: list[str], points: int = 0, **shots: str
) -> dict[str, Any]:
    head = {"id": str(pid), "nome": f"J{pid}", "numero": str(pid % 100), "equipe": team}
    return head | {"titular": starter, "tempo": ["00:00", *minutes]} | _stats(points, **shots)


def _play(
    code: str, quarter: int, clock: str, team: str, player: str, score: str, **extra: str
) -> dict[str, Any]:
    head = {"tipo": code, "quarto": str(quarter), "tempo": clock, "equipe": team}
    return head | {"id_jogador": player, "placar": score} | extra


def _payload() -> dict[str, Any]:
    full, none = ["10:00"] * 4, ["00:00"] * 4
    home = [_player(101, "1", True, full, 8, p2="1/1", p3="2/2")]
    home += [_player(n, "1", True, full) for n in range(102, 105)]
    # El 105 juega el 1º y el 106 entra del banco en el 2º sin que el sitio anote el cambio.
    home += [_player(105, "1", True, ["10:00", "00:00", "00:00", "00:00"])]
    home += [_player(106, "1", False, ["00:00", "10:00", "10:00", "10:00"])]
    away = [_player(201, "2", True, full, 3, p3="1/1")]
    away += [_player(n, "2", True, full) for n in range(202, 206)] + [_player(206, "2", False, none)]
    plays = [
        _play("SBE", 1, "10:00", "1", "101", "0 x 0"),
        _play("A2C", 1, "09:00", "1", "101", "2 x 0", posXPerc="7.0", posYPerc="46.0"),
        _play("FIQ", 1, "00:00", "", "", "2 x 0"),
        _play("A3C", 2, "05:00", "1", "101", "5 x 0", posXPerc="30.0", posYPerc="20.0"),
        _play("A3C", 3, "05:00", "1", "101", "8 x 0", posXPerc="30.0", posYPerc="20.0"),
        _play("A3C", 4, "05:00", "2", "201", "8 x 3", posXPerc="70.0", posYPerc="80.0"),
    ]
    team_home = _stats(8, p2="1/1", p3="2/2") | {"id": "1", "tecnico": "DT"}
    team_away = _stats(3, p3="1/1") | {"id": "2", "tecnico": ""}
    quarters = zip((2, 3, 3, 0), (0, 0, 0, 3), strict=True)
    return {
        "equipe1": team_home,
        "equipe2": team_away,
        "jogadores": home + away,
        "jogadas": plays[::-1],  # el sitio lista de la más nueva a la más vieja
        "placar": {
            "quartos": [
                {"quarto": str(q), "pontos1": str(h), "pontos2": str(a)}
                for q, (h, a) in enumerate(quarters, 1)
            ]
        },
    }


def test_match_box_shots_and_unlogged_substitution() -> None:
    (game,) = nbb.parse_table(TABLE, 2026)
    match = nbb.parse_match(_payload(), game)
    scorer = match.home.players[0]
    assert (scorer.pts, scorer.fg2m, scorer.fg3m) == (8, 1, 2)
    assert scorer.blk_against is None and match.home.totals.blk_against is None
    assert match.away.coach is None
    assert [(s.shot_value, s.made) for s in match.shots] == [(2, True), (3, True), (3, True), (3, True)]
    entered = {
        period: {e.source_player_id for e in match.events
                 if e.period == period and e.side == "local" and e.event_type == "CAMBIO-JUGADOR-ENTRA"}
        for period in (1, 2)
    }  # fmt: skip
    assert "105" in entered[1] and "106" not in entered[1]
    assert "106" in entered[2] and "105" not in entered[2]
    assert [e.seq for e in match.events] == list(range(len(match.events)))


def test_match_that_contradicts_the_table_is_rejected() -> None:
    (game,) = nbb.parse_table(TABLE, 2026)
    with pytest.raises(ParseError):
        nbb.parse_match(_payload(), game.model_copy(update={"home_points": 9}))

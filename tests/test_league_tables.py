"""Pruebas de las tablas de liga con filas sintéticas."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from pipeline import league_tables as lt

BOX = {"pts": 80, "fg2m": 20, "fg2a": 40, "fg3m": 10, "fg3a": 30, "ftm": 10, "fta": 20, "orb": 10,
       "drb": 25, "ast": 20, "stl": 5, "tov": 12, "blk": 2, "pf": 20, "pf_drawn": 18}  # fmt: skip


def _result(n: int, home: str, away: str, hp: int, ap: int) -> dict[str, Any]:
    day = date(2026, 9, 1) + timedelta(days=n)
    return {"source_game_id": f"g{n}", "played_at": f"{day}T21:00:00", "home_team_id": home,
            "away_team_id": away, "home_name": home, "away_name": away, "home_points": hp,
            "away_points": ap}  # fmt: skip


def test_partido_con_y_sin_box_score() -> None:
    results = [_result(0, "A", "B", 80, 70), _result(1, "B", "A", 90, 60)]
    stats = [{"source_game_id": "g0", "team_id": t, **BOX} for t in ("A", "B")]
    periods = [
        {"source_game_id": "g0", "period": i, "home_points": 20, "away_points": 15} for i in range(1, 5)
    ]
    rows = lt.team_match(results, results, stats, periods, str.lower)
    first, last = rows[0], rows[-1]
    assert first["efg_pct"] == 0.5 and first["q4_against"] == 15 and first["ortg"] is not None
    assert last["ortg"] is None and last["q1"] is None  # sin dato, nunca 0
    keys = {r["situation_key"]: r for r in lt.situations(rows, results, stats) if r["team_uid"] == "a"}
    assert keys["local"]["pj"] == 1 and keys["tras_victoria"]["pct"] == 0.0
    assert keys["tras_victoria"]["nrtg"] is None and keys["s001"]["pg"] == 1
    strength = {r["team_uid"]: r for r in lt.team_strength(rows)}
    assert strength["b"]["srs"] > 0 > strength["a"]["srs"]


def test_predictor_no_mira_el_futuro() -> None:
    clubs = "ABCD"
    results = [_result(n, clubs[n % 4], clubs[(n + 1 + n // 4 % 2) % 4], 80 + n % 7, 75 + n % 5)
               for n in range(60)]  # fmt: skip
    full = lt.predictions(results, str.lower)
    cut = lt.predictions(results[:50], str.lower)
    assert full and cut == full[: len(cut)]  # lo posterior no cambia lo ya estimado
    assert 0 <= full[0]["p_home"] <= 1


def test_parecidos_solo_con_minutos_y_sin_uno_mismo() -> None:
    def player(i: int, seconds: int) -> dict[str, Any]:
        totals = {k: v + i for k, v in BOX.items()} | {"seconds": seconds}
        return {"player_id": str(i), "player_name": f"J{i}", "team_uid": "a", "totals": totals}

    rows = lt.similarity([player(i, 9000) for i in range(12)] + [player(99, 600)])
    mine = [r for r in rows if r["player_id"] == "0"]
    assert [r["rank"] for r in mine] == list(range(1, 11))
    assert not any("99" in (r["player_id"], r["similar_player_id"]) for r in rows)
    assert all(r["player_id"] != r["similar_player_id"] and 0 <= r["similarity"] <= 100 for r in rows)


def test_tasas_del_jugador() -> None:
    games = [_result(0, "A", "B", 80, 70)]
    stats = [{"source_game_id": "g0", "team_id": t, **BOX} for t in ("A", "B")]
    line = {"source_game_id": "g0", "team_id": "A", "source_player_id": 1, "seconds": 1200, "started": True,
            **{k: v // 5 for k, v in BOX.items()}}  # fmt: skip
    extras = lt.player_extras(games, [line], stats)[("A", 1)]
    assert extras["fg3_pct"] == 0.3333
    assert extras["pj_titular"] == 1 and 30 < extras["usg_pct"] < 50
    assert lt.player_extras(games, [{**line, "started": None}], [])[("A", 1)]["usg_pct"] is None

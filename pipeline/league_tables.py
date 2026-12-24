"""Cálculos de liga para todos los clubes (lo que las interfaces mostraban solo de Boca).

Entran las filas de los CSV ya tipadas y sale lo derivado. Las fracciones (eFG%, ORB%, FT rate, % de
tiro) van de 0 a 1; TOV%, USG%, AST% y REB% de 0 a 100, como en el resto del pipeline. Sin dato, `None`.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from pipeline import match_predictor as mp
from pipeline import metrics as m
from pipeline import similarity as sim
from pipeline import stats

Row = dict[str, Any]
# Fijas y sin box score: sirven para todas las ligas y no se eligen mirando el resultado del backtest.
PREDICTOR_VARIABLES = ["ataque", "defensa", "elo", "forma", "descanso", "local"]
SIMILARITY_MIN_MINUTES = 100
SIMILARITY_TOP = 10


def _r(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(value, digits)


def _have(row: Row, *keys: str) -> bool:
    return all(row.get(k) is not None for k in keys)


def _box_metrics(own: Row | None, opp: Row | None, overtimes: int) -> Row:
    """Ritmo, ratings y cuatro factores de un partido; todo `None` sin el box score de los dos."""
    keys = ("pts", "fg2m", "fg2a", "fg3m", "fg3a", "ftm", "fta", "orb", "drb", "tov")
    out: Row = dict.fromkeys(("ritmo", "ortg", "drtg", "nrtg"))
    factors = ("efg_pct", "tov_pct", "orb_pct", "ft_rate")
    out |= dict.fromkeys((*factors, *(f"{f}_against" for f in factors)))
    if not (own and opp and _have(own, *keys) and _have(opp, *keys)):
        return out
    plays = [(t["fg2a"] + t["fg3a"], t["fta"], t["orb"], t["tov"]) for t in (own, opp)]
    poss = m.possessions(plays[0], plays[1])
    if poss <= 0:
        return out
    ortg, drtg = m.rating(own["pts"], poss), m.rating(opp["pts"], poss)
    out |= {
        "ritmo": _r(m.pace(poss, 40 + 5 * overtimes), 1),
        "ortg": _r(ortg, 1),
        "drtg": _r(drtg, 1),
        "nrtg": _r(100 * (own["pts"] - opp["pts"]) / poss, 1),
    }
    for a, b, suffix in ((own, opp, ""), (opp, own, "_against")):
        fga = a["fg2a"] + a["fg3a"]
        out[f"efg_pct{suffix}"] = _r(m.efg(a["fg2m"] + a["fg3m"], a["fg3m"], fga))
        out[f"tov_pct{suffix}"] = _r(m.tov_pct(a["tov"], fga, a["fta"]), 2)
        out[f"orb_pct{suffix}"] = _r(m.ratio(a["orb"], a["orb"] + b["drb"]))
        out[f"ft_rate{suffix}"] = _r(m.ft_rate(a["fta"], fga))
    return out


def _overtimes(game: Row | None, periods: dict[int, Row]) -> int:
    if game and game.get("overtime_periods") is not None:
        return int(game["overtime_periods"])
    return max(0, len(periods) - 4)


def team_match(
    results: list[Row],
    games: list[Row],
    team_stats: list[Row],
    periods: list[Row],
    uid: Callable[[str], str],
) -> list[Row]:
    """Una fila por equipo y partido, con el marcador, los cuartos y los avanzados."""
    info = {g["source_game_id"]: g for g in games}
    box = {(t["source_game_id"], t["team_id"]): t for t in team_stats}
    quarters: dict[Any, dict[int, Row]] = defaultdict(dict)
    for p in periods:
        quarters[p["source_game_id"]][int(p["period"])] = p
    rows = []
    for r in sorted(results, key=lambda r: str(r["played_at"])):
        gid = r["source_game_id"]
        game, q = info.get(gid), quarters.get(gid, {})
        for side, other in (("home", "away"), ("away", "home")):
            own = box.get((gid, game[f"{side}_team_id"])) if game else None
            opp = box.get((gid, game[f"{other}_team_id"])) if game else None
            points, against = int(r[f"{side}_points"]), int(r[f"{other}_points"])
            rows.append(
                {
                    "source_game_id": str(gid),
                    "played_at": str(r["played_at"]),
                    "team_uid": uid(str(r[f"{side}_name"])),
                    "team_name": str(r[f"{side}_name"]),
                    "opponent_uid": uid(str(r[f"{other}_name"])),
                    "opponent_name": str(r[f"{other}_name"]),
                    "is_home": side == "home",
                    "points": points,
                    "points_against": against,
                    "won": points > against,
                    **_box_metrics(own, opp, _overtimes(game, q)),
                    **{f"q{i}": q.get(i, {}).get(f"{side}_points") for i in range(1, 5)},
                    **{f"q{i}_against": q.get(i, {}).get(f"{other}_points") for i in range(1, 5)},
                }
            )
    return rows


def team_strength(matches: list[Row]) -> list[Row]:
    """Elo, SRS y victorias pitagóricas (como fracción) de una temporada, desde `league_team_match`."""
    names = {r["team_uid"]: r["team_name"] for r in matches}
    games = [
        m.Game(r["played_at"], r["team_uid"], r["opponent_uid"], r["points"], r["points_against"])
        for r in matches
        if r["is_home"]
    ]
    if not games:
        return []
    table: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for r in matches:
        t = table[r["team_uid"]]
        for i, v in enumerate((1, int(r["won"]), r["points"], r["points_against"])):
            t[i] += v
    x = m.calibrate_pythagorean(m.TableRow(*t) for t in table.values())
    elo, srs = m.elo_run(games)[1], m.srs(games)
    return [
        {
            "team_uid": team,
            "team_name": names[team],
            "elo": _r(elo[team], 1),
            "srs": _r(srs[team], 2),
            "pythag_pct": _r(m.pythagorean_share(t[2], t[3], x)),
        }
        for team, t in sorted(table.items())
    ]


def predictions(results: list[Row], uid: Callable[[str], str]) -> list[Row]:
    """Backtest del predictor: cada partido se estima con lo jugado en días anteriores."""
    by_key: dict[tuple[str, str, str], Row] = {}
    games = []
    for r in results:
        g = mp.Result(
            str(r["played_at"])[:10],
            str(r["home_name"]),
            str(r["away_name"]),
            int(r["home_points"]),
            int(r["away_points"]),
        )
        by_key[(g.date, g.home, g.away)] = r
        games.append(g)
    prepared = mp.prepare(games, [])
    rows = []
    for season in sorted({mp.season_of(p.game.date) for p in prepared}):
        for p, home_exp, away_exp, sd in mp.evaluate(prepared, PREDICTOR_VARIABLES, season)["rows"]:
            r = by_key[(p.game.date, p.game.home, p.game.away)]
            rows.append(
                {
                    "source_game_id": str(r["source_game_id"]),
                    "played_at": str(r["played_at"]),
                    "home_uid": uid(p.game.home),
                    "away_uid": uid(p.game.away),
                    "home_name": p.game.home,
                    "away_name": p.game.away,
                    "p_home": _r(stats.norm_cdf(home_exp - away_exp, 0, sd)),
                    "exp_margin": _r(home_exp - away_exp, 1),
                    "home_points": p.game.home_points,
                    "away_points": p.game.away_points,
                }
            )
    return rows


def model(results: list[Row], uid: Callable[[str], str]) -> list[Row]:
    """Coeficientes del predictor y perfil de cada club (derivados de resultados): con esto la web arma
    cualquier cruce. Vacío si no alcanzan los partidos."""
    games = [
        mp.Result(
            str(r["played_at"])[:10],
            str(r["home_name"]),
            str(r["away_name"]),
            int(r["home_points"]),
            int(r["away_points"]),
        )
        for r in results
    ]
    out = mp.run(games, [], "", "") if games else None
    if not out or "model" not in out["run"]["metrics"]:
        return []
    data = {
        "metrics": out["run"]["metrics"],
        "params": out["run"]["params"],
        "profiles": {
            uid(s["team_name"]): s["profile"] for s in out["strengths"] if s["competition"] == "liga"
        },
    }
    return [{"modelo": json.dumps(data, ensure_ascii=False)}]


def player_extras(games: list[Row], lines: list[Row], team_stats: list[Row]) -> dict[tuple[Any, Any], Row]:
    """Por (equipo, jugador): % de triples y libres, USG%, AST%, REB%, titularidades y totales."""
    info = {g["source_game_id"]: g for g in games}
    box = {(t["source_game_id"], t["team_id"]): t for t in team_stats}
    totals = ("seconds", "pts", "fg2m", "fg2a", "fg3m", "fg3a", "ftm", "fta", "orb", "drb", "ast", "stl",
              "tov", "blk", "pf_drawn")  # fmt: skip
    acc: dict[tuple[Any, Any], Any] = defaultdict(lambda: defaultdict(float))
    for line in lines:
        a = acc[(line["team_id"], line["source_player_id"])]
        for k in totals:
            a[k] += line.get(k) or 0
        if line.get("started") is not None:
            a["known_start"] += 1
            a["starts"] += bool(line["started"])
        for made, tried in (("fg3m", "fg3a"), ("ftm", "fta")):
            if _have(line, made, tried):
                a[f"{made}_ok"] += line[made]
                a[f"{tried}_ok"] += line[tried]
        gid, team = line["source_game_id"], line["team_id"]
        game = info.get(gid)
        if not game or not line.get("seconds"):
            continue
        other = game["away_team_id"] if game["home_team_id"] == team else game["home_team_id"]
        own, opp = box.get((gid, team)), box.get((gid, other))
        keys = ("fg2m", "fg2a", "fg3m", "fg3a", "fta", "tov", "orb", "drb", "ast")
        if not (own and opp and _have(own, *keys) and _have(opp, *keys) and _have(line, *keys)):
            continue
        a["mp"] += line["seconds"] / 60
        a["team_min"] += 40 + 5 * _overtimes(game, {})
        for k in ("fg2a", "fg3a", "fta", "tov", "ast"):
            a[f"p_{k}"] += line[k]
        a["p_fg"] += line["fg2m"] + line["fg3m"]
        a["p_reb"] += line["orb"] + line["drb"]
        a["t_fga"] += own["fg2a"] + own["fg3a"]
        a["t_fg"] += own["fg2m"] + own["fg3m"]
        a["t_fta"] += own["fta"]
        a["t_tov"] += own["tov"]
        a["reb_pool"] += own["orb"] + own["drb"] + opp["orb"] + opp["drb"]
    out = {}
    for key, a in acc.items():
        usg = ast = reb = None
        if a["mp"]:
            mins, team_min = a["mp"], a["team_min"]
            fga = a["p_fg2a"] + a["p_fg3a"]
            usg = m.usg_pct(fga, a["p_fta"], a["p_tov"], mins, team_min, a["t_fga"], a["t_fta"], a["t_tov"])
            ast = m.ast_pct(a["p_ast"], a["p_fg"], mins, team_min, a["t_fg"])
            reb = m.share_pct(a["p_reb"], mins, team_min, a["reb_pool"])
        out[key] = {
            "fg3_pct": _r(m.ratio(a["fg3m_ok"], a["fg3a_ok"])),
            "ft_pct": _r(m.ratio(a["ftm_ok"], a["fta_ok"])),
            "usg_pct": _r(usg, 1),
            "ast_pct": _r(ast, 1),
            "reb_pct": _r(reb, 1),
            "pj_titular": int(a["starts"]) if a["known_start"] else None,
            "totals": {k: a[k] for k in totals},
        }
    return out


def similarity(players: list[Row]) -> list[Row]:
    """Los 10 jugadores más parecidos a cada uno (mismas variables y escala que `pipeline.similarity`).

    `players`: player_id, player_name, team_uid y `totals` de quienes tienen 100 minutos o más.
    """
    pool = []
    for p in players:
        minutes = p["totals"]["seconds"] / 60
        features = sim.raw_features({"stats": p["totals"], "minutes": minutes})
        if minutes >= SIMILARITY_MIN_MINUTES and all(v is not None for v in features.values()):
            pool.append((p, features))
    if len(pool) < 2:
        return []
    columns = [[float(f[k] or 0) for _, f in pool] for k in sim.KEYS]
    points = [list(row) for row in zip(*stats.zscores(columns), strict=True)]
    center = [stats.mean(col) for col in zip(*points, strict=True)]
    reference = 2 * max(stats.dist(p, center) for p in points) or 1.0
    rows = []
    for i, (p, _) in enumerate(pool):
        near = sorted(
            (stats.dist(points[i], points[j]), j)
            for j, (other, _) in enumerate(pool)
            if other["player_id"] != p["player_id"]
        )[:SIMILARITY_TOP]
        for rank, (distance, j) in enumerate(near, 1):
            other = pool[j][0]
            rows.append(
                {
                    "player_id": p["player_id"],
                    "player_name": p["player_name"],
                    "team_uid": p["team_uid"],
                    "similar_player_id": other["player_id"],
                    "similar_player_name": other["player_name"],
                    "similar_team_uid": other["team_uid"],
                    "similarity": round(max(0.0, 100 * (1 - distance / reference)), 1),
                    "rank": rank,
                }
            )
    return rows


# --- Situaciones: las del catálogo (`sN`, pipeline/situations.py) que salen de estas fuentes --------

MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre")  # fmt: skip


def _lead(r: Row, quarters: int) -> int | None:
    values = [(r[f"q{i}"], r[f"q{i}_against"]) for i in range(1, quarters + 1)]
    if any(a is None or b is None for a, b in values):
        return None
    return int(sum(a - b for a, b in values))


def _situations_of(r: Row, previous: list[Row], box: Row | None, rival: Row | None) -> list[tuple[str, str]]:
    """(clave, etiqueta) de todo lo que describe este partido para un equipo."""
    margin = r["points"] - r["points_against"]
    month = int(r["played_at"][5:7])
    band = "1_5" if abs(margin) <= 5 else "6_10" if abs(margin) <= 10 else "11_mas"
    text = {"1_5": "1 a 5", "6_10": "6 a 10", "11_mas": "11 o más"}[band]
    out = [
        ("local", "Local") if r["is_home"] else ("visitante", "Visitante"),
        (f"margen_{band}", f"Partidos definidos por {text} puntos"),
        (f"mes_{month:02d}", f"En {MONTHS[month - 1]}"),
    ]
    if previous:
        last = previous[-1]
        out.append(
            ("tras_victoria", "Tras una victoria") if last["won"] else ("tras_derrota", "Tras una derrota")
        )
        diff = last["points"] - last["points_against"]
        if abs(diff) >= 15:
            sign, word = ("favor", "a favor") if diff > 0 else ("contra", "en contra")
            out.append((f"s080_{sign}", f"Tras una paliza {word}"))
        streak = [p["won"] for p in previous[-3:]]
        if len(streak) == 3 and len(set(streak)) == 1:
            kind = "victorias" if streak[0] else "derrotas"
            out.append((f"s081_{kind}", f"Tras 3 o más {kind} seguidas"))
    for quarters, when, up, down in (
        (2, "al descanso", "s001", "s002"),
        (3, "al final del 3.er cuarto", "s004", "s005"),
        (1, "al final del 1.er cuarto", "s006", "s007"),
    ):
        lead = _lead(r, quarters)
        if lead:
            out.append((up, f"Ganando {when}") if lead > 0 else (down, f"Perdiendo {when}"))
        elif lead == 0 and quarters == 2:
            out.append(("s003", "Empate al descanso"))
    if r["q4"] is not None and r["q4_against"] is not None and r["q4"] != r["q4_against"]:
        won = r["q4"] > r["q4_against"]
        out.append(
            ("s014_ganado", "Ganó el último cuarto") if won else ("s014_perdido", "Perdió el último cuarto")
        )
    checks: list[tuple[bool, str, str]] = [
        (abs(margin) <= 3, "s010", "Partidos por 1 a 3 puntos"),
        (abs(margin) >= 15, "s013", "Partidos definidos por 15 puntos o más"),
        (r["points"] >= 80, "s015", "Anotando 80 puntos o más"),
        (r["points_against"] <= 70, "s016", "Recibiendo 70 puntos o menos"),
        (r["points_against"] >= 90, "s062", "El rival anota 90 puntos o más"),
    ]
    if r["ortg"] is not None:
        checks += [
            (r["ortg"] >= 110, "s018", "ORtg de 110 o más"),
            (r["drtg"] <= 95, "s019", "DRtg de 95 o menos"),
            (r["efg_pct"] >= 0.55, "s030", "eFG% de 55 % o más"),
        ]
    if box and rival:
        if _have(box, "orb", "drb") and _have(rival, "orb", "drb"):
            more = box["orb"] + box["drb"] > rival["orb"] + rival["drb"]
            checks.append((more, "s041", "Más rebotes que el rival"))
        for key, limit, card, label in (
            ("fg3m", 10, "s027", "10 triples convertidos o más"),
            ("fg3a", 30, "s029", "30 triples intentados o más"),
            ("fta", 25, "s032", "25 tiros libres intentados o más"),
            ("orb", 12, "s042", "12 rebotes ofensivos o más"),
            ("tov", 18, "s048", "18 pérdidas o más"),
            ("stl", 10, "s049", "10 robos o más"),
            ("blk", 5, "s050", "5 tapas o más"),
            ("ast", 20, "s051", "20 asistencias o más"),
            ("pf", 25, "s057", "25 faltas cometidas o más"),
        ):
            checks.append(((box.get(key) or 0) >= limit, card, label))
    return out + [(card, label) for ok, card, label in checks if ok]


def situations(matches: list[Row], games: list[Row], team_stats: list[Row]) -> list[Row]:
    """Récord y Net Rating de cada equipo en cada situación que se dio (`nrtg` solo con box score)."""
    info = {str(g["source_game_id"]): g for g in games}
    box = {(str(t["source_game_id"]), t["team_id"]): t for t in team_stats}
    history: dict[str, list[Row]] = defaultdict(list)
    acc: dict[tuple[str, str], Row] = {}
    for r in sorted(matches, key=lambda r: r["played_at"]):
        game = info.get(r["source_game_id"])
        sides = ("home", "away") if r["is_home"] else ("away", "home")
        own, rival = (box.get((r["source_game_id"], game[f"{s}_team_id"])) if game else None for s in sides)
        for key, label in _situations_of(r, history[r["team_uid"]], own, rival):
            a = acc.setdefault(
                (r["team_uid"], key), {"name": r["team_name"], "label": label, "pj": 0, "pg": 0, "nr": []}
            )
            a["pj"] += 1
            a["pg"] += int(r["won"])
            if r["nrtg"] is not None:
                a["nr"].append(r["nrtg"])
        history[r["team_uid"]].append(r)
    return [
        {
            "team_uid": team,
            "team_name": a["name"],
            "situation_key": key,
            "situation_label": a["label"],
            "pj": a["pj"],
            "pg": a["pg"],
            "pct": round(a["pg"] / a["pj"], 3),
            "nrtg": round(sum(a["nr"]) / len(a["nr"]), 1) if a["nr"] else None,
        }
        for (team, key), a in sorted(acc.items())
    ]

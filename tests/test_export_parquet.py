"""Pruebas del exportador a Parquet con CSV sintéticos (sin red ni datos de terceros)."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

from pipeline import export_parquet as ep

STATS = {
    "fg2m": 2,
    "fg2a": 4,
    "fg3m": 1,
    "fg3a": 2,
    "ftm": 1,
    "fta": 2,
    "orb": 1,
    "drb": 2,
    "ast": 1,
    "stl": 0,
    "tov": 1,
    "blk": 0,
    "pf_drawn": 1,
}


def _write(folder: Path, name: str, rows: list[dict[str, Any]]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _league(tmp_path: Path) -> ep.League:
    folder = tmp_path / "processed"
    games = [
        {
            "source_game_id": "g1",
            "played_at": "2026-10-01T21:00:00-03:00",
            "home_team_id": 1,
            "away_team_id": 2,
            "home_name": "AZUL",
            "away_name": "ROJO",
            "home_points": 80,
            "away_points": 70,
        },
        {
            "source_game_id": "g2",
            "played_at": "2027-03-01T21:00:00-03:00",
            "home_team_id": 2,
            "away_team_id": 1,
            "home_name": "ROJO",
            "away_name": "AZUL",
            "home_points": 90,
            "away_points": 85,
        },
    ]
    _write(folder, "league_result", games)
    _write(folder, "game", [{**g, "home_coach": "", "away_coach": ""} for g in games])
    _write(
        folder,
        "team_game_stats",
        [
            {"source_game_id": g["source_game_id"], "team_id": t, "pts": 80, **STATS}
            for g in games
            for t in (1, 2)
        ],
    )
    _write(
        folder,
        "player_game_stats",
        [
            {
                "source_game_id": g["source_game_id"],
                "team_id": t,
                "source_player_id": str(t * 10),
                "name": f"J{t}",
                "seconds": 3600 if t == 1 else 600,
                "pts": 9,
                **STATS,
            }
            for g in games
            for t in (1, 2)
        ],
    )
    return ep.League("prueba", "ARG", "arg-prueba", "Prueba", "lnb", folder)


def test_exporta_publico_y_privado_por_temporada(tmp_path: Path) -> None:
    out = tmp_path / "out"
    manifests = ep.export(out, [_league(tmp_path)])
    public = {f["ruta"] for f in manifests["publico"]["archivos"]}
    private = {f["ruta"] for f in manifests["privado"]["archivos"]}
    base = "pais=ARG/liga=arg-prueba/temporada=2026"
    assert f"{base}/league_standing.parquet" in public and f"{base}/league_player_season.parquet" in public
    assert f"{base}/player_game_stats.parquet" in private
    assert not any("player_game_stats" in r or "shot" in r for r in public)  # el crudo nunca es público
    # Octubre de 2026 y marzo de 2027 son la misma temporada (2026-27).
    standing = pq.read_table(out / "publico" / base / "league_standing.parquet").to_pylist()
    assert [(r["team_name"], r["pg"], r["pp"], r["puntos"]) for r in standing] == [
        ("AZUL", 1, 1, 3),
        ("ROJO", 1, 1, 3),
    ]
    for entry in manifests["publico"]["archivos"]:
        body = (out / "publico" / entry["ruta"]).read_bytes()
        assert hashlib.sha256(body).hexdigest() == entry["sha256"]
    assert (
        json.loads((out / "publico" / "manifest.json").read_text("utf-8"))["schema_version"]
        == ep.SCHEMA_VERSION
    )


def test_percentil_nulo_con_pocos_minutos(tmp_path: Path) -> None:
    out = tmp_path / "out"
    ep.export(out, [_league(tmp_path)])
    rows = pq.read_table(
        out / "publico/pais=ARG/liga=arg-prueba/temporada=2026/league_player_season.parquet"
    ).to_pylist()
    by_name = {r["player_name"]: r for r in rows}
    assert by_name["J1"]["minutos"] == 120 and by_name["J1"]["pct_per36_pts"] == 50.0
    assert by_name["J2"]["pct_per36_pts"] is None  # 20 minutos: sin percentil, nunca 0
    assert by_name["J1"]["per36_pts"] == 5.4


def test_percentil_con_empates() -> None:
    assert ep.percentile([1.0, 2.0, 2.0, 3.0], 2.0) == 50.0


def test_temporada_de_ano_calendario() -> None:
    from pipeline.export_parquet import season_of

    assert season_of("2026-03-07T18:00:00", calendar_year=True) == 2026
    assert season_of("2026-03-07T18:00:00") == 2025

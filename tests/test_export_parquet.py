"""Pruebas del exportador a Parquet con CSV sintéticos (sin red ni datos de terceros)."""

from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest

from pipeline import export_parquet as ep
from pipeline.match_predictor import MAX_SEASONS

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


def test_temporada_pasada_y_tabla_de_wikipedia(tmp_path: Path) -> None:
    league = _league(tmp_path)
    old = {"source_game_id": "v1", "played_at": "2024-10-01T21:00:00-03:00", "home_team_id": 1,
           "away_team_id": 2, "home_name": "AZUL", "away_name": "ROJO", "home_points": 70,
           "away_points": 60}  # fmt: skip
    _write(league.folder / "2024", "league_result", [old])
    wiki = {"posicion": 1, "team_name": "Verde", "pj": 2, "pg": 2, "pp": 0, "pf": "", "pc": "", "dif": "",
            "puntos": 4, "pct": 1.0}  # fmt: skip
    _write(league.folder / "2023", "league_standing", [wiki])
    out = tmp_path / "out"
    manifest = ep.export(out, [league])["publico"]
    files = {f["ruta"]: f for f in manifest["archivos"]}
    base = "pais=ARG/liga=arg-prueba/temporada="
    assert f"{base}2024/league_team_match.parquet" in files
    entry = files[f"{base}2023/league_standing.parquet"]
    assert entry["fuentes"] == ["wikipedia"] and "CC BY-SA" in entry["atribucion"][0]
    row = pq.read_table(out / "publico" / entry["ruta"]).to_pylist()[0]
    assert row["team_uid"] == "verde" and row["pf"] is None and row["season_year"] == 2023
    for name in ("league_team_match", "team_strength", "league_situation", "league_player_season"):
        assert f"{base}2026/{name}.parquet" in files


def test_el_club_es_el_del_fixture() -> None:
    result = {"source_game_id": "g", "home_team_id": 1, "away_team_id": 2, "home_name": "Nuevo",
              "away_name": "Rojo"}  # fmt: skip
    game = result | {"home_team_id": 9, "home_name": "Viejo"}
    stats = [{"source_game_id": "g", "team_id": 9}]
    tables = {"league_result": [result], "game": [game], "team_game_stats": stats, "player_game_stats": []}
    games, box, _ = ep.official_teams(tables)
    assert games[0]["home_name"] == "Nuevo" and box[0]["team_id"] == 1
    assert stats[0]["team_id"] == 9  # el crudo no se toca


def test_en_una_liga_de_wikipedia_manda_la_tabla_del_articulo(tmp_path: Path) -> None:
    league = ep.League("w", "PAR", "par-w", "W", "wikipedia", tmp_path / "w", calendar_year=True)
    game = {"source_game_id": "wiki-1", "played_at": "2024-05-01T00:00:00", "home_team_id": 1,
            "away_team_id": 2, "home_name": "Uno", "away_name": "Dos", "home_points": 70,
            "away_points": 60}  # fmt: skip
    table = {"posicion": 1, "team_name": "Dos", "pj": 10, "pg": 9, "pp": 1, "pct": 0.9, "grupo": ""}
    _write(league.folder / "2024", "league_result", [game])
    _write(league.folder / "2024", "league_standing", [table])
    out = tmp_path / "out"
    ep.export(out, [league])
    path = out / "publico/pais=PAR/liga=par-w/temporada=2024/league_standing.parquet"
    assert [(r["team_name"], r["pj"]) for r in pq.read_table(path).to_pylist()] == [("Dos", 10)]


def test_keep_coverage_conserva_lo_que_la_corrida_no_toco(tmp_path: Path) -> None:
    row = {"competition_uid": "uru-liga-uruguaya", "temporada": 2025, "tabla": "league_result", "filas": 3}
    ep.write_file(tmp_path / ep.COVERAGE, [row], ep.TABLES["coverage"], ["pelotheta"])
    (tmp_path / "manifest.json").write_text('{"archivos": []}', "utf-8")
    ep.keep_coverage(tmp_path, [{**row, "filas": 9}, {**row, "competition_uid": "bra-nbb"}])
    saved = pq.ParquetFile(tmp_path / ep.COVERAGE).read().to_pylist()
    assert [(r["competition_uid"], r["filas"]) for r in saved] == [("bra-nbb", 3), ("uru-liga-uruguaya", 3)]


def test_zona_estimada() -> None:
    base = {"per36_orb": 1.0, "per36_blk": 0.5}
    rows: list[dict[str, Any]] = [
        {**base, "per36_reb": float(i), "per36_ast": float(12 - i)} for i in range(12)
    ]
    ep.estimate_zones(rows, rows)
    assert [r["zona_estimada"] for r in rows] == ["Exterior"] * 5 + ["Alero"] * 3 + ["Interior"] * 4


def test_predictor_usa_solo_las_ultimas_temporadas(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Con todo el historial la exportación crece al cuadrado: cada temporada mira MAX_SEASONS."""
    for year in range(2015, 2021):
        folder = tmp_path / "laliga" / str(year)
        folder.mkdir(parents=True)
        (folder / "league_result.csv").write_text(
            "source_game_id,played_at,home_team_id,away_team_id,home_name,away_name,home_points,away_points\n"
            f"g{year},{year}-10-01 21:00:00,1,2,Uno,Dos,80,70\n",
            "utf-8",
        )
    seen: list[set[str]] = []

    def fake_model(rows: list[dict[str, Any]], _: object) -> list[dict[str, Any]]:
        seen.append({r["source_game_id"] for r in rows})
        return []

    monkeypatch.setattr("pipeline.league_tables.model", fake_model)
    ep.league_tables(ep.League("laliga", "ARG", "arg-liga-nacional", "Liga Nacional", "lnb", tmp_path))
    assert {"g2018", "g2019", "g2020"} in seen
    assert max(map(len, seen)) == MAX_SEASONS


def test_en_actions_el_permiso_es_de_cada_dataset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HF_OIDC_RESOURCE", "")
    monkeypatch.setattr("huggingface_hub.get_token", lambda: os.environ["HF_OIDC_RESOURCE"])
    assert ep.hub_token("a/b") == ""  # fuera de Actions no pide permiso temporal
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", "https://x.test")
    assert ep.hub_token("a/publico") == "datasets/a/publico"
    assert ep.hub_token("a/privado") == "datasets/a/privado"

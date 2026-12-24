"""Brasil, Chile y Wikipedia en `pipeline.run`: carpeta de la temporada y atribución hasta el manifest."""

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from pipeline import export_parquet as ex
from pipeline import run
from sources import chile, lnb, wikipedia_leagues

_GAME = lnb.FixtureGame(
    source_game_id="wiki-0000000001", played_at=datetime(2025, 5, 3), home_name="Uno", away_name="Dos",
    home_team_id=1, away_team_id=2, home_route="uno", away_route="dos", home_points=80, away_points=70,
    league="ecu-basquet-pro",
)  # fmt: skip
_ROW = {"posicion": 1, "team_name": "Uno", "pj": 1, "pg": 1, "pp": 0, "pf": None, "pc": None, "dif": None,
        "puntos": 2, "pct": 1.0}  # fmt: skip


def test_wikipedia_sin_temporada_actual_guarda_la_ultima_con_su_ano(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    last = date.today().year - 1
    link = "https://es.wikipedia.org/wiki/X?oldid=7"

    def fetch(client: object, league: str, season: int) -> tuple[list[object], list[dict[str, object]]]:
        wikipedia_leagues.ATTRIBUTION[league, season] = [link]
        if season != last:
            return [], []
        return [_GAME], [{**_ROW, "grupo": "A"}, {**_ROW, "grupo": "B"}]

    monkeypatch.setattr(wikipedia_leagues, "fetch_season", fetch)
    monkeypatch.setattr(run, "PROCESSED_DIR", tmp_path)
    summary = run.run_wikipedia("ecu-basquet-pro")
    folder = tmp_path / "ecu-basquet-pro" / str(last)
    assert summary["season"] == last
    assert (folder / "league_standing.csv").exists()
    assert not (folder.parent / "league_result.csv").exists()

    league = ex.League("ecu-basquet-pro", "ECU", "ecu-basquet-pro", "Liga", "wikipedia", folder.parent, True)
    manifest = ex.export(tmp_path / "out", [league])["publico"]
    standing = next(f for f in manifest["archivos"] if f["tabla"] == "league_standing")
    assert standing["filas"] == 2  # una por grupo
    assert f"temporada={last}" in standing["ruta"]
    assert any(link in a for a in standing["atribucion"])
    assert {f["tabla"] for f in manifest["archivos"]} >= {"league_result", "league_team_match"}


def test_liga_con_box_score_sin_nada_actual_va_a_la_carpeta_de_su_ano(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    last = date.today().year - 1
    game = _GAME.model_copy(update={"league": chile.CODE})

    def no_match(client: object, game: object) -> None:
        raise lnb.ParseError("sin box")

    monkeypatch.setattr(chile, "fetch_season", lambda c, code, year: [game] if year == last else [])
    monkeypatch.setattr(chile, "fetch_match", no_match)
    monkeypatch.setattr(run, "PROCESSED_DIR", tmp_path)
    summary = run.run(start=date(2026, 9, 1), end=date.today(), force=False, whole_league=True,
                      league=chile.CODE)  # fmt: skip
    assert summary["season"] == last
    assert (tmp_path / chile.CODE / str(last) / "league_result.csv").exists()
    assert json.loads((tmp_path / chile.CODE / str(last) / "last_run.json").read_text("utf-8"))["failed"]

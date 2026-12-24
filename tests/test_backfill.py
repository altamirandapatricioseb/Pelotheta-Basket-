"""Historial: qué falta, corte por tiempo y temporada en curso según la fecha."""

from datetime import date
from typing import Any

import pytest

from pipeline import backfill, run
from pipeline.season import current_season


def test_temporada_en_curso_cambia_en_septiembre() -> None:
    assert current_season(date(2027, 8, 31)) == 2026
    assert current_season(date(2027, 9, 1)) == 2027
    assert run.current_year("laliga", date(2027, 1, 5)) == 2026
    assert run.current_year("spb", date(2027, 1, 5)) == 2027


def test_pendientes_de_la_mas_nueva_a_la_mas_vieja_sin_lo_publicado() -> None:
    manifest = {
        "archivos": [
            {"ruta": "pais=BRA/liga=bra-nbb/temporada=2025/league_result.parquet"},
            {"ruta": "pais=BRA/liga=bra-nbb/temporada=2024/team_strength.parquet"},
            {"ruta": "referencia/coverage.parquet"},
        ]
    }
    jobs = backfill.pending(backfill.done(manifest), date(2026, 12, 24))
    assert ("bra-nbb", 2025) not in jobs
    assert ("bra-nbb", 2024) in jobs  # sin resultados ni tabla no cuenta como publicada
    assert ("bra-nbb", 2026) not in jobs  # la temporada en curso es de la exportación diaria
    years = [year for _, year in jobs]
    assert years == sorted(years, reverse=True)
    assert backfill.pending(set(), date(2027, 9, 1))[0][1] == 2026


def test_corta_por_tiempo_y_sigue_si_una_falla(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[int] = []

    def fake_run(*, season_year: int, **_: object) -> dict[str, Any]:
        asked.append(season_year)
        if season_year == 2025:
            raise ValueError("se cayó la fuente")
        return {"rows": {"league_result": 0 if season_year == 2024 else 9}, "games_loaded": 0}

    monkeypatch.setattr(run, "run", fake_run)
    ticks = iter([0, 0, 1, 2, 3, 61])
    jobs = [("lub", y) for y in (2025, 2024, 2023, 2022, 2021)]
    assert backfill.collect(jobs, 1, clock=lambda: float(next(ticks))) == [("lub", 2023), ("lub", 2022)]
    assert asked == [2025, 2024, 2023, 2022]

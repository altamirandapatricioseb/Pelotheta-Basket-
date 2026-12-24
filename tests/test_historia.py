"""Temporadas pasadas: ventana de fechas, carpeta de salida y elección de la competición."""

from datetime import date

import pytest

from pipeline import run
from pipeline.export_parquet import season_of
from sources import fiba_livestats
from sources.lnb import ParseError, month_windows

_NAMES = {
    1339: "Liga Uruguaya de Basquetbol 2010",
    332: "Liga Uruguaya de Basquetbol 2010-2011",
    28807: "LUB 2020/2021",
    39840: "Liga Uruguaya de Basquetbol 2024/2025",
    48785: "LUB 26/27",
    50123: "Amistosos LUB 2026",
    38427: "SPB 2024",
    48459: "SPB2026",
}
_HTML = "".join(f'<a href="competition/{i}/schedule">{n}</a>' for i, n in _NAMES.items())


def test_ventana_de_temporada() -> None:
    start, end = run.season_window(2020)
    assert (start, end) == (date(2020, 7, 1), date(2021, 6, 30))
    assert season_of(start.isoformat()) == season_of(end.isoformat()) == 2020
    assert len(month_windows(start, end)) == 12


def test_carpeta_de_temporada_pasada_no_pisa_la_actual() -> None:
    assert run.processed_dir("laliga", 2020) == run.PROCESSED_DIR / "laliga" / "2020"
    assert run.processed_dir("spb", 2024) == run.PROCESSED_DIR / "spb" / "2024"
    assert run.processed_dir("laliga") == run.PROCESSED_DIR


@pytest.mark.parametrize(("year", "league"), [(2026, "laliga"), (2026, "spb"), (1999, "lub")])
def test_temporada_actual_o_absurda_se_rechaza(year: int, league: str) -> None:
    with pytest.raises(ValueError):
        run.check_season(year, league, date(2026, 12, 24))


@pytest.mark.parametrize(
    ("league", "year", "expected"),
    [
        ("lub", None, 48785),
        ("lub", 2026, 48785),
        ("lub", 2024, 39840),
        ("lub", 2020, 28807),
        ("lub", 2010, 332),
        ("spb", None, 48459),
        ("spb", 2024, 38427),
    ],
)
def test_competicion_por_temporada(league: str, year: int | None, expected: int) -> None:
    assert fiba_livestats.current_competition(_HTML, league, year) == expected


def test_temporada_sin_competicion() -> None:
    with pytest.raises(ParseError):
        fiba_livestats.current_competition(_HTML, "spb", 2019)


def test_id_de_partido_viejo_de_cinco_cifras() -> None:
    html = (
        '<div class="match-wrap STATUS_COMPLETE" id="extfix_23449">'
        '<span class="team-name-full">Uno</span><span class="team-name-full">Dos</span>'
        '<div class="fake-cell">70</div><div class="fake-cell">60</div>'
        '<div class="match-time"><span>3 abr 2014 20:00</span></div></div>'
    )
    assert fiba_livestats.parse_schedule(html, "lub")[0].source_game_id == "fls-023449"


def test_fases_del_menu() -> None:
    base = "https://x/fubb/es/competition/1/schedule?phaseName="
    html = (f'<a href="{base}Fase regular&amp;">R</a><a href="{base}Playoffs&amp;">P</a>'
            f'<a href="{base}Playoffs&amp;poolNumber=1">A</a>')  # fmt: skip
    assert fiba_livestats.phase_names(html) == ["Fase regular", "Playoffs"]

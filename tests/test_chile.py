"""Primera de Chile: elegir las competiciones de la temporada y juntar las fases del fixture."""

from __future__ import annotations

from types import SimpleNamespace

from sources import chile


def _row(game_id: int, day: int, home: str, away: str) -> str:
    return f"""<div class="match-wrap STATUS_COMPLETE" id="extfix_{game_id}">
      <div class="match-time"><h6>Fecha / Hora: </h6><span>{day} ene. 2025 19:00</span></div>
      <span class="team-name-full">{home}</span><div class="fake-cell">75</div>
      <span class="team-name-full">{away}</span><div class="fake-cell">90</div></div>"""


DROPDOWN = """
<option value = "https://x/fdbch/es/competition/40712/schedule"  >LIGA DOS 2026
<option value = "https://x/fdbch/es/competition/42107/schedule"  >LNB Supercopa 2026</option>
<option value = "https://x/fdbch/es/competition/50001/schedule"  >Liga CHERY by CECINAS 2026</option>
"""


class _Client:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def get(self, url: str, **_: object) -> SimpleNamespace:
        self.urls.append(url)
        if url.endswith("/fdbch/es/schedule"):
            html = DROPDOWN
        elif url.endswith("/50001/schedule"):  # la portada muestra solo la fase en curso
            html = '<a href="https://x/schedule?phaseName=Fase regular&amp;"></a>'
            html += '<a href="https://x/schedule?phaseName=Play in&amp;"></a>'
        elif url.endswith("Fase%20regular"):
            html = _row(2610260, 12, "CD ESPANOL TALCA", "SPORTIVA ITALIANA")
        else:
            html = _row(2610315, 19, "COLEGIO LOS LEONES", "MUN. PUENTE ALTO")
        return SimpleNamespace(status=200, text=lambda: html)


def test_competitions_of_a_season() -> None:
    assert chile.competitions(DROPDOWN, 2026) == [50001]
    assert chile.competitions(DROPDOWN, 2025) == [40277, 42131]
    assert chile.competitions(DROPDOWN, 2027) == []


def test_fetch_season_reads_every_phase() -> None:
    client = _Client()
    games = chile.fetch_season(client, "chi-liga-nacional", 2026)  # type: ignore[arg-type]
    assert [g.source_game_id for g in games] == ["fls-2610260", "fls-2610315"]
    assert games[0].league == "chi-liga-nacional"
    assert (games[0].home_points, games[0].away_points) == (75, 90)
    assert any(url.endswith("phaseName=Play%20in") for url in client.urls)

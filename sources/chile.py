"""Liga Nacional de Básquetbol de Chile (primera), sobre FIBA LiveStats (organización `fdbch`).

Sondeo del 24-dic-2026: el fixture público trae la temporada 2025 en dos competiciones (apertura y
«Transición») y ninguna de la 2026; la API del sitio propio de la liga pide autenticación y no se usa.
La página de fixture muestra una sola fase por vez, así que se pide cada fase. El box score y las
jugadas los lee `sources.fiba_livestats`; mismo tratamiento de licencia que ahí.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from sources import fiba_livestats as fls
from sources.http_client import PoliteClient
from sources.lnb import FixtureGame, MatchData, ParseError

SOURCE = fls.SOURCE
CODE = "chi-liga-nacional"
LEAGUES = {
    CODE: {
        "country": "CHI",
        "competition_uid": CODE,
        "name": "Liga Nacional de Básquetbol",
        "calendar_year": True,
    }
}
_ORG = f"{fls.HOSTED_URL}/fdbch/es"
# Las de 2025 van fijas porque la segunda no tiene el año en el nombre.
_COMPETITIONS = {2025: [40277, 42131]}


def competitions(html: str, season: int) -> list[int]:
    """Ids de las competiciones de primera de esa temporada; vacío si todavía no se publicó."""
    if season in _COMPETITIONS:
        return _COMPETITIONS[season]
    name = rf"(Liga CHERY .*|LNB |Liga Nacional de B[aá]squetbol ){season}"
    return [
        int(cid)
        for cid, label in re.findall(r'competition/(\d+)/schedule"[^>]*>([^<]+)<', html)
        if re.fullmatch(name, label.strip(), re.IGNORECASE)
    ]


def _page(client: PoliteClient, url: str) -> str:
    page = client.get(url, use_cache=False)
    if page.status != 200:
        raise ParseError(f"fixture Chile: HTTP {page.status}")
    return page.text()


def fetch_season(client: PoliteClient, league: str, season: int) -> list[FixtureGame]:
    games: dict[str, FixtureGame] = {}
    for competition in competitions(_page(client, f"{_ORG}/schedule"), season):
        url = f"{_ORG}/competition/{competition}/schedule"
        first = _page(client, url)
        phases = sorted(set(re.findall(r'schedule\?phaseName=([^&"]+)', first)))
        for html in [_page(client, f"{url}?phaseName={quote(p)}") for p in phases] or [first]:
            games.update({g.source_game_id: g for g in fls.parse_schedule(html, league)})
    return sorted(games.values(), key=lambda g: g.played_at)


def fetch_match(client: PoliteClient, game: FixtureGame) -> MatchData:
    result = client.get(fls.data_url(game.source_game_id.removeprefix("fls-")))
    if result.status != 200:
        raise ParseError(f"partido {game.source_game_id}: HTTP {result.status}")
    return fls.parse_match(result.json())

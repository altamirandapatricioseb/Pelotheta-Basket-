"""Ligas sin estadísticas propias, desde el artículo de cada temporada en Wikipedia.

Se lee el wikitexto con `/wiki/<título>?action=raw`: el robots.txt permite esa ruta y no la API
(`/w/`), así que no hay búsqueda y los títulos de cada liga están escritos acá. El contenido es
CC BY-SA: `ATTRIBUTION[(liga, temporada)]` guarda el enlace permanente (artículo y revisión).

Los cruces sin fecha (matrices «sports results», llaves) no se inventan: queda la tabla.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator, Mapping
from datetime import datetime
from typing import Any
from urllib.parse import quote

from sources import lnb
from sources.fiba_livestats import stable_id
from sources.http_client import PoliteClient

SOURCE = "wikipedia"
BASE_URL = "https://es.wikipedia.org"

# código → (país, nombre, títulos de una temporada)
_LEAGUES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "col-liga-profesional": (
        "Colombia",
        "Liga Profesional de Baloncesto",
        ("Liga Colombiana de Baloncesto {}-I", "Liga Colombiana de Baloncesto {}-II"),
    ),
    "par-liga-nacional": ("Paraguay", "Liga Nacional", ("Liga Nacional de Básquetbol {} (Paraguay)",)),
    "ecu-basquet-pro": ("Ecuador", "Liga Básquet Pro", ("Liga Ecuatoriana de Baloncesto {}",)),
    "per-liga-nacional": ("Perú", "Liga Nacional", ("Liga Nacional de Basketball de {}",)),
    "bol-libobasquet": ("Bolivia", "Libobásquet", ("Liga Boliviana de Básquetbol {}",)),
    "arg-liga-federal": ("Argentina", "Liga Federal", ("Liga Federal de Básquetbol {}",)),
    "chi-liga-dos": ("Chile", "Liga DOS", ("Liga DOS {}",)),
}
# Temporadas pasadas de las dos ligas de la LNB: el fixture oficial solo da la temporada en curso.
# Las temporadas van de septiembre a junio: el título lleva «2024-25».
HISTORY: dict[str, tuple[str, ...]] = {
    "laliga": ("Liga Nacional de Básquet {}-{}",),
    "laligaargentina": ("La Liga Argentina (básquet) {}-{}", "Torneo Nacional de Ascenso {}-{}"),
}
LEAGUES: dict[str, dict[str, Any]] = {
    code: {"country": country, "competition_uid": code, "name": name, "calendar_year": True}
    for code, (country, name, _) in _LEAGUES.items()
}
ATTRIBUTION: dict[tuple[str, int], list[str]] = {}

MONTHS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]  # fmt: skip
COLUMNS = {
    "posicion": {"pos", "pos."},
    "team_name": {"equipo", "equipos", "club"},
    "pj": {"pj"},
    "pg": {"pg"},
    "pp": {"pp"},
    "pf": {"pf", "ptfa", "gf", "cf", "af"},
    "pc": {"pc", "ptco", "gc", "cc", "ec"},
    "dif": {"dif"},
    "puntos": {"pts", "puntos"},
}
GENERIC_HEADINGS = {"tabla de posiciones", "clasificacion"}
TABLE_RE = re.compile(r"^\{\|(.*?)^\|\}", re.S | re.M)
HEADING_RE = re.compile(r"^(=+)\s*(.*?)\s*\1\s*$", re.M)
TEMPLATE_RE = re.compile(r"\{\{\s*(Partido de baloncesto|#invoke:\s*Sports table)\s*\|", re.I)


class ParseError(Exception):
    """Wikipedia no respondió como se esperaba."""


def _norm(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", plain).strip().lower()


def clean(text: str) -> str:
    """Texto visible de un fragmento de wikitexto."""
    text = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>|<sup>.*?</sup>", "", text, flags=re.S)
    text = re.sub(r"\{\{\s*(?:abreviatura|abreviación)\s*\|([^|{}]*)\|[^{}]*\}\}", r"\1", text, flags=re.I)
    text = re.sub(r"\{\{(?:nowrap|small|nobr)\|([^{}]*)\}\}", r"\1", text, flags=re.I)
    while (stripped := re.sub(r"\{\{[^{}]*\}\}", "", text)) != text:
        text = stripped
    text = re.sub(r"\[\[(?:Archivo|File):[^\]]*\]\]", "", text, flags=re.I)
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", text)
    text = re.sub(r"<[^>]+>|'{2,}", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _split_top(text: str, sep: str) -> list[str]:
    """Parte en `sep` fuera de [[…]] y {{…}}."""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(text):
        two = text[i : i + 2]
        if two in ("[[", "{{"):
            depth, i = depth + 1, i + 2
        elif two in ("]]", "}}"):
            depth, i = max(depth - 1, 0), i + 2
        elif depth == 0 and text.startswith(sep, i):
            parts.append(text[start:i])
            i += len(sep)
            start = i
        else:
            i += 1
    parts.append(text[start:])
    return parts


def _cell(raw: str) -> tuple[str, int, int]:
    """(texto, rowspan, colspan): lo anterior al primer «|» suelto son atributos."""
    parts = _split_top(raw, "|")
    is_attrs = len(parts) > 1 and ("=" in parts[0] or not parts[0].strip())
    attrs, content = (parts[0], "|".join(parts[1:])) if is_attrs else ("", raw)
    spans = (re.search(rf"{name}\s*=\s*\"?(\d+)", attrs, re.I) for name in ("rowspan", "colspan"))
    down, across = (int(m.group(1)) if m else 1 for m in spans)
    return clean(content), down, min(across, 30)


def table_rows(body: str) -> tuple[list[str], list[list[str]]]:
    """Encabezados y filas de datos con los rowspan y colspan ya repartidos."""
    headers: list[str] = []
    rows: list[list[str]] = []
    carry: dict[int, tuple[int, str]] = {}  # columna → (filas que faltan, valor)
    for chunk in re.split(r"^\s*(?:\|-|\{\{!\}\}-).*$", body, flags=re.M):
        cells: list[tuple[str, int, int]] = []
        is_header = False
        for line in map(str.lstrip, chunk.splitlines()):
            if line.startswith("!"):
                is_header = True
                cells += [_cell(c) for c in _split_top(line[1:], "!!")]
            elif line.startswith("|") and not line.startswith(("|+", "|}")):
                cells += [_cell(c) for c in _split_top(line[1:], "||")]
        if not cells:
            continue
        if is_header:
            for text, _, across in cells:
                # «Equipo» con colspan=2 abarca también la columna de la posición: el nombre va en la última.
                headers += [""] * (across - 1 if _norm(text) in COLUMNS["team_name"] else 0) + [text]
            continue
        row: list[str] = []
        pending = iter([(text, down) for text, down, across in cells for _ in range(across)])
        while True:
            col = len(row)
            if col in carry:
                left, value = carry.pop(col)
                if left > 1:
                    carry[col] = (left - 1, value)
            else:
                nxt = next(pending, None)
                if nxt is None:
                    break
                value, span = nxt
                if span > 1:
                    carry[col] = (span - 1, value)
            row.append(value)
        rows.append(row)
    return headers, rows


def _group(text: str, end: int) -> str | None:
    """Zona o fase de una tabla: las secciones que la contienen y las líneas «;Grupo A»."""
    path: dict[int, str] = {}
    last = 0
    for m in HEADING_RE.finditer(text, 0, end):
        level = len(m.group(1))
        path = {k: v for k, v in path.items() if k < level} | {level: clean(m.group(2))}
        last = m.end()
    marks = {
        label[:4]: label  # «Conf»erencia / «Grup»o (el artículo trae «Confeencia»)
        for raw in re.findall(r"^\*?;(.+)$", text[last:end], re.M)
        if (label := clean(raw))
    }
    names = [*(path[k] for k in sorted(path)), *marks.values()]
    return " · ".join(n for n in names if _norm(n) not in GENERIC_HEADINGS) or None


def _number(text: str | None) -> int | None:
    m = re.fullmatch(r"\s*([+−–-]?)\s*(\d+)\.?\s*", text or "")
    if not m:
        return None
    return int(m.group(2)) if m.group(1) in ("", "+") else -int(m.group(2))


def _standing(values: Mapping[str, str | None], rank: int, group: str | None) -> dict[str, Any] | None:
    """Fila con las claves del contrato (más `grupo`); None si no trae equipo, ganados y perdidos."""
    n = {key: _number(values.get(key)) for key in COLUMNS if key != "team_name"}
    name = values.get("team_name")
    # Un «equipo» sin letras («86», «100.0», «14-4»): columnas corridas, ningún dato de la fila vale.
    if not re.search(r"[^\W\d_]", name or "") or n["pg"] is None or n["pp"] is None:
        return None
    pj = n["pj"] if n["pj"] is not None else n["pg"] + n["pp"]
    if n["dif"] is None and n["pf"] is not None and n["pc"] is not None:
        n["dif"] = n["pf"] - n["pc"]
    return {
        **n,
        "posicion": n["posicion"] or rank,
        "team_name": name,
        "pj": pj,
        "pct": round(n["pg"] / pj, 3) if pj else None,
        "grupo": group,
    }


def _templates(text: str) -> Iterator[tuple[int, str, dict[str, str]]]:
    """(posición, nombre, parámetros) de los partidos y las tablas «Sports table»."""
    for m in TEMPLATE_RE.finditer(text):
        depth, i = 0, m.start()
        while i < len(text):
            if text.startswith("{{", i):
                depth, i = depth + 1, i + 2
            elif text.startswith("}}", i):
                depth, i = depth - 1, i + 2
                if not depth:
                    break
            else:
                i += 1
        parts = _split_top(text[m.start() + 2 : i - 2], "|")[1:]
        pairs = (p.partition("=") for p in parts)
        yield m.start(), m.group(1), {k.strip(): v.strip() for k, sep, v in pairs if sep}


def _uncomment(wikitext: str) -> str:
    return re.sub(r"<!--.*?-->", "", wikitext, flags=re.S)


def parse_standings(wikitext: str) -> list[dict[str, Any]]:
    text = _uncomment(wikitext)
    out: list[dict[str, Any]] = []
    for table in TABLE_RE.finditer(text):
        headers, rows = table_rows(table.group(1))
        names = [_norm(h) for h in headers]
        cols = {key: [i for i, n in enumerate(names) if n in opts] for key, opts in COLUMNS.items()}
        # PG repetido = tabla que mezcla fase regular y playoffs: no se sabe cuál es cuál.
        if any(len(cols[key]) != 1 for key in ("team_name", "pg", "pp")):
            continue
        offset = names.index("pos") if "pos" in names else 0  # antes de «Pos» va el título
        group = _group(text, table.start())
        rank = 0
        for row in rows:
            values: dict[str, str | None] = {
                k: row[i[0] - offset] for k, i in cols.items() if i and 0 <= i[0] - offset < len(row)
            }
            if standing := _standing(values, rank + 1, group):
                rank += 1
                out.append(standing)
    for start, name, params in _templates(text):
        if not name.startswith("#"):
            continue
        numbered = sorted((int(k[4:]), v) for k, v in params.items() if re.fullmatch(r"team\d+", k))
        codes = [c.strip() for c in params.get("team_order", "").split(",") if c.strip()]
        group = _group(text, start)
        for rank, code in enumerate(codes or [v for _, v in numbered], start=1):
            keys = (("pg", "win"), ("pp", "loss"), ("pf", "gf"), ("pc", "ga"))
            values = {key: params.get(f"{source}_{code}") for key, source in keys}
            values["team_name"] = clean(params.get(f"name_{code}", "")) or code
            if standing := _standing(values, rank, group):
                out.append(standing)
    return out


def _played_at(day: str, hour: str, season: int) -> datetime | None:
    """Hora local sin zona (como FIBA LiveStats); sin hora publicada queda 00:00."""
    m = re.search(r"(\d{1,2})\s+de\s+([a-záéíóú]+)(?:\s+(?:de\s+)?(\d{4}))?", day, re.I)
    if not m:
        return None
    month = _norm(m.group(2)).replace("setiembre", "septiembre")
    if month not in MONTHS:
        return None
    t = re.search(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b", hour) or re.search(r",\s*(\d{1,2}):(\d{2})", day)
    hour_, minute = (int(x) for x in t.groups()) if t else (0, 0)
    try:
        return datetime(int(m.group(3) or season), MONTHS.index(month) + 1, int(m.group(1)), hour_, minute)
    except ValueError:
        return None


def parse_games(wikitext: str, season: int) -> list[tuple[datetime, str, str, int, int]]:
    """(fecha, local, visitante, puntos local, puntos visitante) de los partidos jugados y fechados."""
    text = _uncomment(wikitext)
    found: list[tuple[str, str, str, str, str]] = []  # día, hora, local, visitante, marcador
    for table in TABLE_RE.finditer(text):
        headers, rows = table_rows(table.group(1))
        names = [{"visita": "visitante"}.get(n, n) for n in map(_norm, headers)]
        if not {"local", "resultado", "visitante", "fecha"} <= set(names):
            continue
        cols = names[names.index("local") :]
        for row in rows:
            c = dict(zip(cols, row, strict=False))
            if {"resultado", "visitante", "fecha"} <= c.keys():
                found.append((c["fecha"], c.get("hora", ""), c["local"], c["visitante"], c["resultado"]))
    for _, name, p in _templates(text):
        if not name.startswith("#"):
            score = f"{clean(p.get('score1', ''))}-{clean(p.get('score2', ''))}"
            day, hour = clean(p.get("date", "")), p.get("time", "")
            found.append((day, hour, clean(p.get("team1", "")), clean(p.get("team2", "")), score))
    games = []
    for day, hour, home, away, score in found:
        points = re.match(r"(\d{1,3})\s*[-–—−]\s*(\d{1,3})", score)
        played_at = _played_at(day, hour, season)
        if not points or not played_at or not home or not away:
            continue
        a, b = int(points.group(1)), int(points.group(2))
        if a != b and max(a, b) <= 250:  # en básquet no hay empates: es un dato mal cargado
            games.append((played_at, home, away, a, b))
    return games


def _full_name(short: str, names: list[str]) -> str:
    """«Toros» → «Toros del Valle» si un único equipo de la tabla contiene esas palabras."""
    words = set(_norm(short).split())
    exact = [n for n in names if _norm(n) == _norm(short)]
    matches = exact or [n for n in names if words <= set(_norm(n).split())]
    return matches[0] if len(matches) == 1 else short


def _route(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _norm(name)).strip("-") or "equipo"


def parse_season(
    wikitext: str, league: str, season: int
) -> tuple[list[lnb.FixtureGame], list[dict[str, Any]]]:
    table = parse_standings(wikitext)
    names = sorted({row["team_name"] for row in table})
    games: dict[str, lnb.FixtureGame] = {}
    for played_at, home, away, home_points, away_points in parse_games(wikitext, season):
        home, away = _full_name(home, names), _full_name(away, names)
        game_id = f"wiki-{stable_id(league, played_at.date().isoformat(), home, away):0>10}"
        games[game_id] = lnb.FixtureGame(
            source_game_id=game_id,
            played_at=played_at,
            home_name=home,
            away_name=away,
            home_team_id=int(stable_id(home)),
            away_team_id=int(stable_id(away)),
            home_route=_route(home),
            away_route=_route(away),
            home_points=home_points,
            away_points=away_points,
            league=league,
        )
    return sorted(games.values(), key=lambda g: g.played_at), table


def _get_article(client: PoliteClient, title: str) -> tuple[str, str] | None:
    """(wikitexto, enlace permanente) del artículo; None si no existe."""
    url = f"{BASE_URL}/wiki/{quote(title.replace(' ', '_'), safe='()_')}"
    page = client.get(url, use_cache=False)  # la página dice cuál es la revisión vigente
    if page.status == 404:
        return None
    revision = re.search(r'"wgRevisionId":(\d+)', page.text())
    if page.status != 200 or not revision:
        raise ParseError(f"{title}: HTTP {page.status} o página sin número de revisión")
    permalink = f"{url}?oldid={revision.group(1)}"
    raw = client.get(f"{permalink}&action=raw")
    if raw.status != 200:
        raise ParseError(f"{title}: el wikitexto respondió HTTP {raw.status}")
    return raw.text(), permalink


def fetch_season(
    client: PoliteClient, league: str, season: int
) -> tuple[list[lnb.FixtureGame], list[dict[str, Any]]]:
    """Partidos fechados y tabla de la temporada; dos listas vacías si no hay artículo."""
    games: list[lnb.FixtureGame] = []
    table: list[dict[str, Any]] = []
    permalinks = ATTRIBUTION[league, season] = []
    for template in HISTORY[league] if league in HISTORY else _LEAGUES[league][2]:
        article = _get_article(client, template.format(season, f"{(season + 1) % 100:02d}"))
        if article is None:
            continue
        permalinks.append(article[1])
        new_games, rows = parse_season(article[0], league, season)
        # Dos torneos en el año (Colombia): el sufijo -I / -II distingue sus tablas.
        if tournament := re.search(r"-(I{1,2})$", template):
            for row in rows:
                row["grupo"] = " · ".join(filter(None, (tournament.group(1), row["grupo"])))
        games += new_games
        table += rows
    return games, table

"""Exportador a Parquet de la capa fría (escala Conmebol, docs/plan-escala-conmebol.md).

Lee lo que la corrida dejó en `data/processed/` de cada liga (box scores de los dos equipos de todos los
partidos), lo parte por país, liga y temporada y escribe Parquet con zstd más un `manifest.json` con
versión, filas, hash y licencia de cada archivo. Separa lo publicable de lo que no se puede
redistribuir, igual que Pelotheta fútbol:

- `publico/`: resultados (hechos, citando la fuente) y cálculos propios (tabla, ratings, promedios cada
  36 minutos y percentiles contra la liga).
- `privado/`: el crudo de la fuente (box score por jugador, parciales, tiros y play-by-play). Las ligas
  cargan sus partidos en FIBA LiveStats (Genius Sports), que no licencia la redistribución: `push` lo
  sube solo a un dataset privado.

Formato versionado: cada Parquet lleva `schema_version` en sus metadatos. Si cambia una columna, sube
SCHEMA_VERSION y se anota la migración en docs/formato-parquet.md.

Uso:
    uv run python -m pipeline.export_parquet --out <carpeta>          # solo escribe
    uv run python -m pipeline.export_parquet --out <carpeta> --push   # y sube a Hugging Face
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

SCHEMA_VERSION = 1
ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"

OPEN_SOURCES = {
    "lnb": "Liga Nacional de Básquet (laliganacional.com.ar): resultados, citando la fuente",
    "fiba_livestats": "FIBA LiveStats (Genius Sports) de cada federación: resultados, citando la fuente",
    "pelotheta": "Cálculo propio de Pelotheta Θ",
}


@dataclass(frozen=True)
class League:
    code: str  # delegación o código de la fuente
    country: str  # FIBA, como en web/config/teams.ts
    uid: str  # competition_uid estable
    name: str
    source: str
    folder: Path
    calendar_year: bool = False  # temporada de enero a diciembre (Venezuela), no de septiembre a junio


LEAGUES = [
    League("laliga", "ARG", "arg-liga-nacional", "Liga Nacional", "lnb", PROCESSED),
    League(
        "laligaargentina", "ARG", "arg-liga-argentina", "Liga Argentina", "lnb", PROCESSED / "laligaargentina"
    ),
    League("lub", "URU", "uru-liga-uruguaya", "Liga Uruguaya", "fiba_livestats", PROCESSED / "lub"),
    League(
        "spb",
        "VEN",
        "ven-superliga",
        "Superliga Profesional",
        "fiba_livestats",
        PROCESSED / "spb",
        calendar_year=True,
    ),
]


@dataclass(frozen=True)
class Table:
    name: str
    license: str  # "abierta" o "restringida"
    note: str


TABLES = {
    t.name: t
    for t in [
        Table("league_result", "abierta", "Resultados de liga (hechos, citando la fuente)"),
        Table("league_standing", "abierta", "Tabla: cálculo propio sobre los resultados"),
        Table("league_team_season", "abierta", "Ratings de equipo (posesiones, ORtg, DRtg): cálculo propio"),
        Table(
            "league_player_season",
            "abierta",
            "Promedios cada 36 y percentiles contra la liga: cálculo propio",
        ),
        Table("coverage", "abierta", "Cobertura por liga, temporada y tabla: cálculo propio"),
        # Crudo de la fuente: FIBA LiveStats no licencia su redistribución.
        Table("game", "restringida", "Partidos con DT y validación del play-by-play"),
        Table("game_period_score", "restringida", "Parciales por cuarto"),
        Table("team_game_stats", "restringida", "Box score de equipo por partido"),
        Table("player_game_stats", "restringida", "Box score por jugador y partido"),
        Table("shot", "restringida", "Mapa de tiro con coordenadas"),
        Table("play_by_play_event", "restringida", "Play-by-play validado contra el box score"),
    ]
}
RAW_TABLES = (
    "game",
    "game_period_score",
    "team_game_stats",
    "player_game_stats",
    "shot",
    "play_by_play_event",
)
MIN_SECONDS = 100 * 60  # percentiles solo con 100 minutos o más: con menos, el promedio cada 36 es ruido
PER36 = ("pts", "reb", "ast", "stl", "blk", "tov", "orb", "drb", "pf_drawn")


def slug(text: str) -> str:
    plain = unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def season_of(played_at: str, calendar_year: bool = False) -> int:
    """Año en que empieza la temporada: la LNB va de septiembre a junio (2026-27 -> 2026); las ligas de
    año calendario (Venezuela), el año del partido."""
    when = datetime.fromisoformat(played_at)
    return when.year if calendar_year or when.month >= 7 else when.year - 1


def _value(text: str) -> Any:
    """Los CSV traen todo como texto: números y booleanos vuelven a su tipo; vacío es null, nunca 0."""
    if text == "":
        return None
    if text in ("True", "False"):
        return text == "True"
    for cast in (int, float):
        try:
            return cast(text)
        except ValueError:
            pass
    return text


def read_csv(path: Path) -> list[dict[str, Any]]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return [{k: _value(v) for k, v in row.items()} for row in csv.DictReader(fh)]


# --- Cálculos propios (lo público) -------------------------------------------------------------------


def standings(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tabla por puntos FIBA (2 por victoria, 1 por derrota), diferencia y porcentaje."""
    teams: dict[str, dict[str, Any]] = {}
    for r in results:
        for side, other in (("home", "away"), ("away", "home")):
            name = str(r[f"{side}_name"])
            t = teams.setdefault(name, {"team_name": name, "team_uid": slug(name), "pj": 0, "pg": 0, "pp": 0,
                                        "pf": 0, "pc": 0})  # fmt: skip
            won = int(r[f"{side}_points"]) > int(r[f"{other}_points"])
            t["pj"] += 1
            t["pg" if won else "pp"] += 1
            t["pf"] += int(r[f"{side}_points"])
            t["pc"] += int(r[f"{other}_points"])
    rows = []
    for t in teams.values():
        t["dif"] = t["pf"] - t["pc"]
        t["puntos"] = 2 * t["pg"] + t["pp"]
        t["pct"] = round(t["pg"] / t["pj"], 3)
        rows.append(t)
    rows.sort(key=lambda t: (-t["puntos"], -t["dif"], t["team_name"]))
    return [{"posicion": i, **t} for i, t in enumerate(rows, 1)]


def possessions(t: dict[str, Any]) -> float:
    return float(t["fg2a"] + t["fg3a"] - t["orb"] + t["tov"] + 0.44 * t["fta"])


def team_seasons(games: list[dict[str, Any]], team_stats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Posesiones estimadas, ritmo y ratings cada 100 posesiones de cada equipo."""
    by_game: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for t in team_stats:
        by_game[t["source_game_id"]].append(t)
    names = {g["home_team_id"]: g["home_name"] for g in games} | {
        g["away_team_id"]: g["away_name"] for g in games
    }
    acc: dict[Any, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for pair in by_game.values():
        if len(pair) != 2:
            continue  # sin el rival no hay rating defensivo
        for own, opp in ((pair[0], pair[1]), (pair[1], pair[0])):
            a = acc[own["team_id"]]
            a["pj"] += 1
            a["pts"] += own["pts"]
            a["opp_pts"] += opp["pts"]
            a["poss"] += possessions(own)
            a["opp_poss"] += possessions(opp)
    rows = []
    for team_id, a in acc.items():
        name = str(names.get(team_id, team_id))
        ortg = 100 * a["pts"] / a["poss"] if a["poss"] else None
        drtg = 100 * a["opp_pts"] / a["opp_poss"] if a["opp_poss"] else None
        rows.append(
            {
                "team_name": name,
                "team_uid": slug(name),
                "pj": int(a["pj"]),
                "ritmo": round((a["poss"] + a["opp_poss"]) / 2 / a["pj"], 1),
                "ortg": round(ortg, 1) if ortg is not None else None,
                "drtg": round(drtg, 1) if drtg is not None else None,
                "nrtg": round(ortg - drtg, 1) if ortg is not None and drtg is not None else None,
            }
        )
    return sorted(rows, key=lambda r: r["team_name"])


def percentile(values: list[float], value: float) -> float:
    """Porcentaje de jugadores por debajo, con los empates a la mitad (0 a 100)."""
    below = sum(v < value for v in values)
    equal = sum(v == value for v in values)
    return round(100 * (below + 0.5 * equal) / len(values), 1)


def player_seasons(games: list[dict[str, Any]], lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Totales, promedios cada 36 minutos, TS% y eFG% de cada jugador, con percentiles contra la liga."""
    names = {g["home_team_id"]: g["home_name"] for g in games} | {
        g["away_team_id"]: g["away_name"] for g in games
    }
    acc: dict[tuple[Any, Any], dict[str, Any]] = {}
    for line in lines:
        key = (line["team_id"], line["source_player_id"])
        a = acc.setdefault(key, defaultdict(float) | {"name": line["name"]})
        a["pj"] += 1 if line["seconds"] else 0
        for stat in ("seconds", "pts", "fg2m", "fg2a", "fg3m", "fg3a", "ftm", "fta", "orb", "drb", "ast",
                     "stl", "tov", "blk", "pf_drawn"):  # fmt: skip
            a[stat] += line[stat] or 0
    rows = []
    for (team_id, pid), a in acc.items():
        if not a["seconds"]:
            continue
        a["reb"] = a["orb"] + a["drb"]
        fga = a["fg2a"] + a["fg3a"]
        shots = 2 * (fga + 0.44 * a["fta"])
        team = str(names.get(team_id, team_id))
        row: dict[str, Any] = {
            "player_id": str(pid),
            "player_name": a["name"],
            "team_name": team,
            "team_uid": slug(team),
            "pj": int(a["pj"]),
            "minutos": round(a["seconds"] / 60, 1),
            "pts": int(a["pts"]),
            "ts_pct": round(a["pts"] / shots, 3) if shots else None,
            "efg_pct": round((a["fg2m"] + 1.5 * a["fg3m"]) / fga, 3) if fga else None,
            **{f"per36_{s}": round(36 * 60 * a[s] / a["seconds"], 2) for s in PER36},
        }
        rows.append(row)
    qualified = [r for r in rows if r["minutos"] * 60 >= MIN_SECONDS]
    for stat in (*(f"per36_{s}" for s in PER36), "ts_pct", "efg_pct"):
        values = [r[stat] for r in qualified if r[stat] is not None]
        for r in rows:
            ok = r in qualified and r[stat] is not None and values
            r[f"pct_{stat}"] = percentile(values, r[stat]) if ok else None
    return sorted(rows, key=lambda r: (r["team_name"], -r["minutos"]))


# --- Escritura -----------------------------------------------------------------------------------------


def to_table(rows: list[dict[str, Any]]) -> pa.Table:
    cols = list(dict.fromkeys(k for r in rows for k in r))  # todas las claves, en orden de aparición
    return pa.Table.from_pydict({c: [r.get(c) for r in rows] for c in cols})


def write_file(path: Path, rows: list[dict[str, Any]], table: Table, sources: list[str]) -> dict[str, Any]:
    data = to_table(rows).replace_schema_metadata(
        {"schema_version": str(SCHEMA_VERSION), "tabla": table.name, "licencia": table.license,
         "fuentes": ",".join(sources)}
    )  # fmt: skip
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(data, path, compression="zstd", compression_level=9)
    body = path.read_bytes()
    return {
        "tabla": table.name,
        "filas": len(rows),
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "licencia": table.license,
        "fuentes": sources,
        "atribucion": [OPEN_SOURCES[s] for s in sources if s in OPEN_SOURCES],
        "nota": table.note,
    }


def league_tables(league: League) -> dict[int, dict[str, list[dict[str, Any]]]]:
    """Las tablas de una liga, por temporada. Sin datos procesados, vacío."""
    raw = {name: read_csv(league.folder / f"{name}.csv") for name in (*RAW_TABLES, "league_result")}
    season_by_game = {
        g["source_game_id"]: season_of(str(g["played_at"]), league.calendar_year)
        for g in raw["league_result"]
    }
    season_by_game |= {
        g["source_game_id"]: season_of(str(g["played_at"]), league.calendar_year) for g in raw["game"]
    }
    out: dict[int, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for name, rows in raw.items():
        for row in rows:
            season = season_by_game.get(row.get("source_game_id"))
            if season is not None:
                out[season][name].append(row)
    for tables in out.values():
        tables["league_standing"] = standings(tables["league_result"])
        tables["league_team_season"] = team_seasons(tables["game"], tables["team_game_stats"])
        tables["league_player_season"] = player_seasons(tables["game"], tables["player_game_stats"])
    return out


def export(out: Path, leagues: list[League] = LEAGUES) -> dict[str, dict[str, Any]]:
    files: dict[str, list[dict[str, Any]]] = {"publico": [], "privado": []}
    coverage = []
    for league in leagues:
        for season, tables in sorted(league_tables(league).items()):
            part = f"pais={league.country}/liga={league.uid}/temporada={season}"
            for name, rows in tables.items():
                table = TABLES[name]
                coverage.append({"competition_uid": league.uid, "liga": league.name, "pais": league.country,
                                 "temporada": season, "tabla": name, "filas": len(rows),
                                 "nivel": "completo" if rows else "sin_datos"})  # fmt: skip
                if not rows:
                    continue
                stamped = [{"competition_uid": league.uid, "season_year": season, **r} for r in rows]
                visibility = "publico" if table.license == "abierta" else "privado"
                sources = (
                    [league.source]
                    if name in (*RAW_TABLES, "league_result")
                    else ["pelotheta", league.source]
                )
                rel = f"{part}/{name}.parquet"
                files[visibility].append(
                    {"ruta": rel, **write_file(out / visibility / rel, stamped, table, sources)}
                )
    if coverage:
        rel = "referencia/coverage.parquet"
        entry = write_file(out / "publico" / rel, coverage, TABLES["coverage"], ["pelotheta"])
        files["publico"].append({"ruta": rel, **entry})
    now = datetime.now(UTC).isoformat(timespec="seconds")
    manifests = {}
    for visibility, entries in files.items():
        manifest = {"schema_version": SCHEMA_VERSION, "generado": now, "visibilidad": visibility,
                    "archivos": entries}  # fmt: skip
        (out / visibility).mkdir(parents=True, exist_ok=True)
        (out / visibility / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8"
        )
        manifests[visibility] = manifest
    (out / "publico" / "README.md").write_text(dataset_card(manifests["publico"]), "utf-8")
    return manifests


def dataset_card(manifest: dict[str, Any]) -> str:
    """Tarjeta del dataset (Hugging Face la exige): licencia, atribuciones y formato."""
    credits = sorted({a for f in manifest["archivos"] for a in f["atribucion"]})
    return "\n".join(
        [
            "---",
            "license: other",
            "license_name: mixta-con-atribucion",
            "language: [es]",
            "tags: [basketball, south-america, parquet]",
            "---",
            "",
            "# Pelotheta Θ: archivo de básquet de Sudamérica",
            "",
            f"Formato Parquet (zstd), `schema_version` {manifest['schema_version']}, particionado "
            "`pais=/liga=/temporada=/tabla.parquet` (la temporada es el año en que empieza). `manifest.json` "
            "lista cada archivo con filas, hash SHA-256, licencia y fuentes.",
            "",
            "Los datos faltantes son `null`, nunca `0`: `referencia/coverage.parquet` dice qué hay en cada "
            "liga, temporada y tabla.",
            "",
            "## Fuentes y atribución",
            "",
            *[f"- {c}" for c in credits],
            "",
            "El box score por jugador, los tiros y el play-by-play crudos no están en este dataset: sus "
            "dueños no licencian la redistribución. Acá van resultados y cálculos propios.",
            "",
        ]
    )


def keep_published(folder: Path, published: dict[str, Any] | None) -> None:
    """Lo que esta corrida no reescribió (una liga sin datos esta vez) sigue en el manifest con el archivo
    de la corrida anterior, que sigue en el repo. Solo con la misma versión de esquema."""
    if not published or published.get("schema_version") != SCHEMA_VERSION:
        return
    path = folder / "manifest.json"
    manifest = json.loads(path.read_text("utf-8"))
    written = {f["ruta"] for f in manifest["archivos"]}
    manifest["archivos"] += [f for f in published.get("archivos", []) if f.get("ruta") not in written]
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8")
    if (folder / "README.md").exists():
        (folder / "README.md").write_text(dataset_card(manifest), "utf-8")


def published_manifest(repo: str, token: str | None) -> dict[str, Any] | None:
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import EntryNotFoundError, RepositoryNotFoundError

    try:
        path = hf_hub_download(repo, "manifest.json", repo_type="dataset", token=token)
    except (EntryNotFoundError, RepositoryNotFoundError):
        return None
    manifest: dict[str, Any] = json.loads(Path(path).read_text("utf-8"))
    return manifest


def push(out: Path, public_repo: str, private_repo: str | None, token: str) -> None:
    from huggingface_hub import HfApi

    api = HfApi(token=token)
    message = f"Exportación schema_version {SCHEMA_VERSION}"
    if private_repo:  # el crudo nunca va a un repo público
        if not api.repo_info(private_repo, repo_type="dataset").private:
            raise SystemExit(f"{private_repo} no es privado: no se sube el crudo restringido")
        keep_published(out / "privado", published_manifest(private_repo, token))
        api.upload_folder(repo_id=private_repo, repo_type="dataset", folder_path=out / "privado",
                          commit_message=message)  # fmt: skip
    keep_published(out / "publico", published_manifest(public_repo, token))
    api.upload_folder(repo_id=public_repo, repo_type="dataset", folder_path=out / "publico",
                      commit_message=message)  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(description="Exportación a Parquet (Pelotheta Θ básquet)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--push", action="store_true", help="subir a Hugging Face (HF_TOKEN, HF_DATASET_REPO)"
    )
    args = parser.parse_args()
    manifests = export(args.out)
    for visibility, manifest in manifests.items():
        files = manifest["archivos"]
        print(f"{visibility}: {len(files)} archivos, {sum(f['bytes'] for f in files) / 1024:,.0f} KB")
    if args.push:
        token, public = os.environ.get("HF_TOKEN", ""), os.environ.get("HF_DATASET_REPO", "")
        if not token or not public:
            raise SystemExit("faltan HF_TOKEN y HF_DATASET_REPO")
        push(args.out, public, os.environ.get("HF_PRIVATE_DATASET_REPO") or None, token)


if __name__ == "__main__":
    main()

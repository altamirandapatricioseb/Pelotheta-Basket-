"""Historial de temporadas pasadas, igual que en fútbol: `uv run python -m pipeline.backfill --out <carpeta>`.

Recorre las temporadas anteriores a la que está en curso, de la más nueva a la más vieja, y baja las que
no están publicadas. Reanudable sin estado propio: el checkpoint es el `manifest.json` de Hugging Face.
Corta por tiempo (`--minutos`) y sube lo que llegó a bajar. Nunca toca la temporada en curso: esa la
escribe la exportación diaria.
"""

from __future__ import annotations

import argparse
import os
import re
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from pipeline import export_parquet as ex
from pipeline import run

# Primer año que publica cada fuente (visto el 24-dic-2026). Las demás salen de artículos de Wikipedia.
FIRST_YEAR = {"lub": 2010, "spb": 2024, "bra-nbb": 2008, "chi-liga-nacional": 2025}
WIKI_FROM = 2010


def done(manifest: dict[str, Any] | None) -> set[tuple[str, int]]:
    """(competition_uid, temporada) con resultados o tabla en el manifest publicado."""
    out = set()
    for f in (manifest or {}).get("archivos", []):
        m = re.search(r"liga=([^/]+)/temporada=(\d{4})/league_(?:result|standing)\.parquet$", f["ruta"])
        if m:
            out.add((m[1], int(m[2])))
    return out


def pending(published: set[tuple[str, int]], today: date) -> list[tuple[str, int]]:
    """(liga, temporada) que faltan, de la más nueva a la más vieja."""
    jobs = [
        (league.code, year)
        for league in ex.LEAGUES
        for year in range(FIRST_YEAR.get(league.code, WIKI_FROM), run.current_year(league.code, today))
        if (league.uid, year) not in published
    ]
    return sorted(jobs, key=lambda job: -job[1])


def collect(
    jobs: list[tuple[str, int]], minutes: float, clock: Callable[[], float] = time.monotonic
) -> list[tuple[str, int]]:
    """Baja cada temporada entera o nada. Devuelve las que trajeron algo."""
    stop, got = clock() + minutes * 60, []
    for league, year in jobs:
        if clock() >= stop:
            print(f"Tiempo cumplido: {league} {year} y las que siguen quedan para la próxima corrida.")
            break
        start, end = run.season_window(year)
        try:
            summary = run.run(
                start=start, end=end, force=False, whole_league=True, league=league, season_year=year
            )
        except Exception as exc:  # una temporada que falla no frena a las demás; se reintenta mañana
            print(f"{league} {year}: {type(exc).__name__}: {str(exc)[:200]}")
            continue
        rows: Any = summary["rows"]
        if rows.get("league_result") or rows.get("league_standing"):
            got.append((league, year))
        print(
            f"{league} {year}: {rows.get('league_result', 0)} resultados, {summary['games_loaded']} partidos"
        )
    return got


def main() -> None:
    parser = argparse.ArgumentParser(description="Historial de temporadas pasadas (Pelotheta Θ básquet)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--push", action="store_true", help="subir a Hugging Face")
    parser.add_argument("--minutos", type=float, default=200)
    args = parser.parse_args()
    token, public = os.environ.get("HF_TOKEN", ""), os.environ.get("HF_DATASET_REPO", "")
    if args.push and not (token and public):
        raise SystemExit("faltan HF_TOKEN y HF_DATASET_REPO")
    manifest = ex.published_manifest(public, token) if public else None
    jobs = pending(done(manifest), date.today())
    print(f"Faltan {len(jobs)} temporadas.")
    if not collect(jobs, args.minutos):
        print("Nada nuevo para publicar.")
        return
    ex.export(args.out)
    if args.push:
        ex.push(args.out, public, os.environ.get("HF_PRIVATE_DATASET_REPO") or None, token)


if __name__ == "__main__":
    main()

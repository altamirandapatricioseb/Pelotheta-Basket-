"""Cuotas de los servicios gratuitos: aviso al 80 % antes de llegar al límite.

- Hugging Face: 100 GB de almacenamiento privado (el dataset privado, con el crudo) y el público, que no
  tiene tope publicado («best-effort»): se informa sin alarma.

La base de Supabase (500 MB) no se mide acá: la del básquet pesa pocos MB y la escala no la usa para
almacenar (solo Boca en vivo); el panel de Supabase avisa por correo al acercarse al límite.

Sale con código 1 si alguna pasa el 80 %: el workflow `quota.yml` abre o comenta un issue.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterable

from pipeline.export_parquet import hub_token

HF_PRIVATE_LIMIT = 100 * 1024**3
WARN_AT = 0.8


def check(name: str, used: int | None, limit: int | None) -> tuple[str, bool]:
    """Línea del informe y si pasa el umbral. `used` None: no se pudo medir; `limit` None: sin tope."""
    if used is None:
        return f"{name}: sin dato", False
    if limit is None:
        return f"{name}: {used / 1024**2:,.1f} MB (sin tope publicado)", False
    share = used / limit
    return f"{name}: {used / 1024**2:,.1f} MB de {limit / 1024**2:,.0f} MB ({share:.0%})", share >= WARN_AT


def repo_size(sizes: Iterable[int | None]) -> int:
    return sum(s or 0 for s in sizes)


def hf_size(repo: str) -> int | None:
    from huggingface_hub import HfApi

    token = hub_token(repo) if repo else None
    if not token:
        return None
    info = HfApi(token=token).dataset_info(repo, files_metadata=True)
    return repo_size(f.size for f in info.siblings or [])


def main() -> int:
    public, private = os.environ.get("HF_DATASET_REPO", ""), os.environ.get("HF_PRIVATE_DATASET_REPO", "")
    private_size = hf_size(private)
    public_size = hf_size(public)
    lines = [
        check("Hugging Face (dataset privado)", private_size, HF_PRIVATE_LIMIT),
        check("Hugging Face (dataset público)", public_size, None),
    ]
    for text, _ in lines:
        print(text)
    return 1 if any(alarm for _, alarm in lines) else 0


if __name__ == "__main__":
    sys.exit(main())

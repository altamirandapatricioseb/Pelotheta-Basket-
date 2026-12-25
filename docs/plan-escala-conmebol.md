# Plan: escalar Pelotheta Θ básquet a toda la Conmebol (costo USD 0)

Adaptación del plan de Pelotheta fútbol. Mismas reglas: nada pago ni pruebas que después cobran, nada en el disco local, lo que la fuente no deja redistribuir va solo a un dataset privado (se publica lo derivado, con atribución), un commit por subetapa y el dueño hace el push.

## Cuentas: se usan las mismas

No hace falta crear ninguna cuenta. Se usan las del fútbol:

| Servicio | Qué se usa | Qué hay que crear |
|---|---|---|
| Hugging Face (org `pelotheta`) | Capa fría en Parquet | Dos datasets: `pelotheta/pelotheta-basket` (público) y `pelotheta/pelotheta-basket-privado` (privado) |
| GitHub | Repo `Pelotheta-Basket-`, Actions | Nada: solo secretos (abajo) |
| Vercel | La web que ya está (pelotheta-basket-dva.vercel.app) | Nada |
| Supabase | El proyecto `pelotheta-basket` que ya existe (Boca en vivo) | Nada. **No** crear un tercer proyecto: el plan gratis permite 2 activos y ya están los dos (fútbol y básquet) |
| Internet Archive | Respaldo anual público | Nada: las mismas claves S3 del fútbol |

## Fuentes por país

| País | Liga | Fuente | Cobertura | Estado |
|---|---|---|---|---|
| Argentina | Liga Nacional | laliganacional.com.ar (fixture JSON y página del partido) | Box score, tiros, play-by-play | Hecho |
| Argentina | Liga Argentina | La misma, delegación `laligaargentina` | Igual | Hecho |
| Argentina | Liga Federal (CABB) | Sin fuente con estadísticas | — | Sin cubrir |
| Uruguay | Liga Uruguaya (LUB) | FIBA LiveStats; fixture en `hosted.dcd.shared.geniussports.com/fubb` | Box score, tiros, play-by-play | Hecho (`--delegacion lub`) |
| Venezuela | Superliga Profesional (SPB) | FIBA LiveStats; fixture en `hosted.dcd.shared.geniussports.com/spb` | Igual | Hecho (`--delegacion spb`, temporada de año calendario) |
| Chile | LNB Chile | FIBA LiveStats; fixture en `hosted.dcd.shared.geniussports.com/fdbch` | Igual | Pendiente: no hay todavía una «LNB 2026» (la 2025 figura con el nombre del sponsor) |
| Brasil | NBB | lnb.com.br | Por investigar | Pendiente |
| Paraguay, Colombia, Ecuador, Perú, Bolivia | — | Por investigar | — | Pendiente |

Fuera de alcance por sus términos: Sofascore y FIBA.basketball (no se redistribuyen ni se esquiva su protección anti-bots).

## Etapas

1. **Fuentes** (hecho): `sources/lnb.py` toma `--delegacion` (Liga Nacional o Liga Argentina) y `sources/fiba_livestats.py` convierte un partido de FIBA LiveStats al mismo `MatchData` de la LNB.
2. **Parquet** (hecho): `pipeline/export_parquet.py`, formato en `docs/formato-parquet.md`. Una temporada de la Liga Nacional (hasta el 2-dic) pesa 49 KB públicos y 260 KB privados: toda la Conmebol entra con holgura en los 100 GB privados de Hugging Face.
3. **Automatización** (hecho): `export.yml` (todas las noches), `quota.yml` (lunes, aviso al 80 %) y `archive.yml` (2 de agosto, respaldo de la temporada que cerró).
4. **Ligas de FIBA LiveStats** (Uruguay y Venezuela hechas): el fixture público de Genius Sports da los ids; la temporada en curso es la competición de id más alto cuyo nombre encaja (`sources/fiba_livestats.LEAGUES`). Falta Chile.
5. **Web por club** (pendiente): que cada interfaz de Boca exista para cada club leyendo el Parquet público; los faltantes se ven vacíos, nunca 0.
6. **Historia**: temporadas pasadas, de la más nueva a la más vieja (`backfill.yml`, todos los días).

## Lo que tiene que hacer el dueño

1. En Hugging Face, org `pelotheta`: crear `pelotheta-basket` (público) y `pelotheta-basket-privado` (privado).
2. En `Settings → Trusted Publishers` de cada dataset, autorizar a GitHub Actions: repositorio `altamirandapatricioseb/Pelotheta-Basket-`, rama `main` (hecho). No hace falta ninguna clave de Hugging Face.
3. En GitHub, `Settings → Secrets → Actions` del repo: `HF_DATASET_REPO` (`pelotheta/pelotheta-basket`), `HF_PRIVATE_DATASET_REPO` (`pelotheta/pelotheta-basket-privado`) y, para el respaldo, `IA_ACCESS_KEY` e `IA_SECRET_KEY`.
4. Hacer push de la rama `feat/escala-conmebol`, mergear y correr a mano «Exportar Parquet» desde Actions.

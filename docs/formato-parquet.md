# Formato Parquet de la capa fría (básquet)

Lo escribe `pipeline/export_parquet.py` (ver `docs/plan-escala-conmebol.md`). Es el mismo formato que el de Pelotheta fútbol: abierto, versionado y con hashes.

## Estructura

```
publico/                      → dataset público de Hugging Face (pelotheta/pelotheta-basket)
  README.md                   tarjeta del dataset (licencia y atribuciones)
  manifest.json               versión, fecha y por archivo: filas, bytes, sha256, licencia, fuentes
  pais=ARG/liga=<uid>/temporada=<año>/<tabla>.parquet
privado/                      → solo al dataset privado (pelotheta/pelotheta-basket-privado)
  (misma estructura)          box score, tiros y play-by-play (capturados por Genius Sports)
```

- `<uid>`: `arg-liga-nacional`, `arg-liga-argentina`, `uru-liga-uruguaya` (`pais=URU`), `ven-superliga` (`pais=VEN`). `<año>` es el año en que empieza la temporada (2026-27 → `temporada=2026`); en Venezuela, que juega de marzo a julio, es el año del partido.
- Compresión zstd nivel 9. Los faltantes son `null`, nunca `0`. `coverage.parquet` dice qué hay por liga, temporada y tabla.
- Cada archivo lleva en sus metadatos `schema_version`, `tabla`, `licencia` y `fuentes`.

## Qué va a `publico` y qué a `privado`

| Tabla | Destino | Qué es |
|---|---|---|
| `league_result` | público | Resultados (hechos, citando la fuente) |
| `league_standing` | público | Tabla: 2 puntos por victoria, 1 por derrota (cálculo propio) |
| `league_team_season` | público | Posesiones, ritmo, ORtg, DRtg, NRtg (cálculo propio) |
| `league_player_season` | público | Por 36 minutos, TS%, eFG% y percentiles (solo con 100+ minutos; si no, `null`) |
| `coverage` | público | Cobertura por liga, temporada y tabla |
| `game`, `game_period_score`, `team_game_stats`, `player_game_stats`, `shot`, `play_by_play_event` | privado | El crudo del partido: los datos de la LNB los captura Genius Sports y no se redistribuyen tal cual |

Una tabla nueva sin declarar en `TABLES` no se exporta: hay que agregarla y decidir su destino.

## Versiones

| `schema_version` | Fecha | Cambio |
|---|---|---|
| 1 | 9-dic-2026 | Primera versión: Liga Nacional y Liga Argentina, partición por liga y temporada |
| 1 | 9-dic-2026 | Ligas nuevas (compatible): Uruguay y Venezuela, de FIBA LiveStats. Sus `source_game_id` son `fls-<id>` y los ids de equipo y jugador salen del nombre (el JSON no trae ids globales) |

Regla: agregar una columna o una tabla es compatible y no cambia la versión. Renombrar, quitar o cambiar el tipo de una columna, o cambiar la partición, sube `SCHEMA_VERSION` y suma una fila acá. Una migración reescribe particiones enteras; nunca edita archivos en el lugar.

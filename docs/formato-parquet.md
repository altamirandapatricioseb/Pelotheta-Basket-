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

- `<uid>`: `arg-liga-nacional`, `arg-liga-argentina`, `uru-liga-uruguaya` (`pais=URU`), `ven-superliga` (`pais=VEN`), `bra-nbb` (`pais=BRA`), `chi-liga-nacional` (`pais=CHI`), y las de Wikipedia `arg-liga-federal`, `bol-libobasquet`, `chi-liga-dos`, `col-liga-profesional`, `ecu-basquet-pro`, `par-liga-nacional` y `per-liga-nacional`. `<año>` es el año en que empieza la temporada (2026-27 → `temporada=2026`); en Venezuela, que juega de marzo a julio, es el año del partido.
- Compresión zstd nivel 9. Los faltantes son `null`, nunca `0`. `coverage.parquet` dice qué hay por liga, temporada y tabla.
- Cada archivo lleva en sus metadatos `schema_version`, `tabla`, `licencia` y `fuentes`.

## Qué va a `publico` y qué a `privado`

| Tabla | Destino | Qué es |
|---|---|---|
| `league_result` | público | Resultados (hechos, citando la fuente) |
| `league_standing` | público | Tabla: 2 puntos por victoria, 1 por derrota (cálculo propio) |
| `league_team_season` | público | Posesiones, ritmo, ORtg, DRtg, NRtg (cálculo propio) |
| `league_player_season` | público | Por 36 minutos, TS%, eFG% y percentiles (solo con 100+ minutos; si no, `null`) |
| `league_team_match` | público | Partido a partido por equipo: marcador, cuartos, ritmo, ratings y cuatro factores |
| `team_strength` | público | Elo, SRS y victorias pitagóricas por equipo y temporada |
| `league_prediction` | público | Backtest del predictor, sin mirar el futuro |
| `league_similarity` | público | Los 10 jugadores más parecidos a cada uno (100+ minutos) |
| `league_situation` | público | Récord y Net Rating por situación |
| `coverage` | público | Cobertura por liga, temporada y tabla |
| `game`, `game_period_score`, `team_game_stats`, `player_game_stats`, `shot`, `play_by_play_event` | privado | El crudo del partido: los datos de la LNB los captura Genius Sports y no se redistribuyen tal cual |

## Columnas de las tablas por club

Todas llevan además `competition_uid` y `season_year`. `team_uid` es el nombre del club en minúsculas, sin acentos y con guiones. Unidades: `efg_pct`, `orb_pct`, `ft_rate`, `fg3_pct`, `ft_pct`, `pct`, `pythag_pct` y `p_home` van de 0 a 1; `tov_pct`, `usg_pct`, `ast_pct`, `reb_pct` y `similarity` de 0 a 100.

| Tabla | Columnas | Notas |
|---|---|---|
| `league_team_match` | `source_game_id, played_at, team_uid, team_name, opponent_uid, opponent_name, is_home, points, points_against, won, ritmo, ortg, drtg, nrtg, efg_pct, tov_pct, orb_pct, ft_rate`, los cuatro factores con `_against`, `q1..q4, q1_against..q4_against` | Dos filas por partido. Avanzados `null` sin box score de los dos; cuartos `null` sin parciales. `ritmo`: posesiones cada 40 minutos. `ft_rate` = libres intentados / tiros de campo |
| `team_strength` | `team_uid, team_name, elo, srs, pythag_pct` | Elo y SRS arrancan de cero cada temporada; el exponente pitagórico se calibra con esa temporada |
| `league_prediction` | `source_game_id, played_at, home_uid, away_uid, home_name, away_name, p_home, exp_margin, home_points, away_points` | Regresión con ataque, defensa, Elo, forma, descanso y localía, entrenada solo con días anteriores (aprende también de temporadas pasadas). Los primeros partidos de la liga (menos de 36) no tienen fila. `home_points` es el resultado real |
| `league_similarity` | `player_id, player_name, team_uid, similar_player_id, similar_player_name, similar_team_uid, similarity, rank` | Variables y escala de `pipeline/similarity.py`, dentro de la liga y temporada |
| `league_situation` | `team_uid, team_name, situation_key, situation_label, pj, pg, pct, nrtg` | Claves: `local`, `visitante`, `margen_1_5`, `margen_6_10`, `margen_11_mas`, `mes_01`..`mes_12`, `tras_victoria`, `tras_derrota` y `sNNN[_variante]` del catálogo de `pipeline/situations.py`. Solo las que se dieron; `nrtg` es el promedio de los partidos con box score |
| `league_player_season` (suma) | `fg3_pct, ft_pct, usg_pct, ast_pct, reb_pct, pj_titular` | `null` si el box score no trae lo necesario |
| `league_player_season` (suma) | `zona_estimada` | `Exterior`, `Alero` o `Interior`, estimada por su juego (rebotes, tapas y asistencias; reparto 5-3-4). Con menos de 12 jugadores calificados, `null`. No es la posición que informa la liga |
| `league_model` | `modelo` | JSON con los coeficientes del predictor, sus métricas y el perfil de cada club (`profiles[team_uid]`). Solo derivado de resultados; sin fila si no alcanzan los partidos |

## Temporadas pasadas y tablas de Wikipedia

Cada liga se lee de su carpeta de `data/processed/` y de sus subcarpetas `<AAAA>/` (Liga Nacional: `data/processed/laliga/<AAAA>/`). Si una temporada no tiene resultados (o la liga es de Wikipedia, que solo trae los partidos con fecha) y su carpeta trae `league_standing.csv` (`posicion, team_name, pj, pg, pp, pf, pc, dif, puntos, pct`), se publica tal cual, con `team_uid`, fuente `wikipedia` y atribución CC BY-SA 4.0. Sin carpeta de año, la temporada sale de una columna `temporada` o, si no está, es la que está en curso.

La Liga Nacional y la Liga Argentina toman sus temporadas pasadas de Wikipedia (`python -m pipeline.run --delegacion laliga --temporada 2024`): el fixture oficial solo da la temporada en curso.

`referencia/coverage.parquet` se completa con las filas ya publicadas de las ligas y temporadas que la corrida no tocó.

La tabla de Wikipedia suma `grupo` (zona, fase o torneo; `null` si es única): el mismo equipo puede tener una fila por grupo, así que la clave es `(team_uid, grupo)`. `pf`, `pc`, `dif` y `puntos` son `null` si el artículo no los trae. El manifest lleva en `atribucion` el enlace permanente (artículo y revisión) de cada artículo usado.

Las ligas de Wikipedia no tienen box score: solo hay `league_standing` y, cuando el artículo fecha los partidos, `league_result` y las tablas que salen de él (con los avanzados en `null`). Esos resultados pueden ser una parte de la temporada.

Si la temporada en curso de Brasil, Chile o una liga de Wikipedia no trae nada, se publica la última que exista, con su propio año (`temporada=2025`).

El club de cada partido es el que dice el fixture, aunque el box score use otro nombre. El crudo privado queda como vino.

Una tabla nueva sin declarar en `TABLES` no se exporta: hay que agregarla y decidir su destino.

## Versiones

| `schema_version` | Fecha | Cambio |
|---|---|---|
| 1 | 9-dic-2026 | Primera versión: Liga Nacional y Liga Argentina, partición por liga y temporada |
| 1 | 9-dic-2026 | Ligas nuevas (compatible): Uruguay y Venezuela, de FIBA LiveStats. Sus `source_game_id` son `fls-<id>` y los ids de equipo y jugador salen del nombre (el JSON no trae ids globales) |
| 1 | 24-dic-2026 | Compatible: columna `grupo` en la `league_standing` de Wikipedia y enlaces de revisión en `atribucion` |
| 1 | 24-dic-2026 | Compatible: tablas por club (`league_team_match`, `team_strength`, `league_prediction`, `league_similarity`, `league_situation`), seis columnas en `league_player_season`, temporadas pasadas y tablas de Wikipedia |
| 1 | 24-dic-2026 | Compatible: tabla `league_model`, columna `zona_estimada` y temporadas pasadas de las dos ligas de la LNB |

Regla: agregar una columna o una tabla es compatible y no cambia la versión. Renombrar, quitar o cambiar el tipo de una columna, o cambiar la partición, sube `SCHEMA_VERSION` y suma una fila acá. Una migración reescribe particiones enteras; nunca edita archivos en el lugar.

# Paridad con Pelotheta fútbol (24-dic-2026)

Estados: **igual** · **adaptado** (misma función, con lo propio del básquet) · **cerrado** (en esta etapa) · **no** (no se puede o no se hizo, con el motivo).

## Interfaces y controles

| Función | Fútbol | Básquet | Estado |
|---|---|---|---|
| Portada `/` y selector `/elegir` | Sí | Sí; la portada ya no presenta a la Liga Nacional como única fuente | cerrado |
| Gráficos, Equipo, Jugadores, Situaciones, Comparar | Sí | Sí; los títulos usan el club elegido | igual |
| Valor, Alternativas, Predictor, Ojeador | Sí | Sí. Fuera de Boca: sin valores de mercado, edades ni K-means | adaptado |
| Simulador del Predictor en otros clubes | Sí | Con `league_model`; solo contra clubes de la propia liga | cerrado |
| Ojeador en otros clubes | Posiciones reales | Zonas estimadas y precio en minutos por partido; sin edades la matriz queda vacía y las notas salen bajas | adaptado |
| Actualizar | Botón que dispara el workflow en GitHub | Botón que busca la última carga; el disparo pide un token de GitHub en Vercel, que no se configuró | no |
| Fichas, estadística y partido | Sí | Sí; box score solo de Boca (el crudo de terceros no se publica) | adaptado |
| Selector de temporada | Sí, con huecos marcados | Sí, para todos los clubes con dos o más temporadas; con una pasada se esconden los modelos y Actualizar. Sin marcas de huecos | cerrado |
| Aviso de temporada vieja | Selector y marcas | Franja bajo el header (Perú 2018, Ecuador 2022, Paraguay 2024, etc.) | cerrado |
| Descargar Excel | Pipeline y `/club/<uid>/excel` | Boca: libro del pipeline. Resto: plantel, partidos y tabla en `/club/<uid>/excel` | cerrado |
| Comparar entre clubes | Sí | Comparar ofrece jugadores de otros clubes de la liga como «Otro jugador» (sin desglose partido a partido del rival); Alternativas y Ojeador comparan con toda la liga | cerrado |
| URL por club `/club/<uid>` e índice `/club` | Sí | Sí | cerrado |
| Atajos `/club/<uid>/partido` y `/jugador` | Redirigen enlaces viejos | No hubo enlaces viejos | no aplica |
| Soporte, códigos de error y cargador | Sí | Sí (PEL-DB-001 y PEL-NF-404) | cerrado |
| Avisos de cobertura y atribución | Sí | «Sin datos», fuente en cada gráfico y pie según el club | igual |
| `/api-docs` | Con `openapi.json` | Vistas de Supabase y tablas Parquet, sin `openapi.json` | cerrado (reducido) |
| `/estado` | Página propia | `/actualizar` y `/api/health` muestran el estado; las vistas de calidad y métricas de corrida no existen en la base de básquet (pedirían una migración) | no |

## Rutas API

| Ruta | Fútbol | Básquet | Estado |
|---|---|---|---|
| `/api/health` | Sí | Sí, con `/api/ultima-actualizacion` y `/api/revalidar` | igual |
| `/api/actualizar` | Sí | No: pide `GITHUB_TOKEN` en producción | no |

## Automatización

| Tarea | Fútbol | Básquet | Estado |
|---|---|---|---|
| Corrida programada | `update.yml` | `update.yml` y `export.yml` (cada noche, todas las ligas) | igual |
| Temporadas pasadas | `backfill.yml` diario | `backfill.yml` diario: Brasil desde 2008, Uruguay desde 2010, Venezuela desde 2024, Wikipedia desde 2010 | igual |
| Archivo, respaldo, mantener viva la base | Sí | Sí | igual |
| Cuotas y salud, con issue al fallar | Sí | Sí | igual |
| CI, CodeQL, seguridad semanal | Sí | Sí | igual |
| SBOM y Scorecard (`supply_chain.yml`) | Sí | No portado: no cambia nada de lo que se ve | no |
| Lighthouse | Con presupuestos medidos | No portado: faltan medir los presupuestos de básquet | no |

## Fuentes

| Tipo | Fútbol | Básquet | Estado |
|---|---|---|---|
| Liga oficial | Promiedos, Comunidad FUTVE | `lnb` (Liga Nacional y Liga Argentina): fixture, box score, jugada a jugada | adaptado |
| Federaciones | — | `fiba_livestats` (Uruguay, Venezuela), `nbb` (Brasil), `chile` | adaptado |
| Wikipedia | Tablas, partidos, planteles | `wikipedia` (fichas) y `wikipedia_leagues` (tablas, partidos fechados, historia) | igual |
| Resultados de pago o con clave | API-Football y otras | `api_basketball`, solo si hay clave gratuita | adaptado |
| Valores de mercado | transfermarkt-datasets | No hay fuente abierta de básquet | no |
| Clima, cuotas, xG, Sofascore | Sí | Sin equivalente útil o fuente no permitida (Sofascore y FIBA.basketball quedan fuera) | no aplica |
| Eventos (goles, tarjetas, VAR, árbitro) | Sí | El jugada a jugada solo se publica derivado | adaptado |

## Modelos, métricas, scripts, pruebas y documentos

| Función | Fútbol | Básquet | Estado |
|---|---|---|---|
| Goles esperados y derivados | xG | Posesiones, ritmo, ratings, cuatro factores, TS%, eFG% | adaptado |
| Fuerza y predictor | Elo, Poisson | Elo, SRS, pitagóricas y regresión de puntos | adaptado |
| Scripts | respaldo, archivo, cuotas, entrega, matriz, `openapi`, `coverage_report` | Los mismos salvo `openapi` y `coverage_report` (la cobertura sale en `coverage.parquet`) | adaptado |
| E2E | accesibilidad, seguridad, visual | Solo accesibilidad; las capturas visuales necesitan un entorno fijo | no |
| Documentación | Catálogo de estadísticas, pedidos de permiso, notebooks | `inventario_estadisticas.md`, `metricas_propias.md`; sin notebooks | adaptado |

## Límites de los datos

- Cada liga muestra su última temporada publicada; las viejas lo dicen en una franja.
- La Liga Nacional 2024-25 de Wikipedia trae la tabla y solo los partidos fechados (playoffs).
- Perú 2018: el artículo de Wikipedia llama «None» a un equipo; se publica como está en la fuente.
- La Liga Argentina en curso: la fuente publica algunos partidos con valores negativos; esos no se cargan.

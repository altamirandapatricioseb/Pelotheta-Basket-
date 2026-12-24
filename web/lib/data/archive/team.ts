import 'server-only';

import { z } from 'zod';

import { ARCHIVE_SOURCE } from '@/lib/data/archive/source';
import { num, readLeague, teamName } from '@/lib/data/parquet';
import type { TeamRow } from '@/lib/data/players';
import { SEASON, seasonLabel } from '@/lib/season';
import { shownSeason } from '@/lib/selected-season';
import type { SelectedTeam } from '@/lib/selected-team';
import type { SetScope, StatDef, StatRule, StatSet, TeamMatchRow } from '@/lib/stats/catalog';
import { COUNTRIES } from '@/config/teams';

// Los clubes que no son Boca salen del Parquet público, con la misma forma (y los mismos ids de
// estadística) que la base: así las interfaces no cambian. Lo que el archivo no trae queda ausente.

export { ARCHIVE_SOURCE };

// --- Catálogo -------------------------------------------------------------------------------------------

type Def = [id: string, short: string, name: string, description: string, extra?: Partial<StatDef>];

function defs(entity: 'jugador' | 'equipo', rule: StatRule, list: Def[]): StatDef[] {
  return list.map(([id, short, name, description, extra]) => ({
    id,
    entity,
    name,
    short,
    description,
    reading: extra?.higherIsBetter === false ? 'Más bajo es mejor.' : 'Más alto es mejor.',
    group: 'resumen',
    unit: '',
    source: ARCHIVE_SOURCE,
    level: 'B',
    formula: '',
    higherIsBetter: true,
    available: true,
    estimated: false,
    per36: false,
    rule,
    arg1: id,
    arg2: '',
    factor: 1,
    ...extra,
  }));
}

const LOW = { higherIsBetter: false };
const PCT = { unit: '%' };
const RATIO = { unit: 'proporción' };

// Los ratings y porcentajes de un grupo de partidos son el promedio de cada partido: el archivo no
// publica numeradores y denominadores.
const TEAM_MATCH: StatDef[] = [
  ...defs('equipo', 'suma', [
    ['points_for', 'PF', 'Puntos a favor', 'Puntos del equipo.', { per36: true }],
    ['points_against', 'PC', 'Puntos en contra', 'Puntos del rival.', { per36: true, ...LOW }],
    ['net_points', 'Dif.', 'Diferencia de puntos', 'Puntos a favor menos puntos en contra.', { per36: true }],
  ]),
  ...defs('equipo', 'promedio', [
    ['won', 'Vict.', 'Victorias', 'Partidos ganados; agrupados, el porcentaje de victorias.', PCT],
    ['pace', 'Ritmo', 'Ritmo', 'Posesiones cada 40 minutos de juego.'],
    ['ortg', 'ORtg', 'ORtg', 'Puntos a favor cada 100 posesiones.'],
    ['drtg', 'DRtg', 'DRtg', 'Puntos en contra cada 100 posesiones.', LOW],
    ['net_rating', 'NR', 'Net Rating', 'Diferencia de puntos cada 100 posesiones.'],
    ['efg', 'eFG%', 'eFG%', 'Efectividad de campo que cuenta el triple como 1,5 dobles.', PCT],
    ['efg_against', 'eFG% riv.', 'eFG% del rival', 'Efectividad de campo que permite.', { ...PCT, ...LOW }],
    ['tov_pct', 'TOV%', 'TOV%', 'Pérdidas cada 100 jugadas que termina.', { ...PCT, ...LOW }],
    ['tov_pct_against', 'TOV% riv.', 'TOV% del rival', 'Pérdidas del rival cada 100 jugadas.', PCT],
    ['orb_pct_team', 'ORB%', 'ORB% del equipo', 'Rebotes ofensivos tomados de los disponibles.', PCT],
    [
      'orb_pct_against',
      'ORB% riv.',
      'ORB% del rival',
      'Rebotes ofensivos que le permite al rival.',
      { ...PCT, ...LOW },
    ],
    ['ft_per_fga', 'TL/TCI', 'Libres por tiro de campo', 'Libres por cada tiro de campo (cuarto factor).', RATIO],
    [
      'ft_per_fga_against',
      'TL/TCI riv.',
      'Libres por tiro del rival',
      'Libres del rival por tiro de campo.',
      { ...RATIO, ...LOW },
    ],
    ['q1_diff', 'Q1', 'Diferencia en el 1.er cuarto', 'Diferencia de puntos en el primer cuarto.'],
    ['q2_diff', 'Q2', 'Diferencia en el 2.º cuarto', 'Diferencia de puntos en el segundo cuarto.'],
    ['q3_diff', 'Q3', 'Diferencia en el 3.er cuarto', 'Diferencia de puntos en el tercer cuarto.'],
    ['q4_diff', 'Q4', 'Diferencia en el 4.º cuarto', 'Diferencia de puntos en el último cuarto.'],
  ]),
];

const TEAM_TABLE: StatDef[] = defs('equipo', 'metrica', [
  ['position', 'Pos.', 'Posición en la tabla', 'Puesto en la tabla de la liga.', LOW],
  ['played', 'PJ', 'Partidos jugados', 'Partidos de liga jugados en la temporada.'],
  ['wins', 'G', 'Victorias', 'Partidos ganados.'],
  ['losses', 'P', 'Derrotas', 'Partidos perdidos.', LOW],
  ['win_pct', '% vict.', '% de victorias', 'Partidos ganados sobre jugados.', PCT],
  ['points_for_pg', 'PF/P', 'Puntos a favor por partido', 'Promedio de puntos anotados.'],
  ['points_against_pg', 'PC/P', 'Puntos en contra por partido', 'Promedio de puntos recibidos.', LOW],
  ['mov', 'MOV', 'MOV', 'Diferencia media de puntos por partido.'],
  ['liga_pace', 'Ritmo', 'Ritmo', 'Posesiones cada 40 minutos de juego.'],
  ['liga_ortg', 'ORtg', 'ORtg', 'Puntos a favor cada 100 posesiones.'],
  ['liga_drtg', 'DRtg', 'DRtg', 'Puntos en contra cada 100 posesiones.', LOW],
  ['liga_net_rating', 'NR', 'Net Rating', 'Diferencia de puntos cada 100 posesiones.'],
]);

const PLAYER_TOTALS: StatDef[] = defs('jugador', 'metrica', [
  ['games', 'PJ', 'Partidos jugados', 'Partidos con minutos en cancha.'],
  ['minutes', 'Min', 'Minutos', 'Minutos jugados en la temporada.'],
  ['pts', 'Pts', 'Puntos', 'Puntos convertidos.', { per36: true }],
  ['mpg', 'MPP', 'Minutos por partido', 'Minutos promedio por partido jugado.'],
  ['ppg', 'PPP', 'Puntos por partido', 'Puntos promedio por partido jugado.'],
  ['rpg', 'RPP', 'Rebotes por partido', 'Rebotes promedio por partido jugado.'],
  ['apg', 'APP', 'Asistencias por partido', 'Asistencias promedio por partido jugado.'],
  ['ts', 'TS%', 'TS%', 'Puntos por cada intento, incluidos los libres.', PCT],
  ['efg', 'eFG%', 'eFG%', 'Efectividad de campo que cuenta el triple como 1,5 dobles.', PCT],
]);

/** Columna del archivo, id de la interfaz, abreviatura, nombre. `tov` es la única que conviene baja. */
export const PER36 = [
  ['pts', 'pts_per36', 'Pts/36', 'Puntos'],
  ['reb', 'trb_per36', 'Reb/36', 'Rebotes'],
  ['orb', 'orb_per36', 'RO/36', 'Rebotes ofensivos'],
  ['drb', 'drb_per36', 'RD/36', 'Rebotes defensivos'],
  ['ast', 'ast_per36', 'Ast/36', 'Asistencias'],
  ['stl', 'stl_per36', 'Rob/36', 'Robos'],
  ['blk', 'blk_per36', 'Tap/36', 'Tapas'],
  ['tov', 'tov_per36', 'Pér/36', 'Pérdidas'],
  ['pf_drawn', 'pf_drawn_per36', 'FR/36', 'Faltas recibidas'],
] as const;

const PCT_HELP = 'Porcentaje de jugadores de la liga por debajo (solo con 100 minutos o más).';

const PLAYER_PER36: StatDef[] = defs(
  'jugador',
  'metrica',
  PER36.flatMap(([key, id, short, name]): Def[] => {
    const low = key === 'tov' ? LOW : {};
    return [
      [id, short, `${name} cada 36 minutos`, `${name} llevados a 36 minutos.`, low],
      [`pct_${id}`, `Pc ${short}`, `Percentil de ${name.toLowerCase()} en la liga`, PCT_HELP, low],
    ];
  }),
);

const PLAYER_PCT_SHOT: StatDef[] = defs('jugador', 'metrica', [
  ['pct_ts', 'Pc TS%', 'Percentil de TS% en la liga', PCT_HELP],
  ['pct_efg', 'Pc eFG%', 'Percentil de eFG% en la liga', PCT_HELP],
]);

export const ARCHIVE_STATS: StatDef[] = [
  ...TEAM_MATCH,
  ...TEAM_TABLE,
  ...PLAYER_TOTALS,
  ...PLAYER_PER36,
  ...PLAYER_PCT_SHOT,
];

const set = (entity: 'jugador' | 'equipo', scope: SetScope, id: string, name: string, statIds: string): StatSet => ({
  id,
  entity,
  scope,
  name,
  statIds: statIds.split(' '),
});

const SETS: StatSet[] = [
  set('equipo', 'partido', 'partidos', 'Partido a partido', 'points_for points_against pace ortg drtg net_rating'),
  set(
    'equipo',
    'partido',
    'cuatro_factores',
    'Cuatro factores',
    'efg efg_against tov_pct tov_pct_against orb_pct_team orb_pct_against ft_per_fga ft_per_fga_against',
  ),
  set('equipo', 'partido', 'cuartos_equipo', 'Cuartos', 'q1_diff q2_diff q3_diff q4_diff'),
  set('equipo', 'partido', 'margenes', 'Resultados y márgenes', 'won net_points net_rating'),
  set(
    'equipo',
    'temporada',
    'tabla_liga',
    'Tabla de la liga',
    'position played wins losses win_pct points_for_pg points_against_pg mov liga_pace liga_ortg liga_drtg liga_net_rating',
  ),
  set('jugador', 'temporada', 'resumen', 'Resumen', 'games minutes mpg pts ppg rpg apg ts efg'),
  set('jugador', 'temporada', 'por_36', 'Cada 36 minutos', PER36.map((p) => p[1]).join(' ')),
  set(
    'jugador',
    'temporada',
    'percentiles',
    'Percentil en la liga',
    [...PER36.map((p) => `pct_${p[1]}`), 'pct_ts', 'pct_efg'].join(' '),
  ),
];

export const archiveSets = (entity: 'jugador' | 'equipo') => SETS.filter((s) => s.entity === entity);

// --- Datos ----------------------------------------------------------------------------------------------

/** El mismo identificador que arma el pipeline para `team_uid` (export_parquet.slug). */
const slug = (text: string) =>
  text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/(^-|-$)/g, '');

/** El número de un id del archivo (`fls-2919661` → 2919661), para las rutas /partido y /jugador. */
export const numericId = (id: string) => Number(id.replace(/\D/g, ''));
export const clubSlug = slug;

/** «Liga Uruguaya de Básquetbol 2026-27»: nombre de la liga del club y la temporada que se muestra. */
export async function leagueLabel(team: SelectedTeam): Promise<string> {
  if (team.isBoca) return `Liga Nacional ${seasonLabel(team.league, SEASON)}`;
  const code = team.league.slice(0, 3).toUpperCase();
  const key = team.league.slice(4);
  const category = COUNTRIES.find((c) => c.code === code)?.categories.find(
    (k) => k.slug === key || (key === 'superliga' && k.slug === 'spb'),
  );
  const name = category?.name ?? teamName(key.toUpperCase().replaceAll('-', ' '));
  const { shown } = await shownSeason(team.league);
  return shown === undefined ? name : `${name} ${seasonLabel(team.league, shown)}`;
}

const text = z.union([z.string(), z.number(), z.bigint()]).transform(String);
const opt = num.optional();
const when = z.union([z.string(), z.date().transform((d) => d.toISOString())]);

const resultRow = z.object({
  source_game_id: text,
  played_at: when,
  home_name: z.string(),
  away_name: z.string(),
  home_points: num,
  away_points: num,
});

const matchRow = z.object({
  source_game_id: text,
  team_uid: z.string(),
  ritmo: opt,
  ortg: opt,
  drtg: opt,
  nrtg: opt,
  efg_pct: opt,
  efg_pct_against: opt,
  tov_pct: opt,
  tov_pct_against: opt,
  orb_pct: opt,
  orb_pct_against: opt,
  ft_rate: opt,
  ft_rate_against: opt,
  q1: opt,
  q1_against: opt,
  q2: opt,
  q2_against: opt,
  q3: opt,
  q3_against: opt,
  q4: opt,
  q4_against: opt,
});

/** Columna de `league_team_match` → id de estadística. */
const FROM_MATCH = [
  ['ritmo', 'pace'],
  ['ortg', 'ortg'],
  ['drtg', 'drtg'],
  ['nrtg', 'net_rating'],
  ['efg_pct', 'efg'],
  ['efg_pct_against', 'efg_against'],
  ['tov_pct', 'tov_pct'],
  ['tov_pct_against', 'tov_pct_against'],
  ['orb_pct', 'orb_pct_team'],
  ['orb_pct_against', 'orb_pct_against'],
  ['ft_rate', 'ft_per_fga'],
  ['ft_rate_against', 'ft_per_fga_against'],
] as const;

export interface ArchiveMatch extends TeamMatchRow {
  periods: { period: number; pointsFor: number; pointsAgainst: number }[];
}

/** Partidos del club, por fecha: el resultado siempre; ratings y cuartos si la liga los publica. */
export async function getArchiveMatches(team: SelectedTeam): Promise<ArchiveMatch[]> {
  const [results, detail, label] = await Promise.all([
    readLeague(team.league, 'league_result', resultRow),
    readLeague(team.league, 'league_team_match', matchRow),
    leagueLabel(team),
  ]);
  const mine = new Map(detail.filter((r) => r.team_uid === team.teamUid).map((r) => [r.source_game_id, r]));
  return results
    .flatMap((g): ArchiveMatch[] => {
      const home = slug(g.home_name) === team.teamUid;
      if ((!home && slug(g.away_name) !== team.teamUid) || g.home_points === null || g.away_points === null) return [];
      const pointsFor = home ? g.home_points : g.away_points;
      const pointsAgainst = home ? g.away_points : g.home_points;
      const stats: Record<string, number> = {
        points_for: pointsFor,
        points_against: pointsAgainst,
        net_points: pointsFor - pointsAgainst,
        won: pointsFor > pointsAgainst ? 1 : 0,
      };
      const extra = mine.get(g.source_game_id);
      const periods: ArchiveMatch['periods'] = [];
      if (extra) {
        for (const [column, id] of FROM_MATCH) {
          const v = extra[column];
          if (typeof v === 'number') stats[id] = v;
        }
        for (const period of [1, 2, 3, 4]) {
          const own = extra[`q${String(period) as '1'}`];
          const rival = extra[`q${String(period) as '1'}_against`];
          if (typeof own !== 'number' || typeof rival !== 'number') continue;
          stats[`q${String(period)}_diff`] = own - rival;
          periods.push({ period, pointsFor: own, pointsAgainst: rival });
        }
      }
      return [
        {
          matchId: numericId(g.source_game_id),
          date: g.played_at.slice(0, 10),
          competitionCode: team.league,
          competitionName: label,
          opponent: teamName(home ? g.away_name : g.home_name),
          home,
          pointsFor,
          pointsAgainst,
          stats,
          periods,
        },
      ];
    })
    .toSorted((a, b) => a.date.localeCompare(b.date));
}

/** Resultados de toda la liga. */
export async function getArchiveLeagueGames(team: SelectedTeam) {
  const results = await readLeague(team.league, 'league_result', resultRow);
  return results.flatMap((g) =>
    g.home_points === null || g.away_points === null
      ? []
      : [
          {
            date: g.played_at.slice(0, 10),
            home: teamName(g.home_name),
            away: teamName(g.away_name),
            homePoints: g.home_points,
            awayPoints: g.away_points,
          },
        ],
  );
}

const standingRow = z.object({
  posicion: num,
  grupo: z.string().nullish(),
  team_name: z.string(),
  team_uid: z.string(),
  pj: num,
  pg: num,
  pp: num,
  pf: num,
  pc: num,
  pct: num,
});
const ratingRow = z.object({ team_uid: z.string(), ritmo: num, ortg: num, drtg: num, nrtg: num });

export const strengthRow = z.object({
  team_uid: z.string(),
  team_name: z.string(),
  elo: num,
  srs: num,
  pythag_pct: num,
});

const perGame = (total: number | null, games: number | null) => (total === null || !games ? null : total / games);

/** Tabla de la liga del club, con sus ratings de temporada. */
export async function getArchiveLeagueTable(team: SelectedTeam): Promise<TeamRow[]> {
  const [standing, ratings, strength] = await Promise.all([
    readLeague(team.league, 'league_standing', standingRow),
    readLeague(team.league, 'league_team_season', ratingRow),
    readLeague(team.league, 'team_strength', strengthRow),
  ]);
  const power = new Map(strength.map((s) => [s.team_uid, s]));
  const byUid = new Map(ratings.map((r) => [r.team_uid, r]));
  return standing
    .toSorted((a, b) => (a.grupo ?? '').localeCompare(b.grupo ?? '') || (a.posicion ?? 0) - (b.posicion ?? 0))
    .map((t) => {
      const r = byUid.get(t.team_uid);
      return {
        // Wikipedia repite equipos por zona o fase: cada fila es (equipo, grupo).
        id: t.grupo ? `${t.team_uid} ${t.grupo}` : t.team_uid,
        label: t.grupo ? `${teamName(t.team_name)} (${t.grupo})` : teamName(t.team_name),
        highlight: t.team_uid === team.teamUid,
        values: {
          position: t.posicion,
          played: t.pj,
          wins: t.pg,
          losses: t.pp,
          win_pct: t.pct,
          points_for_pg: perGame(t.pf, t.pj),
          points_against_pg: perGame(t.pc, t.pj),
          mov: t.pf === null || t.pc === null ? null : perGame(t.pf - t.pc, t.pj),
          liga_pace: r?.ritmo ?? null,
          liga_ortg: r?.ortg ?? null,
          liga_drtg: r?.drtg ?? null,
          liga_net_rating: r?.nrtg ?? null,
          elo: power.get(t.team_uid)?.elo ?? null,
          srs: power.get(t.team_uid)?.srs ?? null,
        },
      };
    });
}

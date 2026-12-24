import 'server-only';

import { z } from 'zod';

import { num, readLeague, teamName } from '@/lib/data/parquet';
import type { AlternativeMember, AlternativeRow, ModelName, ModelRun, Prediction, StyleRow } from '@/lib/data/models';
import type { Strength, ValueRow } from '@/lib/data/models';
import type { SelectedTeam } from '@/lib/selected-team';

import { clubSlug, leagueLabel, numericId, PER36, strengthRow } from './team';
import { COUNTRIES } from '@/config/teams';

// Valor, Alternativas, Predictor y Ojeador para los demás clubes: las mismas formas que la base,
// calculadas desde el Parquet. Lo que no se publica (valores, coeficientes, posiciones) queda null.

/** Minutos para compararse con la liga (los mismos de `league_similarity`). */
export const ARCHIVE_MIN_MINUTES = 100;

const id = z.union([z.string(), z.number(), z.bigint()]).transform(String);
const when = z.union([z.string(), z.date().transform((d) => d.toISOString())]);

const playerRow = z.looseObject({
  player_id: id,
  player_name: z.string(),
  team_uid: z.string(),
  team_name: z.string(),
  pj: num,
  pj_titular: num.optional(),
  minutos: num,
  ts_pct: num.optional(),
  zona_estimada: z.string().nullish(),
});

const FEATURES: [string, string][] = [
  ...PER36.map(([key, , , name]): [string, string] => [key, `${name} cada 36`]),
  ['ts', 'TS%'],
];

export interface LeaguePlayer {
  playerId: number;
  name: string;
  teamUid: string;
  team: string;
  games: number | null;
  starts: number | null;
  minutes: number | null;
  /** Zona estimada por su juego (rebotes, tapas y asistencias), no la que informa la liga. */
  zone: string | null;
  /** Cada 36 minutos (TS% como fracción). */
  features: Record<string, number | null>;
}

export async function leaguePlayers(team: SelectedTeam): Promise<LeaguePlayer[]> {
  const rows = await readLeague(team.league, 'league_player_season', playerRow);
  return rows.map((r) => ({
    playerId: numericId(r.player_id),
    name: r.player_name,
    teamUid: r.team_uid,
    team: teamName(r.team_name),
    games: r.pj,
    starts: r.pj_titular ?? null,
    minutes: r.minutos,
    zone: r.zona_estimada ?? null,
    features: Object.fromEntries(
      FEATURES.map(([key]) => {
        const v = key === 'ts' ? r.ts_pct : r[`per36_${key}`];
        return [key, typeof v === 'number' ? v : null];
      }),
    ),
  }));
}

/** Escala z de cada variable contra los jugadores de la muestra. */
export function zScores(
  sample: Record<string, number | null>[],
): (f: Record<string, number | null>) => Record<string, number> {
  const scale = FEATURES.map(([key]) => {
    const xs = sample.flatMap((p) => (typeof p[key] === 'number' ? [p[key]] : []));
    const mean = xs.reduce((a, b) => a + b, 0) / xs.length;
    const sd = Math.sqrt(xs.reduce((a, b) => a + (b - mean) ** 2, 0) / xs.length);
    return { key, mean, sd };
  });
  return (f) =>
    Object.fromEntries(
      scale.flatMap(({ key, mean, sd }) => {
        const v = f[key];
        return typeof v === 'number' && sd > 0 ? [[key, (v - mean) / sd]] : [];
      }),
    );
}

const similarityRow = z.object({
  player_id: id,
  similar_player_id: id,
  similar_team_uid: z.string(),
  similarity: num,
  rank: num,
});

export async function archiveAlternatives(
  team: SelectedTeam,
): Promise<{ styles: StyleRow[]; alternatives: AlternativeRow[] }> {
  const [players, pairs] = await Promise.all([
    leaguePlayers(team),
    readLeague(team.league, 'league_similarity', similarityRow),
  ]);
  const z = zScores(players.filter((p) => (p.minutes ?? 0) >= ARCHIVE_MIN_MINUTES).map((p) => p.features));
  const byId = new Map(players.map((p) => [p.playerId, p]));
  const member = (p: LeaguePlayer): AlternativeMember => ({
    name: p.name,
    team: p.team,
    playerId: p.playerId,
    position: null,
    profile: 'Sin datos',
    value: null,
    age: null,
    minutes: p.minutes,
    games: p.games,
    mpg: p.minutes === null || !p.games ? null : p.minutes / p.games,
    features: p.features,
    z: z(p.features),
  });
  const own = new Set(
    players.filter((p) => p.teamUid === team.teamUid && (p.minutes ?? 0) >= ARCHIVE_MIN_MINUTES).map((p) => p.playerId),
  );
  const alternatives = pairs.flatMap((r): AlternativeRow[] => {
    const playerId = numericId(r.player_id);
    const other = byId.get(numericId(r.similar_player_id));
    if (!own.has(playerId) || !other || r.similarity === null) return [];
    return [
      {
        playerId,
        section: r.similar_team_uid === team.teamUid ? 'club' : 'externo',
        rank: r.rank ?? 1,
        members: [member(other)],
        similarity: r.similarity,
        total: null,
        savings: null,
      },
    ];
  });
  const styles = [...own].flatMap((playerId): StyleRow[] => {
    const p = byId.get(playerId);
    if (!p) return [];
    const features = Object.fromEntries(Object.entries(p.features).filter((e): e is [string, number] => e[1] !== null));
    return [
      {
        playerId,
        name: p.name,
        position: null,
        cluster: 0,
        label: 'Sin datos',
        pc1: 0,
        pc2: 0,
        features,
        z: z(p.features),
        percentiles: {},
      },
    ];
  });
  return { styles, alternatives };
}

/** Rendimientos del plantel con el valor de mercado vacío: no hay valores de otras ligas. */
export async function archiveValues(team: SelectedTeam): Promise<{ rows: ValueRow[]; coefs: never[] }> {
  const players = await leaguePlayers(team);
  const rows = players
    .filter((p) => p.teamUid === team.teamUid)
    .map((p): ValueRow => ({
      playerId: p.playerId,
      name: p.name,
      position: null,
      actual: null,
      predicted: null,
      low: null,
      high: null,
      residualPct: null,
      features: Object.fromEntries(Object.entries(p.features).filter((e): e is [string, number] => e[1] !== null)),
      detail: {
        average: null,
        market: null,
        oos: null,
        effects: {},
        age: null,
        games: p.games,
        minutes: p.minutes,
        starts: p.starts,
        performance: p.features,
        comparables: [],
      },
    }));
  return { rows, coefs: [] };
}

const predictionRow = z.object({
  played_at: when,
  home_uid: z.string(),
  away_uid: z.string(),
  home_name: z.string(),
  away_name: z.string(),
  p_home: num,
  exp_margin: num,
  home_points: num,
  away_points: num,
});
const standingRow = z.object({ team_uid: z.string(), pj: num, pf: num, pc: num });
const resultRow = z.object({
  played_at: when,
  home_name: z.string(),
  away_name: z.string(),
  home_points: num,
  away_points: num,
});

interface PublishedModel {
  metrics: Record<string, unknown>;
  params: Record<string, unknown>;
  profiles: Record<string, Record<string, number>>;
}

/** Coeficientes y perfiles publicados de la liga; null si no alcanzan los partidos (o un export viejo). */
async function publishedModel(team: SelectedTeam): Promise<PublishedModel | null> {
  const [row] = await readLeague(team.league, 'league_model', z.object({ modelo: z.string() })).catch(() => []);
  return row ? (JSON.parse(row.modelo) as PublishedModel) : null;
}

/** Backtest de los partidos del club y fuerza de cada club de su liga. */
export async function archivePredictions(
  team: SelectedTeam,
): Promise<{ predictions: Prediction[]; strengths: Strength[] }> {
  const [rows, strength, standing, results, league, published] = await Promise.all([
    readLeague(team.league, 'league_prediction', predictionRow),
    readLeague(team.league, 'team_strength', strengthRow),
    readLeague(team.league, 'league_standing', standingRow),
    readLeague(team.league, 'league_result', resultRow),
    leagueLabel(team),
    publishedModel(team),
  ]);
  const predictions = rows
    .filter((r) => r.home_uid === team.teamUid || r.away_uid === team.teamUid)
    .flatMap((r): Prediction[] =>
      r.p_home === null || r.exp_margin === null
        ? []
        : [
            {
              kind: 'backtest',
              date: r.played_at.slice(0, 10),
              home: teamName(r.home_name),
              away: teamName(r.away_name),
              ptsHome: null,
              ptsAway: null,
              expMargin: r.exp_margin,
              pHome: r.p_home,
              pAway: 1 - r.p_home,
              marginSd: 12,
              actualHome: r.home_points,
              actualAway: r.away_points,
              competition: 'liga',
              neutral: false,
            },
          ],
    )
    .toSorted((a, b) => (a.date ?? '').localeCompare(b.date ?? ''));
  const played = results.toSorted((a, b) => a.played_at.localeCompare(b.played_at));
  const form = (uid: string) => {
    const last = played
      .flatMap((g) => {
        const home = clubSlug(g.home_name) === uid;
        if ((!home && clubSlug(g.away_name) !== uid) || g.home_points === null || g.away_points === null) return [];
        return [(home ? g.home_points > g.away_points : g.away_points > g.home_points) ? 1 : 0];
      })
      .slice(-5);
    return last.length ? last.reduce<number>((a, b) => a + b, 0) / last.length : null;
  };
  const table = new Map(standing.map((s) => [s.team_uid, s]));
  const country = COUNTRIES.find((c) => c.code === team.league.slice(0, 3).toUpperCase())?.name ?? null;
  return {
    predictions,
    strengths: strength.map((s) => ({
      team: teamName(s.team_name),
      competition: 'liga',
      country,
      league,
      estimated: false,
      games: table.get(s.team_uid)?.pj ?? 0,
      pointsFor: table.get(s.team_uid)?.pf ?? null,
      pointsAgainst: table.get(s.team_uid)?.pc ?? null,
      profile: published?.profiles[s.team_uid] ?? {},
      elo: s.elo,
      form: form(s.team_uid),
      srs: s.srs,
      pythag: s.pythag_pct,
    })),
  };
}

/** Lo que las vistas necesitan saber del «modelo»: qué hay publicado y qué no. */
export async function archiveModelRun(team: SelectedTeam, model: ModelName): Promise<ModelRun> {
  const base = {
    model,
    status: 'ok' as const,
    n: 0,
    metrics: {},
    params: { archivo: true },
    message: null,
    trainedAt: null,
  };
  if (model === 'valor_mercado') return { ...base, params: { archivo: true, unit: 'USD' } };
  if (model === 'alternativas') {
    const players = await leaguePlayers(team);
    const others = players.filter((p) => p.teamUid !== team.teamUid);
    return {
      ...base,
      params: {
        archivo: true,
        features: FEATURES.map(([key, label]) => ({ id: key, label })),
        min_minutes: ARCHIVE_MIN_MINUTES,
        others_total: others.length,
        others_with_stats: others.filter((p) => (p.minutes ?? 0) >= ARCHIVE_MIN_MINUTES).length,
      },
    };
  }
  const [rows, published] = await Promise.all([
    readLeague(team.league, 'league_prediction', predictionRow),
    publishedModel(team),
  ]);
  const played = rows.flatMap((r) =>
    r.p_home === null || r.exp_margin === null || r.home_points === null || r.away_points === null
      ? []
      : [
          {
            p: r.p_home,
            won: r.home_points > r.away_points ? 1 : 0,
            miss: Math.abs(r.exp_margin - (r.home_points - r.away_points)),
          },
        ],
  );
  const mean = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
  return {
    ...base,
    n: played.length,
    params: { ...published?.params, archivo: true, team_name: team.name },
    metrics: {
      // Del modelo publicado solo lo que arma un cruce nuevo; el backtest es el de los partidos de abajo.
      ...Object.fromEntries(['model', 'coefs', 'rows', 'r2', 'neutral_profile'].map((k) => [k, published?.metrics[k]])),
      evaluated: played.length,
      accuracy: mean(played.map((g) => ((g.p >= 0.5 ? 1 : 0) === g.won ? 1 : 0))),
      brier: mean(played.map((g) => (g.p - g.won) ** 2)),
      mae_margin: mean(played.map((g) => g.miss)),
      calibration: Array.from({ length: 10 }, (_, i) => {
        const bin = played.filter((g) => Math.min(9, Math.floor(g.p * 10)) === i);
        return { bin: i / 10, predicted: bin.length, observed: mean(bin.map((g) => g.won)) };
      }).filter((b) => b.predicted > 0),
    },
  };
}

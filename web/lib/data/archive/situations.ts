import 'server-only';

import { z } from 'zod';

import { num, readLeague } from '@/lib/data/parquet';
import type { SelectedTeam } from '@/lib/selected-team';
import type { SituationCard, SituationMatch, SituationRow } from '@/lib/situations/board';

import { type ArchiveMatch, getArchiveMatches } from './team';

// Situaciones de los demás clubes: el récord sale de `league_situation`. Los puntos y los partidos de cada
// fila se reconstruyen solo donde la condición se deduce del marcador (sede, margen, mes, partido anterior).

interface CatalogRow {
  card_id: string | null;
  category: string | null;
  title_es: string | null;
  condition_es: string | null;
  params_es: string | null;
  measured_es: string | null;
  required_data: string | null;
  level: string | null;
  available: boolean | null;
  estimated: boolean | null;
  reason_es: string | null;
}

const row = z.object({
  team_uid: z.string(),
  situation_key: z.string(),
  situation_label: z.string(),
  pj: num,
  pg: num,
  nrtg: num,
});

const CONTEXT: [id: string, title: string, key: RegExp][] = [
  ['ctx_sede', 'Local y visitante', /^(local|visitante)$/],
  ['ctx_margen', 'Por diferencia final', /^margen_/],
  ['ctx_mes', 'Por mes', /^mes_/],
  ['ctx_previo', 'Después de ganar o perder', /^tras_/],
];

const won = (m: ArchiveMatch) => m.pointsFor > m.pointsAgainst;

/** Los partidos de una clave que se deduce del marcador; null = no se puede saber cuáles fueron. */
export function matchesOf(key: string, matches: ArchiveMatch[]): ArchiveMatch[] | null {
  const margin = /^margen_(\d+)_(\d+|mas)$/.exec(key);
  if (margin) {
    const [low, high] = [Number(margin[1]), margin[2] === 'mas' ? Infinity : Number(margin[2])];
    return matches.filter((m) => {
      const d = Math.abs(m.pointsFor - m.pointsAgainst);
      return d >= low && d <= high;
    });
  }
  if (key === 'local') return matches.filter((m) => m.home);
  if (key === 'visitante') return matches.filter((m) => !m.home);
  if (key.startsWith('mes_')) return matches.filter((m) => m.date.slice(5, 7) === key.slice(4));
  if (key === 'tras_victoria' || key === 'tras_derrota') {
    return matches.filter((_, i) => {
      const before = matches[i - 1];
      return before !== undefined && won(before) === (key === 'tras_victoria');
    });
  }
  return null;
}

const average = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);

function points(list: ArchiveMatch[] | null) {
  const pf = average((list ?? []).map((m) => m.pointsFor));
  const pa = average((list ?? []).map((m) => m.pointsAgainst));
  return { pf, pa, margin: pf === null || pa === null ? null : pf - pa };
}

const netRating = (list: ArchiveMatch[]) =>
  average(list.flatMap((m) => (typeof m.stats.net_rating === 'number' ? [m.stats.net_rating] : [])));

export async function archiveSituations(team: SelectedTeam, catalog: CatalogRow[]) {
  const [all, matches] = await Promise.all([readLeague(team.league, 'league_situation', row), getArchiveMatches(team)]);
  const mine = all.filter((r) => r.team_uid === team.teamUid);
  const baseWinPct = matches.length ? (100 * matches.filter(won).length) / matches.length : null;
  const base = { winPct: baseWinPct ?? 0, ...points(matches) };
  const baseNet = netRating(matches);

  const rowsOf = (key: RegExp): SituationRow[] =>
    mine
      .filter((r) => key.test(r.situation_key) && r.pj && r.pg !== null)
      .sort((a, b) => a.situation_key.localeCompare(b.situation_key))
      .map((r, order): SituationRow => {
        const n = r.pj ?? 0;
        const w = r.pg ?? 0;
        const found = matchesOf(r.situation_key, matches);
        // Solo si la cuenta coincide con la del archivo: nunca puntos de otros partidos.
        const list = found?.length === n ? found : null;
        const winPct = (100 * w) / n;
        return {
          param: r.situation_label,
          order,
          n,
          w,
          l: n - w,
          winPct,
          ...points(list),
          base,
          delta: winPct - base.winPct,
          stats: r.nrtg === null ? {} : { net_rating: r.nrtg },
          baseStats: baseNet === null ? {} : { net_rating: baseNet },
          matchIds: (list ?? []).map((m) => m.matchId).reverse(),
        };
      });

  const clean = (text: string | null) => (text ?? '').replace(/Boca/g, team.short).replace(/ \(LNB\)/g, '');
  const card = (
    fields: Pick<SituationCard, 'id' | 'category' | 'title' | 'rows'> & Partial<SituationCard>,
  ): SituationCard => ({
    condition: '',
    params: '',
    measured: 'Resultado del partido',
    required: '',
    level: 'B',
    available: true,
    estimated: false,
    reason: '',
    mainMetric: 'win_pct',
    extraMetrics: ['net_rating'],
    ...fields,
  });

  const cards = [
    ...CONTEXT.map(([id, title, key]) => card({ id, category: 'G', title, condition: title, rows: rowsOf(key) })),
    ...catalog.flatMap((c) => {
      if (!c.card_id || !c.category || !c.title_es) return [];
      const rows = rowsOf(new RegExp(`^${c.card_id}(_|$)`));
      return [
        card({
          id: c.card_id,
          category: c.category,
          title: clean(c.title_es),
          condition: clean(c.condition_es),
          params: clean(c.params_es),
          measured: clean(c.measured_es),
          required: clean(c.required_data),
          level: c.level ?? 'A',
          estimated: c.estimated ?? false,
          // Sin filas no se sabe si la condición no se dio o si la fuente no permite calcularla.
          available: rows.length > 0,
          reason: 'Sin datos de este club',
          rows,
        }),
      ];
    }),
  ];
  const games: Record<number, SituationMatch> = Object.fromEntries(
    matches.map((m) => [
      m.matchId,
      {
        date: m.date,
        opponent: m.opponent,
        home: m.home,
        pointsFor: m.pointsFor,
        pointsAgainst: m.pointsAgainst,
        result: won(m) ? 'G' : 'P',
      },
    ]),
  );
  return { cards, matches: games, baseWinPct };
}

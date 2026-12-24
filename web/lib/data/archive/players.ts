import 'server-only';

import { z } from 'zod';

import { num, readLeague, teamName } from '@/lib/data/parquet';
import type { SelectedTeam } from '@/lib/selected-team';
import type { PlayerRow } from '@/lib/stats/catalog';

import { numericId, PER36 } from './team';

const opt = num.optional();
const row = z.looseObject({
  player_id: z.union([z.string(), z.number(), z.bigint()]).transform(String),
  player_name: z.string(),
  team_uid: z.string(),
  team_name: z.string().nullish(),
  pj: num,
  minutos: num,
  pts: opt,
  ts_pct: opt,
  efg_pct: opt,
});

const value = (v: unknown) => (typeof v === 'number' ? v : typeof v === 'bigint' ? Number(v) : null);

/** Ids de los rivales de Boca: su plantel viene de la base y no tienen que chocar con los del archivo. */
const RIVAL_OFFSET = 10_000_000_000;

/** Jugadores de los otros clubes de la liga, para «Otro jugador» de Comparar. */
export const getArchiveRivalRows = (team: SelectedTeam): Promise<PlayerRow[]> => getArchivePlayerRows(team, true);

/** Plantel del club con sus estadísticas de temporada, de más a menos minutos. */
export async function getArchivePlayerRows(team: SelectedTeam, rivals = false): Promise<PlayerRow[]> {
  const rows = await readLeague(team.league, 'league_player_season', row);
  return rows
    .filter((r) => (r.team_uid === team.teamUid) !== rivals)
    .flatMap((r): PlayerRow[] => {
      const playerId = numericId(r.player_id);
      if (!playerId) return [];
      const games = r.pj ?? 0;
      const minutes = r.minutos ?? 0;
      // Promedio por partido desde el valor cada 36 minutos (mismo dato, otra escala).
      const perGame = (key: string) => {
        const v = value(r[`per36_${key}`]);
        return v === null || !games ? null : (v * minutes) / 36 / games;
      };
      const stats: Record<string, number | null> = {
        games: r.pj,
        minutes: r.minutos,
        pts: r.pts ?? null,
        mpg: games ? minutes / games : null,
        ppg: games && typeof r.pts === 'number' ? r.pts / games : null,
        rpg: perGame('reb'),
        apg: perGame('ast'),
        ts: r.ts_pct ?? null,
        efg: r.efg_pct ?? null,
        pct_ts: value(r.pct_ts_pct),
        pct_efg: value(r.pct_efg_pct),
      };
      for (const [key, id] of PER36) {
        stats[id] = value(r[`per36_${key}`]);
        stats[`pct_${id}`] = value(r[`pct_per36_${key}`]);
      }
      return [
        {
          playerId: rivals && team.isBoca ? playerId + RIVAL_OFFSET : playerId,
          name: rivals ? `${r.player_name} (${teamName(r.team_name ?? r.team_uid)})` : r.player_name,
          position: null,
          shirtNumber: null,
          age: null,
          heightCm: null,
          weightKg: null,
          nationality: null,
          matches: games,
          minutes,
          stats,
        },
      ];
    })
    .toSorted((a, b) => b.minutes - a.minutes);
}

import { StatsLab } from '@/components/stats/stats-lab';
import { squadAnalyses } from '@/lib/models/analyses';
import { GROUP_OF } from '@/lib/models/scouting';
import type { Metadata } from 'next';
import { z } from 'zod';

import { ExcelDownloads } from '@/components/excel-downloads';
import { PlayerMasterView } from '@/components/players/player-master';
import { ARCHIVE_SOURCE, leagueLabel } from '@/lib/data/archive/team';
import { getCatalog, getPlayerRows, getStatSets } from '@/lib/data/catalog';
import { getSelectedTeam } from '@/lib/selected-team';

export async function generateMetadata(): Promise<Metadata> {
  const team = await getSelectedTeam();
  return { description: `Estadísticas del plantel de ${team.name} básquet por categoría, una tabla por vez.` };
}

// Los parámetros de la URL vienen de afuera: se validan antes de usarlos (14.3).
const searchSchema = z.object({
  conjunto: z
    .string()
    .regex(/^[a-z0-9_]{1,40}$/)
    .optional()
    .catch(undefined),
  jugador: z.coerce.number().int().positive().optional().catch(undefined),
  estadistica: z
    .string()
    .regex(/^[a-z0-9_]{1,40}$/)
    .optional()
    .catch(undefined),
});

interface PageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

export default async function JugadoresPage({ searchParams }: PageProps) {
  const raw = await searchParams;
  const params = searchSchema.parse({ conjunto: raw.conjunto, jugador: raw.jugador, estadistica: raw.estadistica });
  const team = await getSelectedTeam();
  const [label, catalog, sets, players] = await Promise.all([
    leagueLabel(team),
    getCatalog(),
    getStatSets('jugador'),
    getPlayerRows(),
  ]);

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">
            <span className="title-trace">Jugadores</span>
          </h1>
          <p className="mt-2 text-muted">
            Plantel de {team.isBoca ? 'Boca' : team.name} · {label} · una tabla por categoría
          </p>
        </div>
        <ExcelDownloads team={team} />
      </div>
      {!catalog.ok || !sets.ok || !players.ok ? (
        <div role="alert" className="under-construction">
          <p className="font-bold">PEL-DB-001: la base de datos no responde.</p>
          <p className="text-muted">Puede estar pausada por inactividad. Probá de nuevo en unos minutos.</p>
        </div>
      ) : players.data.length > 0 ? (
        <PlayerMasterView
          players={players.data}
          catalog={catalog.data}
          sets={sets.data}
          competitionName={label}
          source={team.isBoca ? 'Liga Nacional de Básquet; posición, altura y peso de Wikipedia' : ARCHIVE_SOURCE}
          initialPlayerId={params.jugador ?? null}
          initialStat={params.estadistica ?? null}
          initialSet={params.conjunto ?? null}
        />
      ) : (
        <p className="under-construction text-muted">
          {team.isBoca
            ? 'Todavía no hay partidos cargados. Se completan con la próxima actualización.'
            : `Sin datos de jugadores de ${team.name}.`}
        </p>
      )}
      {players.ok ? (
        <StatsLab
          analyses={squadAnalyses(
            players.data.map((p) => ({
              name: p.name,
              zone: p.position ? (GROUP_OF[p.position] ?? null) : null,
              minutes: p.minutes,
              games: p.matches,
              stats: Object.fromEntries(
                Object.entries(p.stats).filter((e): e is [string, number] => typeof e[1] === 'number'),
              ),
            })),
          )}
        />
      ) : null}
    </div>
  );
}

import { StatsLab } from '@/components/stats/stats-lab';
import { teamAnalyses } from '@/lib/models/analyses';
import type { Metadata } from 'next';
import { z } from 'zod';

import { ExcelDownloads } from '@/components/excel-downloads';
import { TeamTableView } from '@/components/team/team-table';
import { getCatalog, getStatSets, getTeamMatches } from '@/lib/data/catalog';
import { getTeamRows } from '@/lib/data/players';
import { Section } from '@/components/models/common';
import { ProbabilityPanel } from '@/components/models/probability-panel';
import { CURRENT_TEAM } from '@/config/teams';
import { ARCHIVE_SOURCE, leagueLabel } from '@/lib/data/archive/team';
import { getSelectedTeam } from '@/lib/selected-team';
import { getStatTests } from '@/lib/data/models';

export async function generateMetadata(): Promise<Metadata> {
  const team = await getSelectedTeam();
  return {
    description: `Tablas de ${team.name} básquet por categoría: partido a partido, por rival, por mes y acumulada, con cuatro factores y la tabla de la liga.`,
  };
}

// Los parámetros de la URL vienen de afuera: se validan contra listas cerradas (14.3).
const searchSchema = z.object({
  conjunto: z
    .string()
    .regex(/^[a-z][a-z0-9_]{0,40}$/)
    .optional()
    .catch(undefined),
  vista: z.enum(['partido', 'rival', 'mes', 'competicion', 'acumulada']).catch('partido'),
});

interface PageProps {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}

export default async function EquipoPage({ searchParams }: PageProps) {
  const raw = await searchParams;
  const params = searchSchema.parse({ conjunto: raw.conjunto, vista: raw.vista });
  const team = await getSelectedTeam();
  const [label, matches, catalog, sets, league, lineups, tests] = await Promise.all([
    leagueLabel(team),
    getTeamMatches(),
    getCatalog(),
    getStatSets('equipo'),
    getTeamRows('temporada'),
    getTeamRows('quinteto'),
    // Las pruebas de hipótesis guardadas son de Boca.
    team.isBoca ? getStatTests(CURRENT_TEAM.slug) : null,
  ]);

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">
            <span className="title-trace">Equipo</span>
          </h1>
          <p className="mt-2 text-muted">
            {team.name} · {label} · una categoría por vez
          </p>
        </div>
        <ExcelDownloads team={team} />
      </div>
      {matches.ok && catalog.ok && sets.ok ? (
        <TeamTableView
          matches={matches.data}
          catalog={catalog.data}
          sets={sets.data}
          otherRows={{ temporada: league.ok ? league.data : [], quinteto: lineups.ok ? lineups.data : [] }}
          initialSet={params.conjunto ?? null}
          initialView={params.vista}
          teamName={team.isBoca ? 'Boca' : team.name}
          league={label}
          source={team.isBoca ? 'Liga Nacional de Básquet' : ARCHIVE_SOURCE}
        />
      ) : (
        <div role="alert" className="under-construction">
          <p className="font-bold">PEL-DB-001: la base de datos no responde.</p>
          <p className="text-muted">Puede estar pausada por inactividad. Probá de nuevo en unos minutos.</p>
        </div>
      )}
      {tests?.ok && tests.data.length > 0 ? (
        <Section
          id="probabilidad"
          title="Probabilidad"
          intro="Pruebas de hipótesis e intervalos con los partidos de liga. El predictor de partidos que se apoya en estas distribuciones está en Predictor."
        >
          <ProbabilityPanel tests={tests.data} updated={null} />
        </Section>
      ) : null}
      {matches.ok ? <StatsLab analyses={teamAnalyses(matches.data)} /> : null}
    </div>
  );
}

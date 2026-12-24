import { NextResponse } from 'next/server';

import { leaguePlayers } from '@/lib/data/archive/models';
import { getArchiveLeagueTable, getArchiveMatches, leagueLabel, PER36 } from '@/lib/data/archive/team';
import { buildXlsx, type Sheet } from '@/lib/export/xlsx';
import { teamFromUid } from '@/lib/selected-team';
import { CLUB_UID_RE } from '@/lib/team-cookie';

/** «Descargar Excel» de los clubes del archivo: plantel, partidos y tabla de la temporada que se muestra. */
export async function GET(_request: Request, { params }: { params: Promise<{ uid: string }> }) {
  const { uid } = await params;
  const team = CLUB_UID_RE.test(uid) ? await teamFromUid(uid) : null;
  // Boca en curso baja el libro del pipeline; un id que no existe cae en Boca y acá no sirve.
  if (!team || team.isBoca || team.uid !== uid) return new NextResponse('Sin datos', { status: 404 });
  const [label, players, matches, table] = await Promise.all([
    leagueLabel(team),
    leaguePlayers(team),
    getArchiveMatches(team),
    getArchiveLeagueTable(team),
  ]);
  const sheets: Sheet[] = [
    {
      name: 'Plantel',
      boldRows: [0],
      rows: [
        ['Jugador', 'PJ', 'Minutos', ...PER36.map(([, , short]) => short), 'TS%'],
        ...players
          .filter((p) => p.teamUid === team.teamUid)
          .map((p) => [
            p.name,
            p.games,
            p.minutes,
            ...PER36.map(([key]) => p.features[key] ?? null),
            p.features.ts ?? null,
          ]),
      ],
    },
    {
      name: 'Partidos',
      boldRows: [0],
      rows: [
        ['Fecha', 'Rival', 'Condición', 'Puntos', 'Puntos rival'],
        ...matches.map((m) => [m.date, m.opponent, m.home ? 'Local' : 'Visitante', m.pointsFor, m.pointsAgainst]),
      ],
    },
    {
      name: 'Tabla',
      boldRows: [0],
      rows: [
        ['Equipo', 'Pos', 'PJ', 'PG', 'PP'],
        ...table.map((t) => [
          t.label,
          t.values.position ?? null,
          t.values.played ?? null,
          t.values.wins ?? null,
          t.values.losses ?? null,
        ]),
      ],
    },
    {
      name: 'Fuente',
      rows: [[`${team.name} · ${label}. Resultados publicados por la liga o Wikipedia; cálculo propio.`]],
    },
  ];
  return new NextResponse(buildXlsx(sheets), {
    headers: {
      'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      'Content-Disposition': `attachment; filename="pelotheta-basquet-${uid}.xlsx"`,
    },
  });
}

import { cookies } from 'next/headers';
import { cache } from 'react';

import { type Club, listClubs, listSeasons, pickedSeason } from '@/lib/data/parquet';
import { SEASON } from '@/lib/season';
import { BOCA_UID, CLUB_UID_RE, TEAM_COOKIE } from '@/lib/team-cookie';

/** Boca lee su detalle de Supabase; el resto de los clubes, del archivo abierto en Parquet. */
export type SelectedTeam = Club & { isBoca: boolean; /** Nombre en los textos: «Boca», «Peñarol». */ short: string };

export const BOCA: SelectedTeam = {
  uid: BOCA_UID,
  name: 'Boca Juniors',
  teamUid: 'boca-juniors',
  league: 'arg-liga-nacional',
  isBoca: true,
  short: 'Boca',
};

/** El equipo elegido en el selector; Boca si no hay cookie, es inválida o el archivo no lo conoce. */
export const getSelectedTeam = cache(async (): Promise<SelectedTeam> =>
  teamFromUid((await cookies()).get(TEAM_COOKIE)?.value),
);

/** El club de un id; Boca si falta, es inválido o el archivo no lo conoce. */
export async function teamFromUid(uid: string | undefined): Promise<SelectedTeam> {
  if (!uid || uid === BOCA_UID || !CLUB_UID_RE.test(uid)) {
    // La base de Boca solo tiene la temporada en curso: una pasada se lee del archivo, como cualquier club.
    const picked = await pickedSeason();
    if (picked === null || picked >= SEASON) return BOCA;
    const seasons = await listSeasons(BOCA.league).catch((): number[] => []);
    return seasons.includes(picked) ? { ...BOCA, isBoca: false } : BOCA;
  }
  const clubs = await listClubs(uid.slice(0, 3).toUpperCase());
  const club = clubs.ok ? clubs.data.find((c) => c.uid === uid) : undefined;
  return club ? { ...club, isBoca: false, short: club.name } : BOCA;
}

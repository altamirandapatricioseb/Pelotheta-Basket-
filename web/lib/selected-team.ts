import { cookies } from 'next/headers';
import { cache } from 'react';

import { type Club, listClubs } from '@/lib/data/parquet';
import { BOCA_UID, CLUB_UID_RE, TEAM_COOKIE } from '@/lib/team-cookie';

/** Boca lee su detalle de Supabase; el resto de los clubes, del archivo abierto en Parquet. */
export type SelectedTeam = Club & { isBoca: boolean };

export const BOCA: SelectedTeam = {
  uid: BOCA_UID,
  name: 'Boca Juniors',
  teamUid: 'boca-juniors',
  league: 'arg-liga-nacional',
  isBoca: true,
};

/** El equipo elegido en el selector; Boca si no hay cookie, es inválida o el archivo no lo conoce. */
export const getSelectedTeam = cache(async (): Promise<SelectedTeam> => {
  const uid = (await cookies()).get(TEAM_COOKIE)?.value;
  if (!uid || uid === BOCA_UID || !CLUB_UID_RE.test(uid)) return BOCA;
  const clubs = await listClubs(uid.slice(0, 3).toUpperCase());
  const club = clubs.ok ? clubs.data.find((c) => c.uid === uid) : undefined;
  return club ? { ...club, isBoca: false } : BOCA;
});

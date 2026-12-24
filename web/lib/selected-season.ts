import { redirect } from 'next/navigation';

import { listSeasons, pickedSeason } from '@/lib/data/parquet';
import { getSelectedTeam } from '@/lib/selected-team';

/** La temporada que se muestra de una liga y si es una anterior a la última publicada. */
export async function shownSeason(league: string) {
  const seasons = await listSeasons(league).catch((): number[] => []);
  const picked = await pickedSeason();
  const [latest] = seasons;
  const shown = picked !== null && seasons.includes(picked) ? picked : latest;
  return { seasons, shown, past: shown !== undefined && latest !== undefined && shown < latest };
}

/** Los modelos son solo de la temporada en curso: con una pasada, a Gráficos. */
export async function requireLiveSeason(): Promise<void> {
  if ((await shownSeason((await getSelectedTeam()).league)).past) redirect('/graficos');
}

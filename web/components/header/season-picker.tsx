'use client';

import { usePathname } from 'next/navigation';

import { INTERFACES, isActive } from '@/config/navigation';
import { SEASON_COOKIE, seasonLabel } from '@/lib/season';

/** Selector de temporada, el mismo para todos los clubes: guarda la cookie y vuelve a cargar la página
 * entera (el header también cambia: club y pestañas); con una sola temporada no se muestra. */
export function SeasonPicker({ league, seasons, selected }: { league: string; seasons: number[]; selected: number }) {
  const pathname = usePathname();
  if (seasons.length < 2) return null;
  return (
    <label className="season-picker">
      <span className="sr-only">Temporada</span>
      <select
        className="season-picker__select focus-ring"
        value={selected}
        aria-label="Temporada"
        onChange={(event) => {
          const year = Number(event.target.value);
          document.cookie = `${SEASON_COOKIE}=${String(year)}; path=/; max-age=31536000; samesite=lax`;
          // Una pestaña de modelos no existe en una temporada cerrada: se va a Gráficos.
          const live = INTERFACES.some((i) => i.live && isActive(pathname, i.href));
          window.location.assign(live && year < (seasons[0] ?? year) ? '/graficos' : pathname);
        }}
      >
        {seasons.map((s) => (
          <option key={s} value={s}>
            {seasonLabel(league, s)}
          </option>
        ))}
      </select>
    </label>
  );
}

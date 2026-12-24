// Selector de temporada: cookie como la del club. El año es el de inicio (2026-27 → 2026), con el mismo
// corte que `pipeline.season.current_season`: la LNB arranca en septiembre.
// shortcut: se calcula al cargar el módulo; una instancia viva al 1 de septiembre muestra la anterior hasta
// el próximo arranque en frío.
export const currentSeason = (today: Date = new Date()): number =>
  today.getMonth() >= 8 ? today.getFullYear() : today.getFullYear() - 1;

export const SEASON = currentSeason();
export const SEASON_COOKIE = 'temporada';

/** Año de la cookie; null si falta o no es un año. */
export const parseSeason = (raw: string | null | undefined): number | null =>
  raw && /^20\d\d$/.test(raw) ? Number(raw) : null;

/** Ligas que juegan dentro del año: se rotulan «2026»; las de la LNB y Uruguay, «2026-27». */
const SPLIT_SEASON = new Set(['arg-liga-nacional', 'arg-liga-argentina', 'uru-liga-uruguaya', 'bra-nbb']);

export const seasonLabel = (league: string, year: number): string =>
  SPLIT_SEASON.has(league) ? `${String(year)}-${String(year + 1).slice(2)}` : String(year);

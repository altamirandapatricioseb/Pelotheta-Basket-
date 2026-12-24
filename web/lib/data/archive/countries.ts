import 'server-only';

import { listClubs } from '@/lib/data/parquet';
import { BOCA_UID } from '@/lib/team-cookie';
import { COUNTRIES, type Country } from '@/config/teams';

// El código de la liga en el archivo (`<país>-<categoría>`) y el de la categoría del selector coinciden
// salvo donde se anota acá.
const CATEGORY_OF: Record<string, string> = { 'ven-superliga': 'spb' };

/** Países del selector: las categorías con datos toman sus clubes del archivo abierto; las demás se ven
 * y no se pueden elegir. Si el archivo no responde queda la lista fija (Boca sigue elegible). */
export async function getChooserCountries(): Promise<Country[]> {
  return Promise.all(
    COUNTRIES.map(async (country): Promise<Country> => {
      const clubs = await listClubs(country.code);
      if (!clubs.ok || clubs.data.length === 0) return country;
      const slugOf = (league: string) => CATEGORY_OF[league] ?? league.slice(4);
      const found = new Set(clubs.data.map((c) => slugOf(c.league)));
      const unknown = [...found]
        .filter((slug) => !country.categories.some((k) => k.slug === slug))
        .map((slug) => ({ slug, name: slug.replaceAll('-', ' '), teams: [] }));
      const categories = [...country.categories, ...unknown].map((category) => {
        if (!found.has(category.slug)) return category;
        const teams = clubs.data
          .filter((c) => slugOf(c.league) === category.slug)
          .map((c) => ({ slug: c.uid, name: c.name, available: true }));
        // Boca lee de la base: se puede elegir aunque el archivo todavía no lo traiga.
        const boca = category.teams.find((t) => t.slug === BOCA_UID);
        return { ...category, teams: boca && !teams.some((t) => t.slug === BOCA_UID) ? [boca, ...teams] : teams };
      });
      return { ...country, categories };
    }),
  );
}

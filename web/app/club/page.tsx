import type { Metadata } from 'next';
import Link from 'next/link';

import { ErrorNotice } from '@/components/error-notice';
import { COUNTRIES } from '@/config/teams';
import { DATASET_URL, listClubs } from '@/lib/data/parquet';

export const metadata: Metadata = {
  title: 'Clubes',
  description:
    'Los clubes de las ligas de la Conmebol con sus partidos, posiciones y jugadores, desde el archivo abierto.',
};

/** Índice de clubes de todos los países y ligas, leído del archivo abierto en Parquet. */
export default async function ClubsPage() {
  const lists = await Promise.all(COUNTRIES.map((c) => listClubs(c.code)));
  return (
    <div className="grid gap-6">
      <div>
        <h1 className="page-title">
          <span className="title-trace">Clubes</span>
        </h1>
        <p className="mt-2 text-muted">Conmebol · partidos, posiciones y jugadores desde el archivo abierto</p>
      </div>
      {lists.some((l) => !l.ok) ? <ErrorNotice code="PEL-DB-001" /> : null}
      {COUNTRIES.map((country, i) => {
        const list = lists[i];
        const clubs = list?.ok ? list.data : [];
        const leagues = [...new Set(clubs.map((c) => c.league))];
        return (
          <section key={country.code} className="grid gap-3" aria-labelledby={`pais-${country.code}`}>
            <h2 id={`pais-${country.code}`} className="text-xl font-bold">
              {country.name}
            </h2>
            {clubs.length === 0 ? (
              <p className="text-sm text-muted">Todavía sin datos en el archivo abierto.</p>
            ) : (
              leagues.map((league) => (
                <div key={league} className="grid gap-1">
                  <h3 className="font-bold">
                    {country.categories.find((k) => league.endsWith(`-${k.slug}`))?.name ?? league}
                  </h3>
                  <ul className="grid gap-1 sm:grid-cols-2 lg:grid-cols-3">
                    {clubs
                      .filter((c) => c.league === league)
                      .map((c) => (
                        <li key={c.uid}>
                          {/* Sin precarga: /club/<uid> elige el club (fija la cookie) y solo debe correr con el clic. */}
                          <Link href={`/club/${c.uid}`} prefetch={false} className="focus-ring underline">
                            {c.name}
                          </Link>
                        </li>
                      ))}
                  </ul>
                </div>
              ))
            )}
          </section>
        );
      })}
      <p className="text-sm text-muted">
        Fuentes: FIBA LiveStats (Genius Sports), NBB (lnb.com.br), Wikipedia y cálculo propio. Los archivos están en{' '}
        <a href={DATASET_URL} className="focus-ring underline">
          Hugging Face
        </a>
        .
      </p>
    </div>
  );
}

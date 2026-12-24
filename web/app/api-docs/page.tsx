import type { Metadata } from 'next';

import { DATASET_URL } from '@/lib/data/parquet';
import { readPublicEnv } from '@/lib/env';

export const metadata: Metadata = {
  description: 'API de solo lectura de Pelotheta Θ y el archivo abierto en Parquet de los clubes de la Conmebol.',
};

// Tablas del archivo abierto (docs/formato-parquet.md).
const PARQUET_TABLES: readonly [string, string][] = [
  ['league_result', 'Resultados de la liga'],
  ['league_standing', 'Tablas de posiciones (con grupo cuando la liga juega por zonas o fases)'],
  ['league_team_season', 'Posesiones, ritmo y ratings por equipo'],
  ['league_team_match', 'Partido a partido por equipo, con parciales por cuarto y cuatro factores'],
  ['league_player_season', 'Cada 36 minutos, TS%, percentiles y zona estimada'],
  ['team_strength', 'Elo, SRS y victorias pitagóricas'],
  ['league_prediction', 'Backtest del predictor'],
  ['league_model', 'Coeficientes del predictor y perfil de cada club'],
  ['league_similarity', 'Jugadores más parecidos'],
  ['league_situation', 'Récord y Net Rating por situación'],
  ['coverage', 'Qué hay de cada liga y temporada'],
];

/** Documentación de la API de solo lectura: la misma Data API que usa el sitio y el archivo abierto. */
export default function Page() {
  // La clave publicable es pública por diseño: solo lectura (RLS).
  const env = readPublicEnv();
  return (
    <div className="grid max-w-[80ch] grid-cols-[minmax(0,1fr)] gap-6">
      <h1 className="page-title">
        <span className="title-trace">API de solo lectura</span>
      </h1>
      <p>
        El detalle de Boca Juniors sale de las vistas del esquema <code>api</code> de Supabase, expuestas por PostgREST;
        el de los demás clubes, del archivo abierto en Parquet. No hay endpoints propios de escritura.
      </p>
      <section className="grid grid-cols-[minmax(0,1fr)] gap-2">
        <h2 className="text-xl font-bold">Vistas de Supabase</h2>
        <p>
          Cabecera <code>apikey</code> con la clave publicable{' '}
          <code className="break-all">{env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY}</code> y{' '}
          <code>Accept-Profile: api</code>; hasta 1000 filas por pedido. Por ejemplo:
        </p>
        <pre className="code-block">
          <code>{`curl "${env.NEXT_PUBLIC_SUPABASE_URL}/rest/v1/boca_game?limit=5" \\
  -H "apikey: ${env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY}" \\
  -H "Accept-Profile: api"`}</code>
        </pre>
      </section>
      <section className="grid grid-cols-[minmax(0,1fr)] gap-2">
        <h2 className="text-xl font-bold">Archivo abierto en Parquet (todos los clubes)</h2>
        <p>
          Se puede descargar entero de{' '}
          <a href={DATASET_URL} className="focus-ring underline" rel="noopener noreferrer">
            Hugging Face
          </a>
          . <code>manifest.json</code> lista cada archivo con filas, licencia y fuentes; las tablas van en{' '}
          <code>pais=&lt;código&gt;/liga=&lt;liga&gt;/temporada=&lt;año&gt;/</code>. Lo desconocido es <code>null</code>
          , nunca <code>0</code>.
        </p>
        {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- región desplazable con nombre (axe) */}
        <div className="data-table-wrap" tabIndex={0} role="region" aria-label="Tablas del archivo abierto">
          <table className="data-table">
            <caption className="sr-only">Tablas del archivo abierto</caption>
            <thead>
              <tr>
                <th scope="col">Tabla</th>
                <th scope="col">Contenido</th>
              </tr>
            </thead>
            <tbody>
              {PARQUET_TABLES.map(([table, note]) => (
                <tr key={table}>
                  <th scope="row">
                    <code>{table}</code>
                  </th>
                  <td className="text-left">{note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

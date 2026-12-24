import { readFile } from 'node:fs/promises';
import { join } from 'node:path';

import { parquetReadObjects } from 'hyparquet';
import { compressors } from 'hyparquet-compressors';
import { cookies } from 'next/headers';
import { cache } from 'react';
import { z } from 'zod';

import { parseSeason, SEASON_COOKIE } from '@/lib/season';

// Capa fría pública (docs/formato-parquet.md): la leen todos los clubes menos Boca, siempre en el
// servidor. Se cachea una hora: Hugging Face recibe un pedido por archivo y hora, no uno por visita.
export const DATASET_URL = 'https://huggingface.co/datasets/pelotheta/pelotheta-basket';
const REVALIDATE_S = 3600;

export type ArchiveResult<T> = { ok: true; data: T } | { ok: false; code: 'PEL-ARC-001'; detail: string };

const manifestSchema = z.object({
  generado: z.string().nullish(),
  archivos: z.array(z.object({ ruta: z.string(), tabla: z.string() })),
});
type ManifestFile = z.infer<typeof manifestSchema>['archivos'][number];

/** PARQUET_DIR (solo pruebas y desarrollo) lee la carpeta `publico` de una exportación local. */
async function fetchFile(path: string): Promise<ArrayBuffer> {
  const local = process.env.PARQUET_DIR;
  if (local) return new Uint8Array(await readFile(join(/* turbopackIgnore: true */ local, path))).buffer;
  const res = await fetch(`${DATASET_URL}/resolve/main/${path}`, { next: { revalidate: REVALIDATE_S } });
  if (!res.ok) throw new Error(`${path}: HTTP ${String(res.status)}`);
  return res.arrayBuffer();
}

const getManifest = cache(async () =>
  manifestSchema.parse(JSON.parse(new TextDecoder().decode(await fetchFile('manifest.json')))),
);

// Un archivo se baja y se decodifica una vez por pedido aunque lo usen varias interfaces.
const readRaw = cache(async (path: string) => parquetReadObjects({ file: await fetchFile(path), compressors }));

const part = (ruta: string, key: string) => new RegExp(`(?:^|/)${key}=([^/]+)`).exec(ruta)?.[1] ?? null;
const seasonOf = (f: ManifestFile) => Number(part(f.ruta, 'temporada') ?? 0);

/** La temporada del selector (cookie); null fuera de un pedido (tests). */
export const pickedSeason = cache(async (): Promise<number | null> => {
  try {
    return parseSeason((await cookies()).get(SEASON_COOKIE)?.value);
  } catch {
    return null;
  }
});

/** Filas de una tabla de una liga. Sin `season`, la del selector y, si la liga no la tiene, la más nueva. Una
 * tabla que la liga no tiene da [] (la interfaz muestra «sin datos», nunca 0). Los enteros llegan como
 * bigint: el esquema tiene que usar `num`. */
export async function readLeague<T>(
  league: string,
  tabla: string,
  schema: z.ZodType<T>,
  season?: number,
): Promise<T[]> {
  const files = (await getManifest()).archivos.filter((f) => part(f.ruta, 'liga') === league);
  const picked = season ?? (await pickedSeason());
  const wanted = files.some((f) => seasonOf(f) === picked) ? picked : Math.max(...files.map(seasonOf));
  const mine = files.filter((f) => f.tabla === tabla && seasonOf(f) === wanted);
  return (await Promise.all(mine.map((f) => readRaw(f.ruta)))).flat().map((r) => schema.parse(r));
}

/** Número de Parquet (int64 llega como bigint); null se conserva. */
export const num = z.union([z.number(), z.bigint().transform(Number)]).nullable();

export interface Club {
  /** `<país>-<team_uid>`, por ejemplo `uru-penarol`. */
  uid: string;
  name: string;
  /** Como en las tablas del archivo. */
  teamUid: string;
  /** competition_uid: `uru-liga-uruguaya`. */
  league: string;
}

/** Los nombres vienen en mayúsculas de la fuente: «D SPORTING» → «D Sporting». */
export function teamName(raw: string): string {
  if (raw !== raw.toUpperCase()) return raw;
  return raw
    .toLocaleLowerCase('es')
    .replace(/(^|[\s.(-])(\p{L})/gu, (_, sep: string, letter: string) => sep + letter.toLocaleUpperCase('es'))
    .replace(/(?<=\s)(De|Del|La|Y)(?=\s)/g, (w) => w.toLowerCase());
}

const standingClub = z.object({ team_name: z.string(), team_uid: z.string() });

/** Clubes con datos de un país (código FIBA, `URU`), de la tabla de la temporada más nueva de cada liga. */
export const listClubs = cache(async (country: string): Promise<ArchiveResult<Club[]>> => {
  try {
    const files = (await getManifest()).archivos.filter((f) => part(f.ruta, 'pais') === country);
    const leagues = [...new Set(files.map((f) => part(f.ruta, 'liga')).filter((l) => l !== null))];
    const clubs = new Map<string, Club>();
    for (const league of leagues) {
      // Los clubes son los de la temporada más nueva, elija lo que elija el selector.
      const [latest] = await listSeasons(league);
      for (const row of await readLeague(league, 'league_standing', standingClub, latest)) {
        const uid = `${country.toLowerCase()}-${row.team_uid}`;
        if (!clubs.has(uid)) clubs.set(uid, { uid, name: teamName(row.team_name), teamUid: row.team_uid, league });
      }
    }
    return { ok: true, data: [...clubs.values()] };
  } catch (cause) {
    return { ok: false, code: 'PEL-ARC-001', detail: cause instanceof Error ? cause.message : String(cause) };
  }
});

/** Cuándo se generó la última exportación pública; null si no se sabe. */
export async function datasetDate(): Promise<string | null> {
  return (await getManifest()).generado ?? null;
}

/** Temporadas publicadas de una liga, de la más nueva a la más vieja. */
export async function listSeasons(league: string): Promise<number[]> {
  const files = (await getManifest()).archivos.filter((f) => part(f.ruta, 'liga') === league);
  return [...new Set(files.map(seasonOf))].toSorted((a, b) => b - a);
}

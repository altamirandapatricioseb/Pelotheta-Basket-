import { fileURLToPath } from 'node:url';

import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { z } from 'zod';

import { listClubs, listSeasons, num, readLeague } from '@/lib/data/parquet';

beforeEach(() => vi.stubEnv('PARQUET_DIR', fileURLToPath(new URL('./__fixtures__', import.meta.url))));
afterEach(() => vi.unstubAllEnvs());

it('lista los clubes de un país con su liga', async () => {
  const clubs = await listClubs('URU');
  expect(clubs.ok && clubs.data.length).toBe(12);
  expect(clubs.ok && clubs.data.find((c) => c.uid === 'uru-penarol')).toMatchObject({
    teamUid: 'penarol',
    league: 'uru-liga-uruguaya',
  });
  expect(await listClubs('BRA')).toEqual({ ok: true, data: [] });
});

it('lee la temporada más nueva y convierte los enteros; una tabla que falta da vacío', async () => {
  expect(await listSeasons('uru-liga-uruguaya')).toEqual([2026]);
  const rows = await readLeague('uru-liga-uruguaya', 'league_standing', z.object({ puntos: num }));
  expect(rows[0]).toEqual({ puntos: 18 });
  expect(await readLeague('uru-liga-uruguaya', 'no_existe', z.object({}))).toEqual([]);
});

it('sin archivo devuelve el error, no una excepción', async () => {
  vi.stubEnv('PARQUET_DIR', '/no/existe');
  expect(await listClubs('URU')).toMatchObject({ ok: false, code: 'PEL-ARC-001' });
});

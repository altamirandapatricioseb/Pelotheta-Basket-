import { describe, expect, it } from 'vitest';

import { statWindows } from './windows';

const game = (date: string, value: number | null, home: boolean, opponent = 'Goes') => ({
  date,
  competitionCode: 'liga',
  competition: 'Liga',
  opponent,
  home,
  result: home ? 'G' : 'P',
  value,
});

describe('statWindows', () => {
  it('promedia cada ventana e ignora los partidos sin dato', () => {
    const w = statWindows(
      [game('2026-10-01', 10, true), game('2026-11-20', 20, false), game('2026-11-22', null, true, 'Aguada')],
      { rule: 'suma', higherIsBetter: false },
    );
    const of = (key: string) => w.find((x) => x.key === key);
    expect(of('temporada')).toMatchObject({ n: 2, value: 15, total: 30, best: 10, worst: 20 });
    expect(of('u1')).toMatchObject({ value: 20, delta: 5 });
    expect(of('mes_anterior')?.value).toBe(10);
    expect(of('rival:Goes')?.n).toBe(2);
    expect(of('rival:Aguada')).toBeUndefined();
  });
  it('sin datos no hay ventanas', () => {
    expect(statWindows([], { rule: 'promedio', higherIsBetter: true })).toEqual([]);
  });
});

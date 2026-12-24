// Ventanas de una estadística (últimos N, días, mes, local, resultado, rival), igual que
// `api.stat_windows`, para las series que salen del Parquet. Cada valor es el promedio por partido.

interface Point {
  date: string;
  competitionCode: string;
  competition: string;
  opponent: string;
  home: boolean;
  result: string;
  value: number | null;
}

const DAY = 86_400_000;

export function statWindows(series: Point[], stat: { rule: string; higherIsBetter: boolean }) {
  const s = series
    .flatMap((p) => (p.value === null ? [] : [{ ...p, value: p.value }]))
    .toSorted((a, b) => b.date.localeCompare(a.date));
  const last = s[0];
  if (!last) return [];
  const daysAgo = (date: string) => (Date.parse(last.date) - Date.parse(date)) / DAY;
  const month = last.date.slice(0, 7);
  const [y = 0, m = 1] = month.split('-').map(Number);
  const previous = new Date(Date.UTC(y, m - 2, 1)).toISOString().slice(0, 7);
  const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);

  const groups = new Map<string, { label: string; order: number; values: number[] }>();
  const add = (key: string, label: string, order: number, value: number) => {
    const g = groups.get(key) ?? { label, order, values: [] };
    g.values.push(value);
    groups.set(key, g);
  };
  s.forEach((p, i) => {
    const v = p.value;
    if (i < 1) add('u1', 'Último partido', 1, v);
    for (const [k, order] of [
      [3, 2],
      [5, 3],
      [10, 4],
    ] as const) {
      if (i < k) add(`u${String(k)}`, `Últimos ${String(k)} partidos`, order, v);
    }
    [7, 14, 30, 60, 90].forEach((days, o) => {
      if (daysAgo(p.date) < days) add(`d${String(days)}`, `Últimos ${String(days)} días`, 5 + o, v);
    });
    if (p.date.startsWith(month)) add('mes', 'Mes en curso', 10, v);
    if (p.date.startsWith(previous)) add('mes_anterior', 'Mes anterior', 11, v);
    add('temporada', 'Temporada', 12, v);
    add(`comp:${p.competitionCode}`, p.competition, 20, v);
    add(p.home ? 'local' : 'visitante', p.home ? 'Local' : 'Visitante', p.home ? 30 : 31, v);
    add(`res:${p.result}`, p.result === 'G' ? 'En victorias' : 'En derrotas', p.result === 'G' ? 40 : 42, v);
    add(`rival:${p.opponent}`, p.opponent, 50, v);
  });

  const season = sum(s.map((p) => p.value)) / s.length;
  return [...groups]
    .filter(([key, g]) => !key.startsWith('rival:') || g.values.length >= 2)
    .map(([key, g]) => {
      const value = sum(g.values) / g.values.length;
      const [max, min] = [Math.max(...g.values), Math.min(...g.values)];
      return {
        key,
        label: g.label,
        order: g.order,
        n: g.values.length,
        value,
        total: stat.rule === 'suma' ? sum(g.values) : null,
        best: stat.higherIsBetter ? max : min,
        worst: stat.higherIsBetter ? min : max,
        delta: value - season,
      };
    })
    .toSorted((a, b) => a.order - b.order || a.label.localeCompare(b.label));
}

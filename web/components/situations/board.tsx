'use client';

// Interfaz 4 (9.6), igual que Pelotheta fútbol: tarjetas de situaciones por categoría y
// conclusiones del equipo y de los jugadores. Se navega con el scroll y un índice fijo.
// Cada fila destaca la métrica que mejor responde la pregunta de su tarjeta, muestra el resto de
// los resultados y estadísticas del partido, y todo se compara con la temporada completa.

import {
  ArrowDownIcon,
  ArrowUpIcon,
  CaretDownIcon,
  CaretRightIcon,
  CheckCircleIcon,
  InfoIcon,
  LightbulbIcon,
  ListMagnifyingGlassIcon,
  MagnifyingGlassIcon,
  SquaresFourIcon,
  WarningCircleIcon,
} from '@phosphor-icons/react';
import { MotionConfig, motion } from 'motion/react';
import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';

import type { Conclusion } from '@/lib/data/situations';
import {
  CATEGORY_NAMES,
  filterCards,
  headline,
  MATCH_STATS,
  METRICS,
  SMALL_SAMPLE,
  sortCards,
  type CardSort,
  type MainMetric,
  type SituationCard,
  type SituationMatch,
  type SituationRow,
} from '@/lib/situations/board';

const nf = (digits: number) =>
  new Intl.NumberFormat('es-AR', { minimumFractionDigits: digits, maximumFractionDigits: digits });
const N0 = nf(0);
const N1 = nf(1);
/** Filas que se ven sin desplegar la tarjeta (las de jugadores o rivales pueden ser 20). */
const VISIBLE_ROWS = 5;

function formatMetric(metric: MainMetric, v: number): string {
  if (metric === 'win_pct') return `${N0.format(v)} %`;
  return N1.format(v);
}
function formatDiff(metric: MainMetric, d: number): string {
  const sign = d > 0 ? '+' : d < 0 ? '−' : '';
  return metric === 'win_pct' ? `${sign}${N0.format(Math.abs(d))} pp` : `${sign}${N1.format(Math.abs(d))}`;
}

type View = 'tarjetas' | 'conclusiones';

export function SituationsBoard({
  cards,
  matches,
  baseWinPct,
  conclusions,
  team: club,
}: {
  team: string;
  cards: SituationCard[];
  matches: Record<number, SituationMatch>;
  baseWinPct: number | null;
  conclusions: Conclusion[];
}) {
  const [view, setView] = useState<View>('tarjetas');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [level, setLevel] = useState('');
  const [onlyData, setOnlyData] = useState(false);
  const [hideSmall, setHideSmall] = useState(false);
  const [sort, setSort] = useState<CardSort>('categoria');
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [active, setActive] = useState('');

  const visible = useMemo(
    () => sortCards(filterCards(cards, { query, category, level, onlyData, hideSmall }), sort),
    [cards, query, category, level, onlyData, hideSmall, sort],
  );
  const frames = useMemo(() => {
    if (sort !== 'categoria') {
      return [{ id: 'todas', name: sort === 'destacados' ? 'Destacados' : 'Por tamaño de muestra', cards: visible }];
    }
    return Object.keys(CATEGORY_NAMES)
      .map((id) => ({ id, name: CATEGORY_NAMES[id] ?? id, cards: visible.filter((c) => c.category === id) }))
      .filter((f) => f.cards.length);
  }, [visible, sort]);

  // Resalta en el índice el marco que ocupa la parte de arriba de la pantalla.
  useEffect(() => {
    if (view !== 'tarjetas') return;
    const elements = frames.flatMap((f) => document.getElementById(`marco-${f.id}`) ?? []);
    const observer = new IntersectionObserver(
      () => {
        const line = window.innerHeight * 0.35;
        const current = elements.filter((el) => el.getBoundingClientRect().top <= line).at(-1) ?? elements[0];
        if (current) setActive(current.id.replace('marco-', ''));
      },
      { rootMargin: '-120px 0px -55% 0px', threshold: [0, 1] },
    );
    for (const el of elements) observer.observe(el);
    return () => {
      observer.disconnect();
    };
  }, [frames, view]);

  const withData = cards.filter((c) => c.available && c.rows.length).length;

  return (
    <MotionConfig reducedMotion="user">
      <div className="grid grid-cols-[minmax(0,1fr)] gap-5">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="min-w-0">
            <h1 className="page-title">
              <span className="title-trace">Situaciones</span>
            </h1>
            <p className="mt-2 max-w-[70ch] text-muted">
              Cuando pasa algo en un partido, ¿qué le pasa a {club}? {cards.length} tarjetas, {withData} con datos. Cada
              fila junta los partidos en que se dio esa situación y los compara con la temporada completa de {club}
              {baseWinPct !== null ? ` (ganó el ${N0.format(baseWinPct)} % de sus partidos)` : ''}.
            </p>
          </div>
          <div className="view-switch" role="group" aria-label="Vista">
            <button
              type="button"
              className="view-switch__button focus-ring"
              aria-pressed={view === 'tarjetas'}
              onClick={() => {
                setView('tarjetas');
              }}
            >
              <SquaresFourIcon size={16} aria-hidden="true" /> Tarjetas
            </button>
            <button
              type="button"
              className="view-switch__button view-switch__button--insight focus-ring"
              aria-pressed={view === 'conclusiones'}
              onClick={() => {
                setView('conclusiones');
              }}
            >
              <LightbulbIcon size={16} weight="fill" aria-hidden="true" /> Conclusiones
              <span className="tabular">{conclusions.length}</span>
            </button>
          </div>
        </div>

        {view === 'conclusiones' ? (
          <ConclusionsView
            club={club}
            conclusions={conclusions}
            onShowCards={() => {
              setView('tarjetas');
            }}
          />
        ) : (
          <>
            <ReadingGuide club={club} />

            <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Búsqueda, filtros y orden">
              <label className="chip focus-ring min-w-0 cursor-text">
                <MagnifyingGlassIcon size={14} aria-hidden="true" />
                <span className="sr-only">Buscar tarjeta</span>
                <input
                  type="search"
                  className="min-w-0 bg-transparent outline-none"
                  placeholder="Buscar tarjeta"
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                  }}
                />
              </label>
              <select
                aria-label="Categoría"
                className="select focus-ring min-w-0"
                value={category}
                onChange={(e) => {
                  setCategory(e.target.value);
                }}
              >
                <option value="">Todas las categorías</option>
                {Object.entries(CATEGORY_NAMES).map(([id, name]) => (
                  <option key={id} value={id}>
                    {id}. {name}
                  </option>
                ))}
              </select>
              <select
                aria-label="Nivel"
                className="select focus-ring min-w-0"
                value={level}
                onChange={(e) => {
                  setLevel(e.target.value);
                }}
              >
                <option value="">Todos los niveles</option>
                <option value="A">Nivel A (dato directo)</option>
                <option value="B">Nivel B (calculado)</option>
                <option value="C">Nivel C (sin fuente)</option>
              </select>
              <button
                type="button"
                className="chip focus-ring"
                aria-pressed={onlyData}
                onClick={() => {
                  setOnlyData((v) => !v);
                }}
              >
                Solo con datos
              </button>
              <button
                type="button"
                className="chip focus-ring"
                aria-pressed={hideSmall}
                onClick={() => {
                  setHideSmall((v) => !v);
                }}
              >
                Ocultar muestra pequeña
              </button>
              <select
                aria-label="Orden"
                className="select focus-ring min-w-0"
                value={sort}
                onChange={(e) => {
                  setSort(e.target.value as CardSort);
                }}
              >
                <option value="categoria">Por categoría</option>
                <option value="destacados">Destacados (lo que más se aleja de la temporada)</option>
                <option value="muestra">Por tamaño de muestra</option>
              </select>
            </div>

            <div className="situ-layout">
              <nav className="situ-index" aria-label="Índice de categorías">
                <ul>
                  {frames.map((f) => (
                    <li key={f.id}>
                      <a
                        href={`#marco-${f.id}`}
                        className="situ-index__link focus-ring"
                        aria-current={active === f.id ? 'true' : undefined}
                      >
                        <span>{f.name}</span>
                        <span className="tabular text-muted">{f.cards.length}</span>
                      </a>
                    </li>
                  ))}
                </ul>
              </nav>

              <div className="grid min-w-0 gap-6">
                {frames.map((f) => (
                  <section key={f.id} id={`marco-${f.id}`} className="situ-frame" aria-labelledby={`titulo-${f.id}`}>
                    <header className="situ-frame__head">
                      <button
                        type="button"
                        className="icon-button focus-ring"
                        aria-expanded={!collapsed.has(f.id)}
                        aria-controls={`grilla-${f.id}`}
                        title={collapsed.has(f.id) ? 'Expandir' : 'Colapsar'}
                        onClick={() => {
                          setCollapsed((s) => {
                            const next = new Set(s);
                            if (next.has(f.id)) next.delete(f.id);
                            else next.add(f.id);
                            return next;
                          });
                        }}
                      >
                        {collapsed.has(f.id) ? (
                          <CaretRightIcon size={14} aria-hidden="true" />
                        ) : (
                          <CaretDownIcon size={14} aria-hidden="true" />
                        )}
                        <span className="sr-only">{collapsed.has(f.id) ? 'Expandir' : 'Colapsar'}</span>
                      </button>
                      <h2 id={`titulo-${f.id}`} className="text-lg font-extrabold">
                        {sort === 'categoria' ? `${f.id}. ` : ''}
                        {f.name}
                      </h2>
                      <span className="tabular text-sm text-muted">{f.cards.length} tarjetas</span>
                    </header>
                    {!collapsed.has(f.id) ? (
                      <div id={`grilla-${f.id}`} className="situ-frame__grid">
                        {f.cards.map((c, i) => (
                          <SituationCardView key={c.id} card={c} matches={matches} index={i} />
                        ))}
                      </div>
                    ) : null}
                  </section>
                ))}
                {frames.length === 0 ? <p className="text-muted">No hay tarjetas con estos filtros.</p> : null}
              </div>
            </div>
          </>
        )}
      </div>
    </MotionConfig>
  );
}

/** Cómo leer una fila: qué es cada número, qué compara la flecha y qué son los pp. */
function ReadingGuide({ club }: { club: string }) {
  return (
    <details className="reading-guide" open>
      <summary className="focus-ring">Cómo leer las tarjetas</summary>
      <dl className="reading-guide__grid">
        <div>
          <dt>Número grande</dt>
          <dd>
            La métrica que mejor responde la pregunta de la tarjeta (dice cuál en «Destaca»): % de victorias, margen por
            partido o puntos a favor o en contra.
          </dd>
        </div>
        <div>
          <dt>Flecha y diferencia</dt>
          <dd>
            Contra el promedio de {club} en toda la temporada. Verde: mejor que su temporada. Rojo: peor. En puntos en
            contra, menos es mejor.
          </dd>
        </div>
        <div>
          <dt>pp (puntos porcentuales)</dt>
          <dd>
            La diferencia entre dos porcentajes: si en esos partidos ganó el 75 % y en la temporada el 50 %, son +25 pp.
          </dd>
        </div>
        <div>
          <dt>Barra</dt>
          <dd>El valor de la fila. La rayita marca el promedio de la temporada.</dd>
        </div>
        <div>
          <dt>Debajo</dt>
          <dd>
            PJ: partidos. G-P: ganados y perdidos (en el básquet no hay empates). PF y PC: puntos a favor y en contra
            por partido. Margen: diferencia de puntos por partido.
          </dd>
        </div>
        <div>
          <dt>Estadísticas del partido</dt>
          <dd>
            ORtg, eFG%, ritmo, triples o rebotes: el promedio en esos partidos y, entre paréntesis, la diferencia con su
            temporada.
          </dd>
        </div>
      </dl>
    </details>
  );
}

// --- Conclusiones --------------------------------------------------------------------------

const TONE_LABEL: Record<Conclusion['tone'], string> = {
  positivo: 'A favor',
  negativo: 'A mejorar',
  neutral: 'Rasgo de estilo',
};
const POSITIONS = ['Base', 'Escolta', 'Alero', 'Ala-pívot', 'Pívot'];
const PLURAL: Record<string, string> = {
  Base: 'Bases',
  Escolta: 'Escoltas',
  Alero: 'Aleros',
  'Ala-pívot': 'Ala-pívots',
  Pívot: 'Pívots',
};

function ConclusionsView({
  club,
  conclusions,
  onShowCards,
}: {
  club: string;
  conclusions: Conclusion[];
  onShowCards: () => void;
}) {
  const [scope, setScope] = useState<'equipo' | 'jugadores'>('equipo');
  const [player, setPlayer] = useState('');
  const [tone, setTone] = useState<Conclusion['tone'] | ''>('');
  if (!conclusions.length)
    return (
      <p className="text-muted">
        Todavía no hay conclusiones: ninguna situación se aleja lo suficiente de la temporada.
      </p>
    );

  const team = conclusions.filter((c) => c.entityId === 0);
  const players = conclusions.filter((c) => c.entityId > 0);
  const names = [...new Set(players.map((c) => c.playerName ?? ''))].filter(Boolean).sort((a, b) => a.localeCompare(b));
  const pool = (scope === 'equipo' ? team : players).filter(
    (c) => (!tone || c.tone === tone) && (scope === 'equipo' || !player || c.playerName === player),
  );
  const count = (t: Conclusion['tone']) => (scope === 'equipo' ? team : players).filter((c) => c.tone === t).length;
  const byName = (a: Conclusion, b: Conclusion) => (a.playerName ?? '').localeCompare(b.playerName ?? '');
  const groups =
    scope === 'equipo'
      ? [...new Set(pool.map((c) => c.area))].map((a) => ({ name: a, items: pool.filter((c) => c.area === a) }))
      : [...POSITIONS, '']
          .map((pos) => ({
            name: pos ? (PLURAL[pos] ?? pos) : 'Sin posición cargada',
            items: pool
              .filter((c) => (pos ? c.playerPosition === pos : !POSITIONS.includes(c.playerPosition ?? '')))
              .sort(byName),
          }))
          .filter((g) => g.items.length);

  return (
    <div className="grid gap-6">
      <div className="grid gap-3">
        <p className="max-w-[75ch] text-sm text-muted">
          Cada conclusión sale de una fila de las tarjetas: la situación que más se aleja (25 puntos porcentuales o más)
          del % de victorias de {club} en la temporada, con 2 partidos o más. Se recalculan en cada actualización: si
          los números cambian, cambia la conclusión y su color.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <div className="view-switch" role="group" aria-label="Conclusiones de">
            <button
              type="button"
              className="view-switch__button focus-ring"
              aria-pressed={scope === 'equipo'}
              onClick={() => {
                setScope('equipo');
              }}
            >
              Equipo <span className="tabular">{team.length}</span>
            </button>
            <button
              type="button"
              className="view-switch__button focus-ring"
              aria-pressed={scope === 'jugadores'}
              onClick={() => {
                setScope('jugadores');
              }}
            >
              Jugadores <span className="tabular">{players.length}</span>
            </button>
          </div>
          {scope === 'jugadores' ? (
            <select
              aria-label="Jugador"
              className="select focus-ring min-w-0"
              value={player}
              onChange={(e) => {
                setPlayer(e.target.value);
              }}
            >
              <option value="">Todos los jugadores ({names.length})</option>
              {names.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          ) : null}
          {(['positivo', 'negativo'] as const).map((t) => {
            const Icon = t === 'positivo' ? CheckCircleIcon : WarningCircleIcon;
            return (
              <button
                key={t}
                type="button"
                className={`concl-count concl-count--${t} focus-ring`}
                aria-pressed={tone === t}
                onClick={() => {
                  setTone((v) => (v === t ? '' : t));
                }}
              >
                <Icon size={16} weight="fill" aria-hidden="true" /> {count(t)}{' '}
                {t === 'positivo' ? 'a favor' : 'a mejorar'}
              </button>
            );
          })}
        </div>
      </div>
      {groups.map((g) => (
        <section key={g.name} className="grid gap-3" aria-labelledby={`area-${g.name}`}>
          <h2 id={`area-${g.name}`} className="text-lg font-extrabold">
            {g.name}
          </h2>
          <ul className="concl-grid">
            {g.items.map((c, i) => {
              const Icon =
                c.tone === 'positivo' ? CheckCircleIcon : c.tone === 'negativo' ? WarningCircleIcon : InfoIcon;
              return (
                <motion.li
                  key={c.id}
                  className={`concl concl--${c.tone}`}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.3, delay: Math.min(i, 8) * 0.04, ease: [0.16, 1, 0.3, 1] }}
                >
                  <p className="concl__tag">
                    <Icon size={16} weight="fill" aria-hidden="true" />
                    {TONE_LABEL[c.tone]} · {c.entityId > 0 ? `${c.playerName ?? ''} · ` : ''}
                    {c.title}
                  </p>
                  <p className="concl__text">{c.text}</p>
                  <p className="text-xs text-muted">
                    {c.cardId ? `Tarjeta ${c.cardId.slice(1)}` : 'Comparado con el plantel'} · {c.n} partidos de la
                    temporada
                  </p>
                  {c.entityId > 0 ? (
                    <Link
                      href={`/jugador/${String(c.entityId)}`}
                      className="text-xs font-semibold text-link focus-ring"
                    >
                      Ver el jugador
                    </Link>
                  ) : (
                    <button
                      type="button"
                      className="justify-self-start text-xs font-semibold text-link focus-ring"
                      onClick={onShowCards}
                    >
                      Ver las tarjetas de situaciones
                    </button>
                  )}
                </motion.li>
              );
            })}
          </ul>
          {g.items.length === 0 ? <p className="text-sm text-muted">Sin conclusiones con estos filtros.</p> : null}
        </section>
      ))}
    </div>
  );
}

// --- Tarjetas ------------------------------------------------------------------------------

function SituationCardView({
  card,
  matches,
  index,
}: {
  card: SituationCard;
  matches: Record<number, SituationMatch>;
  index: number;
}) {
  const [openRow, setOpenRow] = useState<string | null>(null);
  const [allRows, setAllRows] = useState(false);
  const empty = !card.available || card.rows.length === 0;
  const opened = card.rows.find((r) => r.param === openRow);
  const meta = METRICS[card.mainMetric];
  const rows = allRows ? card.rows : card.rows.slice(0, VISIBLE_ROWS);
  return (
    <motion.article
      className={`situ-card${empty ? ' situ-card--empty' : ''}`}
      aria-labelledby={`tarjeta-${card.id}`}
      initial={{ opacity: 0, y: 8 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: '0px 0px -40px 0px' }}
      transition={{ duration: 0.3, delay: Math.min(index % 6, 5) * 0.03, ease: [0.16, 1, 0.3, 1] }}
    >
      <header className="grid gap-1">
        <div className="flex items-start justify-between gap-2">
          <h3 id={`tarjeta-${card.id}`} className="text-base font-bold leading-snug">
            {card.title}
          </h3>
          <span className="tabular text-xs text-muted">{card.id.startsWith('s') ? card.id.slice(1) : ''}</span>
        </div>
        <p className="text-xs text-muted">
          {card.condition}
          {card.measured !== 'Resultado del partido' ? ` · mide: ${card.measured.toLowerCase()}` : ''}
        </p>
        <div className="flex flex-wrap items-center gap-1">
          <span className="level-badge">Nivel {card.level}</span>
          {card.estimated ? <span className="level-badge">Estimado</span> : null}
          {!empty ? <span className="text-xs text-muted">Destaca: {meta.label}</span> : null}
        </div>
      </header>

      {!card.available ? (
        <p className="flex items-start gap-2 text-sm text-muted">
          <WarningCircleIcon size={16} aria-hidden="true" className="mt-0.5 shrink-0" />
          <span>
            <span className="font-bold text-fg">n/d.</span> Falta: {card.required}. {card.reason}.
          </span>
        </p>
      ) : card.rows.length === 0 ? (
        <p className="text-sm text-muted">Sin casos en la temporada: la condición no se dio en ningún partido.</p>
      ) : (
        <ul className="situ-rows">
          {rows.map((r) => (
            <SituationRowView
              key={r.param}
              row={r}
              metric={card.mainMetric}
              extras={card.extraMetrics}
              open={openRow === r.param}
              onToggle={() => {
                setOpenRow((v) => (v === r.param ? null : r.param));
              }}
            />
          ))}
        </ul>
      )}

      {!empty ? (
        <div className="flex flex-wrap gap-2">
          {card.rows.length > VISIBLE_ROWS ? (
            <button
              type="button"
              className="chip focus-ring"
              aria-expanded={allRows}
              onClick={() => {
                setAllRows((v) => !v);
              }}
            >
              {allRows ? 'Ver menos filas' : `Ver las ${String(card.rows.length)} filas`}
            </button>
          ) : null}
          <button
            type="button"
            className="chip focus-ring"
            aria-expanded={openRow !== null}
            onClick={() => {
              setOpenRow((v) => (v === null ? (card.rows[0]?.param ?? null) : null));
            }}
          >
            <ListMagnifyingGlassIcon size={14} aria-hidden="true" />
            {openRow === null ? 'Ver los partidos' : 'Ocultar los partidos'}
          </button>
        </div>
      ) : null}

      {opened ? (
        <div className="situ-matches">
          <p className="text-xs font-semibold text-muted">
            {opened.param}: {opened.n} partidos
            {opened.matchIds.length === 0 ? ' · sin datos de cuáles fueron' : ''}
          </p>
          <table className="chart-table">
            <caption className="sr-only">
              Partidos de la fila {opened.param} de {card.title}
            </caption>
            <thead>
              <tr>
                <th scope="col">Fecha</th>
                <th scope="col">Rival</th>
                <th scope="col">Resultado</th>
              </tr>
            </thead>
            <tbody>
              {opened.matchIds.map((id) => {
                const m = matches[id];
                return m ? (
                  <tr key={id}>
                    <td>
                      <Link href={`/partido/${String(id)}`} className="focus-ring hover:underline">
                        {m.date.split('-').reverse().join('/')}
                      </Link>
                    </td>
                    <td>
                      {m.home ? 'vs' : 'en'} {m.opponent}
                    </td>
                    <td>
                      {m.pointsFor}-{m.pointsAgainst} ({m.result})
                    </td>
                  </tr>
                ) : null;
              })}
            </tbody>
          </table>
        </div>
      ) : null}
    </motion.article>
  );
}

/** Posición en la barra de la métrica principal, en su escala (0 a 100). */
function barPosition(metric: MainMetric, v: number): number {
  if (metric === 'win_pct') return Math.max(0, Math.min(100, v));
  // Margen de −20 a +20; puntos de 60 a 110.
  if (metric === 'margin') return Math.max(0, Math.min(100, ((v + 20) / 40) * 100));
  return Math.max(0, Math.min(100, ((v - 60) / 50) * 100));
}

function SituationRowView({
  row,
  metric,
  extras,
  open,
  onToggle,
}: {
  row: SituationRow;
  metric: MainMetric;
  extras: string[];
  open: boolean;
  onToggle: () => void;
}) {
  const small = row.n < SMALL_SAMPLE;
  const h = headline(row, metric);
  return (
    <li>
      <button
        type="button"
        className={`situ-row focus-ring${open ? ' situ-row--open' : ''}`}
        aria-pressed={open}
        onClick={onToggle}
      >
        <span className="situ-row__line">
          <span className="situ-row__param">{row.param}</span>
          <span className="tabular text-sm font-bold">{formatMetric(metric, h.value)}</span>
          <span
            className={`situ-delta tabular ${h.diff === 0 ? 'text-muted' : h.better ? 'value-best' : 'value-worst'}`}
            title={`Contra la temporada (${formatMetric(metric, h.base)})`}
          >
            {h.diff > 0 ? (
              <ArrowUpIcon size={12} weight="bold" aria-hidden="true" />
            ) : h.diff < 0 ? (
              <ArrowDownIcon size={12} weight="bold" aria-hidden="true" />
            ) : null}
            {formatDiff(metric, h.diff)}
          </span>
        </span>
        <span className="situ-bar" aria-hidden="true">
          <motion.span
            className="situ-bar__fill"
            style={{ width: `${String(barPosition(metric, h.value))}%` }}
            initial={{ scaleX: 0 }}
            whileInView={{ scaleX: 1 }}
            viewport={{ once: true }}
            transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
          />
          <span className="situ-bar__base" style={{ left: `${String(barPosition(metric, h.base))}%` }} />
        </span>
        <span className="situ-row__facts tabular">
          <span>{row.n} PJ</span>
          <span>
            {row.w}-{row.l}
          </span>
          {metric !== 'win_pct' ? <span>{N0.format(row.winPct)} % vict.</span> : null}
          {metric !== 'pf' && row.pf !== null ? <span>PF {N1.format(row.pf)}</span> : null}
          {metric !== 'pa' && row.pa !== null ? <span>PC {N1.format(row.pa)}</span> : null}
          {metric !== 'margin' && row.margin !== null ? (
            <span>
              margen {row.margin > 0 ? '+' : ''}
              {N1.format(row.margin)}
            </span>
          ) : null}
          {small ? <span className="situ-small">Muestra pequeña</span> : null}
        </span>
        {extras.some((k) => row.stats[k] !== undefined) ? (
          <span className="situ-row__stats tabular">
            {extras.map((k) => {
              const meta = MATCH_STATS[k];
              const v = row.stats[k];
              const base = row.baseStats[k];
              if (!meta || v === undefined) return null;
              const d = base === undefined ? null : v - base;
              const tone =
                d === null || Math.abs(d) < 0.05 || meta.better === null
                  ? 'text-muted'
                  : d > 0 === meta.better
                    ? 'value-best'
                    : 'value-worst';
              return (
                <span key={k} className="situ-stat">
                  {meta.label} <strong>{meta.percent ? `${N0.format(v)} %` : N1.format(v)}</strong>
                  {d !== null ? (
                    <span className={tone}>
                      {' '}
                      ({d >= 0 ? '+' : '−'}
                      {meta.percent ? `${N0.format(Math.abs(d))} pp` : N1.format(Math.abs(d))})
                    </span>
                  ) : null}
                </span>
              );
            })}
          </span>
        ) : null}
      </button>
    </li>
  );
}

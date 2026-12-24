-- Cambio de temporada: al cargar una temporada nueva, los partidos de las anteriores pasan a 'archivado'.
-- No se borra nada; las vistas ya piden status = 'jugado', así que muestran solo la temporada en curso.
-- shortcut: el ritmo medio de los rivales (rival_pace en core.situ_base) sigue promediando todas las
-- temporadas; filtrarlo obliga a recrear la vista materializada y todas las que dependen de ella.
alter table core.game drop constraint game_status_check;
alter table core.game add constraint game_status_check
  check (status in ('programado', 'jugado', 'suspendido', 'postergado', 'cancelado', 'archivado'));

do $$
declare
  v_def text := pg_get_functiondef('ingest.load_batch(jsonb)'::regprocedure);
  v_new text;
begin
  v_new := replace(v_def, 'returning season_id into v_season_id;', 'returning season_id into v_season_id;
  update core.game set status = ''archivado''
  where status = ''jugado'' and season_id in (
    select s.season_id from core.season s
    where s.competition_id = v_comp_id and s.name_es < p_batch -> ''competition'' ->> ''season'');');
  if v_new = v_def then
    raise exception 'No se encontró la temporada en ingest.load_batch';
  end if;
  execute v_new;
end;
$$;
revoke all on all functions in schema ingest from public, anon, authenticated;
grant execute on all functions in schema ingest to service_role;

create or replace view api.player_summary
with (security_invoker = true) as
with boca_lines as (
  -- Solo las líneas de Boca; un jugador que estuvo en el banco sin entrar (0 segundos) no suma partido.
  select s.*, g.game_date
  from core.player_game_stats s
  join core.team t on t.team_id = s.team_id and t.is_boca
  join core.game g on g.game_id = s.game_id and g.status = 'jugado'
),
last_shirt as (
  -- El dorsal puede cambiar en la temporada: se muestra el del último partido.
  select distinct on (l.player_id) l.player_id, l.shirt_number
  from boca_lines l
  order by l.player_id, l.game_date desc
)
select p.player_id,
       p.full_name,
       p.known_as,
       p.position_raw,
       p.height_cm,
       ls.shirt_number,
       count(*) filter (where l.seconds > 0)::int  as matches,
       count(*) filter (where l.started)::int       as starts,
       round(sum(l.seconds) / 60.0)::int             as minutes,
       sum(l.pts)::int                               as pts,
       sum(l.orb + l.drb)::int                       as reb,
       sum(l.ast)::int                               as ast,
       sum(l.efficiency)::int                        as efficiency
from boca_lines l
join core.player p on p.player_id = l.player_id
left join last_shirt ls on ls.player_id = l.player_id
group by p.player_id, p.full_name, p.known_as, p.position_raw, p.height_cm, ls.shirt_number;

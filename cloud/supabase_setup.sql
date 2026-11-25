-- Supabase: tabla donde EMQX guarda las mediciones del Gemelo Digital L419
-- Ejecutar completo en Supabase -> SQL Editor -> New query -> Run.

-- 1) Tabla de mediciones (una fila por mensaje JSON del gateway)
create table if not exists public.mediciones (
  id         bigint generated always as identity primary key,
  recibido   timestamptz not null default now(),          -- cuándo llegó a Supabase
  grupo      text,                                         -- del tópico utec/gemelo/<grupo>/...
  nodo       smallint not null,                            -- 1 CO2 ... 7 ambiente
  tipo       text not null,                                -- co2, audio, gas, luz, termico, magnetico, ambiente
  ts         bigint,                                       -- hora de la medición (ms Unix)
  fecha      timestamptz generated always as (to_timestamp(ts / 1000.0)) stored,
  anomalias  text,
  datos      jsonb not null                                -- el mensaje completo
);
create index if not exists mediciones_tipo_fecha on public.mediciones (tipo, fecha desc);
create index if not exists mediciones_nodo_id    on public.mediciones (nodo, id desc);

-- 2) Función que usa EMQX para insertar (recibe el JSON tal cual llega por MQTT)
create or replace function public.insertar_medicion(m jsonb, topico text default null)
returns void
language sql
security definer
set search_path = public
as $$
  insert into public.mediciones (grupo, nodo, tipo, ts, anomalias, datos)
  values (split_part(topico, '/', 3), (m->>'nodo')::smallint, m->>'tipo',
          (m->>'ts')::bigint, m->>'anomalias', m);
$$;
revoke execute on function public.insertar_medicion(jsonb, text) from public, anon, authenticated;
grant  execute on function public.insertar_medicion(jsonb, text) to service_role;

-- 3) Vista con el último mensaje de cada nodo (estado actual del aula)
create or replace view public.ultimos with (security_invoker = true) as
  select distinct on (nodo) *
  from public.mediciones
  order by nodo, id desc;

-- 4) Seguridad: la interfaz solo puede LEER (con la clave anon). Escribir solo EMQX (service_role).
alter table public.mediciones enable row level security;
drop policy if exists "lectura para la interfaz" on public.mediciones;
create policy "lectura para la interfaz" on public.mediciones
  for select to anon, authenticated using (true);

-- 5) Tiempo real: la interfaz recibe cada fila nueva al instante
alter publication supabase_realtime add table public.mediciones;

-- 6) (Recomendado) Borrar automáticamente datos de más de 7 días para no llenar el plan gratuito
create extension if not exists pg_cron;
select cron.schedule('limpiar-mediciones', '0 4 * * *',
  $$delete from public.mediciones where recibido < now() - interval '7 days'$$);

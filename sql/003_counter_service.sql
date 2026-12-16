-- 003: counters.service_id, the service a counter usually serves.
-- The Admin Dashboard picks a service when creating a counter, and the Staff Dashboard
-- pre-selects the counter that matches the chosen service. Optional (NULL = any service).
-- Safe to run more than once.

alter table public.counters add column if not exists service_id uuid;

alter table public.counters drop constraint if exists counters_service_id_fkey;
alter table public.counters add constraint counters_service_id_fkey
    foreign key (service_id) references public.services(id) on delete set null;

create index if not exists idx_counters_service on public.counters (service_id);

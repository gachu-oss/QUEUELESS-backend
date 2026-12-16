-- 004: organisation_members.counter_id, the counter a staff member usually works at.
-- Set from the Admin Dashboard's Staff tab. Optional (NULL = unassigned). Safe to run more than once.

alter table public.organisation_members add column if not exists counter_id uuid;

alter table public.organisation_members drop constraint if exists organisation_members_counter_id_fkey;
alter table public.organisation_members add constraint organisation_members_counter_id_fkey
    foreign key (counter_id) references public.counters(id) on delete set null;

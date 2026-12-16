-- 002: services.prefix, the short code used in ticket numbers (e.g. "GC" -> GC-001).
-- Needed by the frontend (create-service form and service cards). Safe to run more than once.

alter table public.services add column if not exists prefix text;

-- Existing rows (if any) get a prefix from the first letters of their name
update public.services
set prefix = upper(left(regexp_replace(name, '[^A-Za-z]', '', 'g'), 3))
where prefix is null;

alter table public.services alter column prefix set not null;

alter table public.services drop constraint if exists services_prefix_format_check;
alter table public.services add constraint services_prefix_format_check
    check (prefix ~ '^[A-Z]{1,5}$');

-- A prefix is unique within one organisation (two orgs may both use "GC")
alter table public.services drop constraint if exists services_organisation_id_prefix_key;
alter table public.services add constraint services_organisation_id_prefix_key
    unique (organisation_id, prefix);

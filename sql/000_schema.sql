-- 000: Base schema for QueueLess (PostgreSQL / Supabase).
-- Matches the SQLAlchemy models in app/models/.
-- Run 000 through 004 in order in the Supabase SQL Editor.
-- Safe to run more than once; existing tables and data are kept.

-- 1. User accounts (QueueLess manages auth with FastAPI + JWT + Google, not auth.users)
create table if not exists public.profiles (
  id            uuid primary key default gen_random_uuid(),
  full_name     text not null,
  email         text not null,
  password_hash text,
  google_id     text unique,
  role          text not null default 'CUSTOMER'
                constraint profiles_role_check
                check (role in ('CUSTOMER', 'STAFF', 'ADMIN')),
  phone         text unique,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  constraint profiles_login_method_check
    check (password_hash is not null or google_id is not null)
);

-- 2. Organisations (clinics, banks, service centres)
create table if not exists public.organisations (
  id          uuid primary key default gen_random_uuid(),
  name        text not null,
  slug        text not null unique,
  description text,
  location    text,
  created_by  uuid not null references public.profiles(id),
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

-- 3. Services (queues offered by an organisation)
-- Note: database column is average_service_minutes (mapped to avg_service_minutes in the API)
create table if not exists public.services (
  id                      uuid primary key default gen_random_uuid(),
  organisation_id         uuid not null references public.organisations(id) on delete cascade,
  name                    text not null,
  prefix                  text not null
                          constraint services_prefix_format_check
                          check (prefix ~ '^[A-Z]{1,5}$'),
  description             text,
  average_service_minutes integer not null default 10,
  is_active               boolean not null default true,
  created_at              timestamptz not null default now(),
  updated_at              timestamptz not null default now(),
  unique (organisation_id, name),
  constraint services_organisation_id_prefix_key unique (organisation_id, prefix)
);

create index if not exists idx_services_organisation
  on public.services (organisation_id);

-- 4. Counters (desks or windows where staff serve customers)
create table if not exists public.counters (
  id              uuid primary key default gen_random_uuid(),
  organisation_id uuid not null references public.organisations(id) on delete cascade,
  name            text not null,
  counter_number  integer,
  service_id      uuid references public.services(id) on delete set null,
  is_active       boolean not null default true,
  created_at      timestamptz not null default now(),
  unique (organisation_id, name),
  unique (organisation_id, counter_number)
);

create index if not exists idx_counters_organisation
  on public.counters (organisation_id);

-- 5. Organisation members (links staff and org admins to an organisation)
create table if not exists public.organisation_members (
  id              uuid primary key default gen_random_uuid(),
  organisation_id uuid not null references public.organisations(id) on delete cascade,
  user_id         uuid not null references public.profiles(id) on delete cascade,
  role            text not null
                  constraint organisation_members_role_check
                  check (role in ('STAFF', 'ORG_ADMIN')),
  counter_id      uuid references public.counters(id) on delete set null,
  is_active       boolean not null default true,
  created_at      timestamptz not null default now(),
  unique (organisation_id, user_id)
);

create index if not exists idx_organisation_members_organisation
  on public.organisation_members (organisation_id);

create index if not exists idx_organisation_members_user
  on public.organisation_members (user_id);

-- 6. Tickets (one customer's place in one service's queue for one day)
create table if not exists public.tickets (
  id                uuid primary key default gen_random_uuid(),
  organisation_id   uuid not null references public.organisations(id),
  service_id        uuid not null references public.services(id),
  customer_id       uuid not null references public.profiles(id),
  counter_id        uuid references public.counters(id),
  assigned_staff_id uuid references public.profiles(id),
  ticket_number     text not null,
  ticket_date       date not null,
  status            text not null default 'WAITING'
                    constraint tickets_status_check
                    check (status in ('WAITING', 'CALLED', 'SERVING', 'COMPLETED', 'CANCELLED', 'SKIPPED')),
  created_at        timestamptz not null default now(),
  called_at         timestamptz,
  serving_at        timestamptz,
  completed_at      timestamptz,
  cancelled_at      timestamptz,
  skipped_at        timestamptz
);

create index if not exists idx_tickets_service
  on public.tickets (service_id);

create index if not exists idx_tickets_org_date
  on public.tickets (organisation_id, ticket_date);

create index if not exists idx_tickets_customer_created
  on public.tickets (customer_id, created_at desc);

-- Ticket numbers restart daily per service (e.g. GC-001)
create unique index if not exists tickets_service_date_number_key
  on public.tickets (service_id, ticket_date, ticket_number);

-- One active ticket per customer per service across any day (stale rows are closed by ticket_service.py)
create unique index if not exists tickets_one_active_per_customer_service_key
  on public.tickets (customer_id, service_id)
  where status in ('WAITING', 'CALLED', 'SERVING');

-- 7. Ticket events (audit log of every status transition)
create table if not exists public.ticket_events (
  id              uuid primary key default gen_random_uuid(),
  ticket_id       uuid not null references public.tickets(id) on delete cascade,
  previous_status text,
  new_status      text not null,
  changed_by      uuid references public.profiles(id),
  note            text,
  created_at      timestamptz not null default now()
);

create index if not exists idx_ticket_events_ticket
  on public.ticket_events (ticket_id);

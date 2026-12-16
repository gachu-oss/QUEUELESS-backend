-- 001: QueueLess handles its own authentication (FastAPI + JWT + Google).
-- profiles no longer depends on Supabase's auth.users table.
-- Safe to run more than once.

-- 1. Stop depending on Supabase Auth
drop trigger if exists on_auth_user_created on auth.users;
drop function if exists public.handle_new_user();
alter table public.profiles drop constraint if exists profiles_id_fkey;
alter table public.profiles alter column id set default gen_random_uuid();

-- 2. Columns needed for login
alter table public.profiles add column if not exists email         text;
alter table public.profiles add column if not exists password_hash text;  -- NULL for Google-only accounts
alter table public.profiles add column if not exists google_id     text;  -- Google's "sub" id
alter table public.profiles add column if not exists role          text not null default 'CUSTOMER';
alter table public.profiles alter column role set default 'CUSTOMER';

alter table public.profiles alter column email set not null;

-- 3. Rules
alter table public.profiles drop constraint if exists profiles_role_check;
alter table public.profiles add constraint profiles_role_check
    check (role in ('CUSTOMER', 'STAFF', 'ADMIN'));

alter table public.profiles drop constraint if exists profiles_login_method_check;
alter table public.profiles add constraint profiles_login_method_check
    check (password_hash is not null or google_id is not null);

create unique index if not exists profiles_email_lower_key on public.profiles (lower(email));
create unique index if not exists profiles_google_id_key   on public.profiles (google_id);

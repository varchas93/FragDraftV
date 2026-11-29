-- Run this file in the Supabase SQL Editor before adding the app secrets.

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text not null,
  display_name text not null check (char_length(display_name) between 2 and 40),
  created_at timestamptz not null default now()
);

create table if not exists public.admins (
  user_id uuid primary key references auth.users(id) on delete cascade,
  created_at timestamptz not null default now()
);

create or replace function public.is_admin()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (select 1 from public.admins where user_id = auth.uid());
$$;

create table if not exists public.app_state (
  id text primary key check (id = 'default'),
  payload jsonb not null default '{"tournaments": []}'::jsonb,
  updated_at timestamptz not null default now()
);

insert into public.app_state (id) values ('default') on conflict (id) do nothing;

create table if not exists public.team_entries (
  id uuid primary key,
  tournament_id text not null,
  user_id uuid not null references auth.users(id) on delete cascade,
  owner text not null,
  team_name text not null check (char_length(team_name) between 3 and 30),
  players jsonb not null check (jsonb_typeof(players) = 'array' and jsonb_array_length(players) = 5),
  captain text not null,
  vice_captain text not null,
  created_at timestamptz not null default now()
);

alter table public.profiles enable row level security;
alter table public.admins enable row level security;
alter table public.app_state enable row level security;
alter table public.team_entries enable row level security;

-- Allow a signed-in user to read only their own admin membership. The app
-- primarily uses is_admin(), but this policy keeps direct membership checks
-- safe and functional for authenticated clients.
create policy "read own admin membership" on public.admins
for select to authenticated using (user_id = auth.uid());

create policy "read own profile" on public.profiles for select to authenticated using (id = auth.uid());
create policy "create own profile" on public.profiles for insert to authenticated with check (id = auth.uid());
create policy "update own profile" on public.profiles for update to authenticated using (id = auth.uid()) with check (id = auth.uid());

create policy "read tournament state" on public.app_state for select to authenticated using (true);
create policy "admins update tournament state" on public.app_state for update to authenticated using (public.is_admin()) with check (public.is_admin());

create policy "read tournament entries" on public.team_entries for select to authenticated using (true);
create policy "create own tournament entry" on public.team_entries for insert to authenticated with check (user_id = auth.uid());
create policy "admins manage tournament entries" on public.team_entries for all to authenticated using (public.is_admin()) with check (public.is_admin());

-- After signing up through the app, make the intended owner an admin once:
-- insert into public.admins (user_id)
-- select id from auth.users where email = 'your-email@example.com';

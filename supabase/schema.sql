-- DropAI: accounts with owner approval.
-- Run this once in the Supabase dashboard: SQL Editor -> New query -> paste -> Run.

create table if not exists public.profiles (
  id          uuid primary key references auth.users (id) on delete cascade,
  email       text not null,
  full_name   text,
  message     text,
  status      text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  role        text not null default 'user' check (role in ('user', 'admin')),
  created_at  timestamptz not null default now(),
  decided_at  timestamptz
);

alter table public.profiles enable row level security;

-- Every new sign-up gets a profile that waits for approval.
create or replace function public.handle_new_user()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, email, full_name, message)
  values (
    new.id,
    new.email,
    left(coalesce(new.raw_user_meta_data ->> 'full_name', ''), 120),
    left(coalesce(new.raw_user_meta_data ->> 'message', ''), 500)
  );
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- Admin check that does not trigger the row policies recursively.
create or replace function public.is_admin()
returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.profiles where id = auth.uid() and role = 'admin' and status = 'approved');
$$;

-- Users see only their own profile; the owner sees all.
drop policy if exists "read own or admin" on public.profiles;
create policy "read own or admin" on public.profiles
  for select to authenticated using (id = auth.uid() or public.is_admin());

-- Only the owner may change status or role. There is no insert or delete policy:
-- profiles are created by the trigger above and removed with the account.
drop policy if exists "admin updates" on public.profiles;
create policy "admin updates" on public.profiles
  for update to authenticated using (public.is_admin()) with check (public.is_admin());

-- ---------------------------------------------------------------------------
-- After registering your own account on the site, make yourself the owner
-- (replace the address, then run only this statement):
--
-- update public.profiles set role = 'admin', status = 'approved' where email = 'deine@email.de';

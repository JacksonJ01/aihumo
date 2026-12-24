-- Run as the schema owner after reviewing existing auth triggers and grants.
begin;
create schema if not exists private;
revoke create on schema private from public, anon, authenticated;

-- Caller-supplied UUIDs must never authorize writing a different profile.
do $$
begin
  if to_regprocedure('public.bootstrap_user_profile(uuid,text,text,text)') is not null then
    revoke execute on function public.bootstrap_user_profile(uuid,text,text,text)
      from public, anon, authenticated;
  end if;
end $$;

create or replace function private."createWorkoutProfile"()
returns trigger language plpgsql security definer set search_path = ''
as $$
begin
  insert into public."userProfiles" ("id", "userName", "displayName", "email", "primaryGoal", "focus", "expLevel")
  values (new.id, 'athlete' || replace(new.id::text, '-', ''),
    coalesce(nullif(left(btrim(new.raw_user_meta_data ->> 'displayName'), 60), ''), 'Athlete'),
    coalesce(new.email, new.id::text || '@placeholder.local'), '', 'General', 'Beginner')
  on conflict ("id") do nothing;
  insert into public."workoutPref" ("userID") values (new.id)
  on conflict ("userID") do nothing;
  return new;
end;
$$;
revoke execute on function private."createWorkoutProfile"() from public, anon, authenticated;
drop trigger if exists "on_auth_user_created" on auth.users;
create trigger "on_auth_user_created" after insert on auth.users
for each row execute function private."createWorkoutProfile"();

-- Existing edits always win. A conflicting identity aborts the transaction for review.
insert into public."userProfiles" ("id", "userName", "displayName", "email", "primaryGoal", "focus", "expLevel")
select u.id, 'athlete' || replace(u.id::text, '-', ''),
  coalesce(nullif(left(btrim(u.raw_user_meta_data ->> 'displayName'), 60), ''), 'Athlete'),
  coalesce(u.email, u.id::text || '@placeholder.local'), '', 'General', 'Beginner'
from auth.users u where not exists (select 1 from public."userProfiles" p where p.id = u.id)
on conflict ("id") do nothing;
insert into public."workoutPref" ("userID") select id from auth.users
on conflict ("userID") do nothing;

alter table public."userProfiles" enable row level security;
alter table public."workoutPref" enable row level security;
revoke all on public."userProfiles", public."workoutPref" from public, anon;
revoke delete on public."userProfiles", public."workoutPref" from authenticated;
grant select, insert, update on public."userProfiles", public."workoutPref" to authenticated;
-- Restrictive checks also apply if a deployment has extra permissive policies.
drop policy if exists "profile owner only" on public."userProfiles";
create policy "profile owner only" on public."userProfiles" as restrictive for all to authenticated
using ((select auth.uid()) = id)
with check ((select auth.uid()) = id and lower(email) = lower((select auth.jwt() ->> 'email')));
drop policy if exists "preference owner only" on public."workoutPref";
create policy "preference owner only" on public."workoutPref" as restrictive for all to authenticated
using ((select auth.uid()) = "userID") with check ((select auth.uid()) = "userID");
drop policy if exists "users manage own profile" on public."userProfiles";
create policy "users manage own profile" on public."userProfiles" for all to authenticated using ((select auth.uid())=id) with check ((select auth.uid())=id);
drop policy if exists "users manage own preferences" on public."workoutPref";
create policy "users manage own preferences" on public."workoutPref" for all to authenticated using ((select auth.uid())="userID") with check ((select auth.uid())="userID");
commit;

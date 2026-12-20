-- Apply deliberately to the target Supabase project before enabling studio uploads.
-- Private bucket; each authenticated user may access only their own prefix.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('studio-recordings', 'studio-recordings', false, 52428800,
  array['video/mp4', 'video/webm', 'video/quicktime', 'application/json'])
on conflict (id) do nothing;

do $$
begin
  if exists (select 1 from storage.buckets where id = 'studio-recordings' and public) then
    raise exception 'studio-recordings must be private; review the existing bucket before continuing';
  end if;
end $$;

drop policy if exists "studio read own" on storage.objects;
drop policy if exists "studio insert own" on storage.objects;
drop policy if exists "studio delete own" on storage.objects;
create policy "studio read own" on storage.objects for select to authenticated
using (bucket_id = 'studio-recordings' and (storage.foldername(name))[1] = (select auth.uid()::text));
create policy "studio insert own" on storage.objects for insert to authenticated
with check (bucket_id = 'studio-recordings' and (storage.foldername(name))[1] = (select auth.uid()::text));
create policy "studio delete own" on storage.objects for delete to authenticated
using (bucket_id = 'studio-recordings' and (storage.foldername(name))[1] = (select auth.uid()::text));

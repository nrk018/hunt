-- Run this in Supabase: SQL Editor → New query → Run
-- Enables pgvector and a private bucket for resume files.

create extension if not exists vector;

insert into storage.buckets (id, name, public)
values ('resumes', 'resumes', false)
on conflict (id) do nothing;

-- Service role (used by Hunt API) bypasses RLS.
-- Authenticated users should not read other people's resumes via the anon key.
drop policy if exists "hunt_resumes_no_anon" on storage.objects;
create policy "hunt_resumes_no_anon"
on storage.objects
for select
to anon
using (false);

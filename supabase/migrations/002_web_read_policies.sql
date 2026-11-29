-- The web landing page displays tournament names/statuses before sign-in.
-- Tournament payload contains public competition data, not private user data.
create policy "public can read tournament state" on public.app_state
for select to anon using (true);

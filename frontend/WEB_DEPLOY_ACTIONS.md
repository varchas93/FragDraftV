# Web deployment actions

## Supabase

1. Run `supabase/migrations/002_web_read_policies.sql` after the initial migration.
2. Confirm Realtime is enabled for `public.app_state` and `public.team_entries` in Supabase Database → Replication.
3. Keep `service_role` private. Vercel only receives the publishable/anon key.
4. Confirm the owner user remains in `public.admins`.

## Vercel

1. Set the project root to `frontend/`.
2. Add `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` to Preview and Production environments.
3. Redeploy the latest GitHub commit.
4. Test `/login`, account creation, `/dashboard`, a live tournament, and squad submission in an incognito window.
5. Check Vercel Runtime Logs if authentication fails.

## Current migration boundary

The web frontend now reads the shared tournament state, submits squads, shows leaderboards, and refreshes when Supabase changes. The full admin tournament builder and CSV upload UI still need to be migrated from Streamlit before retiring the Streamlit deployment; continue using the existing Streamlit admin console for those operations during this transition.

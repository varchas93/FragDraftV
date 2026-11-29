# Frag Draft V web migration

## Current product surface

- Supabase email/password authentication with profiles and admin authorization.
- Home lanes for live, upcoming, and completed master tournaments.
- Master tournaments with child rounds and inherited player pools.
- Team builder: five players, captain, vice-captain, and multiple entries per user.
- Tournament leaderboards with eliminations, contribution bonuses, and optional assist scoring.
- Admin workflows for tournament creation, pool management, status changes, stats imports, joined teams, and deletion.
- CEGC and PMGC seeded tournament assets and round imports.

## Web migration decisions

- Next.js App Router + TypeScript + Tailwind CSS on Vercel.
- Supabase browser client for public reads and authenticated user actions.
- Supabase server client for protected route checks and admin mutations.
- Existing `profiles`, `admins`, `app_state`, and `team_entries` tables remain the initial compatibility layer.
- Tournament and stats data should move from the JSON `app_state.payload` into normalized tables before production scale: `tournaments`, `tournament_rounds`, `tournament_players`, `stat_imports`, and `player_stats`.
- RLS remains the source of truth; the service-role key is never exposed to browser code.

## Migration order

1. Foundation and shared visual language.
2. Auth and protected routes.
3. Home/master-round browsing.
4. Team builder and user dashboard.
5. Leaderboards and scoring parity.
6. Admin management and CSV imports.
7. Realtime, tests, and Vercel deployment.

# Frag Draft V

A free-to-play BGMI fantasy-tournament app. Players can create accounts, build multiple five-player teams, and join open tournaments. Admins create tournaments, manage player pools, upload stats, and lock entries.

## Run locally

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

Without Supabase settings, the project runs in local-demo mode and stores data in `data.json`.

## Shared login and database

The hosted version uses Supabase Auth (email/password) and Postgres. This keeps each player's login and teams separate while letting everyone see tournament leaderboards.

1. Create a free Supabase project.
2. In its SQL Editor, run [`supabase/migrations/001_initial.sql`](supabase/migrations/001_initial.sql).
3. Sign up through the app once. In the SQL Editor, add your account as the first admin using the final commented command in that migration.
4. Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`, then add the project URL and **anon** key from Supabase's API settings. Never add a service-role key to Streamlit.
5. Restart the app. Sign in as the admin and use **Import existing local demo data** once if you want to preserve the archive's tournaments and sample entries.

For Streamlit Community Cloud, add the same values in the app's **Secrets** settings instead of committing `secrets.toml`. Deploy the repository with `app.py` as the entrypoint; the result is a shareable `*.streamlit.app` link.

## Data files

- `teams.csv` contains one row per fantasy team and exactly five distinct players.
- `stats.csv` accepts `player,elims` rows and optional `contribution` values. Repeated player rows are summed; use `player_id` or `esports_team` to distinguish identical player handles.
- `player_stats.csv` contains normalized player elimination totals for Overall, Week 1, Week 2, Week 3, and Upper Bracket, imported from the supplied player workbook.

The first launch imports the supplied CSVs as a demo tournament. Local-demo mode persists users' local teams, tournaments, player pools, and stats in `data.json`. The local demo admin PIN is `admin123`; set `BGMI_ADMIN_PIN` before a private local demonstration. Hosted mode uses individual email/password accounts instead.

Tournament creation requires selecting 16 to 24 esports teams. The selected period supplies the eligible player pool. Player suggestions are ranked using each player's Overall eliminations plus imported eliminations from all tournaments. Each tournament leaderboard uses only that tournament's imported kills lists.

Admins can import eliminations as any single match or non-overlapping match range, or use the preset three-part schedule (Match 1, Matches 2–4, Matches 5–6). Each CSV contains only the selected match/range; repeated player rows are summed. An optional `contribution` column accepts percentages from 0–100 or ratios from 0–1. At 3 or more eliminations, each full 10% contribution tier adds one bonus point (10–<20%=1, 20–<30%=2, continuing through 90–100%=10); below 3 eliminations the bonus is zero. Captain and Vice-Captain multipliers apply to elimination and contribution points together. Re-uploading the same range replaces it. Overlapping ranges are blocked until the old batch is removed. Saved imports combine for the tournament leaderboard and Overall suggestions; rankings remain provisional until all six matches are covered.

Admins can remove an esports team from a tournament pool when no submitted fantasy entry uses its players. Deleting a tournament requires typing its name and also deletes that tournament's fantasy entries.

The admin's Joined teams tab filters entries by tournament and shows each fantasy team, owner, roster, Captain, Vice-Captain, and join timestamp.

Scoring is elimination `+10`, contribution bonus as described above, Captain `2x`, and Vice-Captain `1.5x`. Assists, placement, and survival-time points are not scored.

## Tests

```powershell
python -m pytest
```

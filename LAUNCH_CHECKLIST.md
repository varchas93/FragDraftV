# Frag Draft V launch checklist

## 1. Test the product locally

- Install dependencies with `pip install -r requirements.txt`.
- Run `streamlit run app.py`.
- Create a test account and verify sign-in, sign-out, and password validation.
- Create two squads in the same tournament and confirm that “My squads” only shows the signed-in user’s squads.
- Open the leaderboard from a second browser session and confirm the shared entries are visible.
- As admin, create a test tournament, upload a small stats file, and lock the tournament.
- Test the locked state: new squads must not be accepted after lock.

## 2. Configure Supabase

- Create a Supabase project on the free plan.
- Run `supabase/migrations/001_initial.sql` in the Supabase SQL Editor.
- Add the public project URL and anon key to Streamlit secrets. Do not use the service-role key in the app.
- Create the owner account through the app.
- Add the owner account to `public.admins` with the SQL comment at the end of the migration.
- Sign in as the owner and import the local demo data once, if desired.
- In Supabase Auth settings, decide whether email confirmation should be required for the pilot.

## 3. Publish the app

- Put the project in a GitHub repository. Keep `.streamlit/secrets.toml`, `.env`, and `data.json` out of the repository if they contain real data.
- Deploy `app.py` from Streamlit Community Cloud.
- Add the Supabase secrets in the Streamlit Cloud Secrets panel.
- Open the generated `*.streamlit.app` URL in an incognito window and test sign-up from outside your account.
- Send friends the hosted URL, not the local `127.0.0.1` address.

## 4. Run the first tournament

- Publish the tournament name, entry deadline, scoring rules, and number of allowed squads per user.
- Confirm the eligible esports teams and player pool.
- Ask each friend to create an account and submit a squad before the deadline.
- Lock entries before the first match starts.
- Upload each match or match-range stats import after results are available.
- Share the leaderboard link after each update.
- Keep a short record of corrections and announce any score adjustments to players.

## 5. Before inviting more people

- Replace the local demo admin PIN workflow with Supabase admin access only.
- Add a password-reset link and a friendly “email not confirmed” message.
- Add a database backup/export routine.
- Decide whether one user may submit unlimited squads or set a per-tournament cap.
- Add a privacy notice explaining what email and display-name data is stored.

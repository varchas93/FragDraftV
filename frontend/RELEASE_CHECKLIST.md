# Frag Draft V release candidate

## Local checks

- `npm ci`
- `npm test`
- `npm run build`
- Test `/login`, account creation, sign out, and `/dashboard` redirect behavior.
- Test a regular user cannot access `/dashboard/admin`.
- Test the admin account can access `/dashboard/admin`.
- Test two users submitting squads to the same open round.
- Test a closed round rejects team creation.
- Test master tournament → child round navigation on a phone viewport.

## Supabase security checks

- Use only the publishable/anon key in Vercel variables.
- Never expose the service-role key in browser code.
- Confirm RLS is enabled on `profiles`, `admins`, `app_state`, and `team_entries`.
- Confirm users can insert only their own profile and team entries.
- Confirm only `public.is_admin()` can update tournament state or manage entries.
- Confirm the owner account exists in `public.admins`.

## Vercel deployment

Set the project root to `frontend/` and add:

```text
NEXT_PUBLIC_SUPABASE_URL=https://ngwwbudjfkvtztcqzlvm.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=<publishable-key>
```

Deploy a Preview first. Test registration and login in an incognito window, then promote the verified preview to Production.

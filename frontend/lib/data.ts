import { createSupabaseServerClient } from "./supabase-server";
import type { AppState, FantasyTeam } from "./domain";

export async function loadAppState() {
  const supabase = await createSupabaseServerClient();
  const [{ data: state }, { data: entries }] = await Promise.all([
    supabase.from("app_state").select("payload").eq("id", "default").maybeSingle(),
    supabase.from("team_entries").select("id,tournament_id,team_name,owner,players,captain,vice_captain").order("created_at", { ascending: false }),
  ]);
  const payload = (state?.payload || { tournaments: [] }) as AppState;
  return { tournaments: payload.tournaments || [], teams: (entries || []) as FantasyTeam[] };
}

export async function loadPublicTournaments() {
  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.from("app_state").select("payload").eq("id", "default").maybeSingle();
  return ((data?.payload as AppState | null)?.tournaments || []);
}

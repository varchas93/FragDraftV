import { createSupabaseServerClient } from "./supabase-server";
import type { AppState, FantasyTeam } from "./domain";
import { PMGC_RED_TEAMS } from "./pmgc-red";
import { PMGC_GREEN_TEAMS } from "./pmgc-green";

function repairPools(tournaments:any[]){return tournaments.map((item:any)=>{const teams=item.name==="Group Stage - Red"?PMGC_RED_TEAMS:item.name==="Group Stage - Green"?PMGC_GREEN_TEAMS:null;if(item.name?.toLowerCase().includes("pmgc grand finals"))item.include_assist_points=true,item.include_contribution_points=true;if(!teams||item.players?.length)return item;return {...item,status:"open",players:Object.entries(teams).flatMap(([team,names])=>(names as string[]).map((player,index)=>({id:`${team}::${player}`,player,esports_team:team,period:"PMGC 2026",rank:index+1,elims:0,points:0})))}})}

export async function loadAppState() {
  const supabase = await createSupabaseServerClient();
  const [{ data: state }, { data: entries }] = await Promise.all([
    supabase.from("app_state").select("payload").eq("id", "default").maybeSingle(),
    supabase.from("team_entries").select("id,tournament_id,team_name,owner,players,captain,vice_captain").order("created_at", { ascending: false }),
  ]);
  const payload = (state?.payload || { tournaments: [] }) as AppState;
  const stored=(entries||[]) as FantasyTeam[];const imported=(payload.tournaments||[]).flatMap((t:any)=>(t.imported_teams||[]));const teams=[...stored,...imported.filter((x:any)=>!stored.some(y=>y.id===x.id))] as FantasyTeam[];return { tournaments: repairPools(payload.tournaments || []), teams };
}

export async function loadPublicTournaments() {
  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.from("app_state").select("payload").eq("id", "default").maybeSingle();
  return ((data?.payload as AppState | null)?.tournaments || []);
}

import { redirect } from "next/navigation";
import { createSupabaseServerClient } from "../../lib/supabase-server";
import { loadAppState } from "../../lib/data";
import { childRounds, lane, type Tournament } from "../../lib/domain";
import ProfileNav from "../../components/profile-nav";

export default async function DashboardPage() {
  const supabase = await createSupabaseServerClient(); const { data: { user } } = await supabase.auth.getUser(); if (!user) redirect("/login?next=/dashboard");
  const { data: profile } = await supabase.from("profiles").select("display_name,email").eq("id", user.id).maybeSingle(); const data = await loadAppState(); const masters = data.tournaments.filter(item => item.is_master || !item.master_id);
  return <main className="shell"><header className="topbar"><div className="brand">FRAG <span>DRAFT V</span></div><ProfileNav email={profile?.email || user.email || ""} displayName={profile?.display_name || "Player"} /></header><section className="hero"><div className="kicker">Player dashboard</div><h1>Pick your five.<br/><span>Beat the board.</span></h1><p>Welcome back, {profile?.display_name || user.email}. Choose a live tournament round to build your squad.</p></section><section className="lane"><h2>Live ongoing tournaments</h2><p>Open rounds accept new squads.</p><div className="cards">{masters.filter(item => lane(item.status) === "live" || childRounds(data.tournaments, item.id).some(round => lane(round.status) === "live")).map(master => <TournamentCard key={master.id} tournament={master} rounds={childRounds(data.tournaments, master.id)} teams={data.teams.length} />)}</div>{masters.length === 0 && <p>No tournaments have been published yet.</p>}</section><section className="lane"><h2>Your squads</h2><p>{data.teams.length} squads are currently stored in Supabase.</p><a className="button" href="/">Browse public arena</a></section></main>;
}
function TournamentCard({ tournament, rounds, teams }: { tournament: Tournament; rounds: Tournament[]; teams: number }) { return <article className="card live"><div><span className="pill">LIVE</span><h3>{tournament.name}</h3><small>{tournament.players?.length || 0} players · {teams} squads</small>{rounds.length > 0 && <p>Rounds: {rounds.map(round => round.name).join(" · ")}</p>}</div><a className="button" href={`/dashboard/tournaments/${tournament.id}`}>Open tournament</a></article>; }

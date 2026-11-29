import { notFound, redirect } from "next/navigation";
import { createSupabaseServerClient } from "../../../../lib/supabase-server";
import { loadAppState } from "../../../../lib/data";
import { childRounds, lane } from "../../../../lib/domain";

export default async function TournamentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params; const supabase = await createSupabaseServerClient(); const { data: { user } } = await supabase.auth.getUser(); if (!user) redirect(`/login?next=/dashboard/tournaments/${id}`);
  const data = await loadAppState(); const tournament = data.tournaments.find(item => item.id === id); if (!tournament) notFound(); const rounds = childRounds(data.tournaments, id); const openRound = rounds.find(round => lane(round.status) === "live");
  return <main className="shell"><header className="topbar"><a className="brand" href="/dashboard">FRAG <span>DRAFT V</span></a><form action="/auth/signout" method="post"><button className="button">Sign out</button></form></header><section className="hero"><div className="kicker">Tournament hub</div><h1>{tournament.name}</h1><p>{tournament.players?.length||0} players in the master pool. Choose a child round below.</p></section><section className="lane"><h2>Tournament rounds</h2><div className="cards">{rounds.map(round=><article className={`card ${lane(round.status)}`} key={round.id}><div><span className="pill">{round.status.toUpperCase()}</span><h3>{round.name}</h3><small>{round.players?.length||0} players</small></div>{lane(round.status)==="live"?<a className="button" href={`/dashboard/tournaments/${round.id}/team`}>Create team</a>:<span>View results</span>}</article>)}</div>{rounds.length===0&&<p>No child rounds have been created yet.</p>}{openRound&&<p className="success">{openRound.name} is accepting squads now.</p>}</section></main>;
}

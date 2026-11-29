import { redirect, notFound } from "next/navigation";
import { createSupabaseServerClient } from "../../../../../lib/supabase-server";
import { loadAppState } from "../../../../../lib/data";
import TeamBuilder from "../../../../../components/team-builder";
import { lane } from "../../../../../lib/domain";

export default async function TeamPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params; const supabase = await createSupabaseServerClient(); const { data: { user } } = await supabase.auth.getUser(); if (!user) redirect(`/login?next=/dashboard/tournaments/${id}/team`);
  const data = await loadAppState(); const tournament = data.tournaments.find(item => item.id === id); if (!tournament) notFound(); if (lane(tournament.status) !== "live") redirect(`/dashboard/tournaments/${id}`);
  return <main className="shell"><header className="topbar"><a className="brand" href="/dashboard">FRAG <span>DRAFT V</span></a></header><section className="hero"><div className="kicker">Team builder</div><h1>{tournament.name}</h1><p>Choose five players, then assign your Captain and Vice-Captain.</p></section><TeamBuilder tournamentId={id} players={tournament.players || []} /></main>;
}

const demoTournaments = [
  { name: "The Gauntlet", master: "PUBG Mobile Global Championship 2026", status: "LIVE", players: 50, squads: 3 },
  { name: "Last Chance Day 1", master: "CEGC 2026", status: "UPCOMING", players: 58, squads: 0 },
  { name: "Group Stage 1", master: "CEGC 2026", status: "COMPLETED", players: 50, squads: 0 },
];

export default function Home() {
  const live = demoTournaments.filter((t) => t.status === "LIVE");
  const upcoming = demoTournaments.filter((t) => t.status === "UPCOMING");
  const completed = demoTournaments.filter((t) => t.status === "COMPLETED");
  return <main className="shell"><header className="topbar"><div className="brand">FRAG <span>DRAFT V</span></div><button className="button">Sign in</button></header><section className="hero"><div className="kicker">Frag Draft V · Community arena</div><h1>Pick your five.<br /><span>Beat the board.</span></h1><p>Build a fantasy squad from real BGMI players, enter live rounds, and track every elimination on the tournament leaderboard.</p></section><Lane title="Live ongoing tournaments" items={live} /><Lane title="Upcoming tournaments" items={upcoming} /><Lane title="Closed and completed tournaments" items={completed} /></main>;
}

function Lane({ title, items }: { title: string; items: typeof demoTournaments }) {
  return <section className="lane"><h2>{title}</h2><p>{items.length ? "Choose a round to view its player pool and leaderboard." : "No tournaments in this lane yet."}</p><div className="cards">{items.map((item) => <article className={`card ${item.status.toLowerCase()}`} key={item.name}><div><span className="pill">{item.status}</span><h3>{item.name}</h3><small>{item.master} · {item.players} players · {item.squads} squads</small></div><button className="button">{item.status === "LIVE" ? "Create team" : "View tournament"}</button></article>)}</div></section>;
}

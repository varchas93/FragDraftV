export type Player = { id?: string; player: string; esports_team?: string; overall_elims?: number; elims?: number; points?: number };
export type Tournament = { id: string; name: string; status: string; is_master?: boolean; master_id?: string | null; players?: Player[]; stats?: any[]; stats_imports?: any[]; round_ids?: string[]; stats_imported?: boolean; include_assist_points?: boolean; include_contribution_points?: boolean };
export type AppState = { tournaments: Tournament[]; teams?: FantasyTeam[] };
export type FantasyTeam = { id: string; tournament_id: string; team_name: string; owner?: string; players: string[]; captain: string; vice_captain: string };

export function lane(status: string) { if (status === "open") return "live"; if (["completed", "closed", "locked"].includes(status)) return "completed"; return "upcoming"; }
export function childRounds(tournaments: Tournament[], masterId: string) { return tournaments.filter(item => item.master_id === masterId); }

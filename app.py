import io
import importlib
import os
import re
import uuid
import base64
from html import escape
from functools import lru_cache
from pathlib import Path

import pandas as pd
import streamlit as st

import backend
from player_pool import (
    POINTS_PER_ELIMINATION,
    TOURNAMENT_IMPORT_PARTS,
    TOURNAMENT_IMPORT_RANGES,
    available_periods,
    available_teams,
    build_player_pool,
    load_source_rows,
    overall_elimination_totals,
    rank_pool_by_overall,
    tournament_import_batches,
    tournament_match_coverage,
    tournament_stats,
    validate_tournament_teams,
)
from scoring import calculate_leaderboard, team_player_breakdown, validate_stats
import store as store_module

if not all(
    hasattr(store_module, name)
    for name in ("joined_team_frame", "create_team_entry", "bootstrap_remote_from_local_data")
):
    store_module = importlib.reload(store_module)

delete_tournament = store_module.delete_tournament
create_team_entry = store_module.create_team_entry
bootstrap_remote_from_local_data = store_module.bootstrap_remote_from_local_data
joined_team_frame = store_module.joined_team_frame
load_store = store_module.load_store
remove_pool_team = store_module.remove_pool_team
save_store = store_module.save_store
team_frame = store_module.team_frame
tournament = store_module.tournament
utc_now = store_module.utc_now


ADMIN_PIN = os.getenv("BGMI_ADMIN_PIN", "admin123")
st.set_page_config(page_title="Frag Draft V", page_icon="F", layout="wide")


def pick_tournament(data: dict, label: str, open_only: bool = False) -> dict | None:
    options = [item for item in data["tournaments"] if not open_only or item["status"] == "open"]
    if not options:
        st.info("No matching tournaments are available.")
        return None
    ids = [item["id"] for item in options]
    selected = st.selectbox(label, ids, format_func=lambda item_id: tournament(data, item_id)["name"])
    return tournament(data, selected)


def open_tournament(event_id: str) -> None:
    st.session_state["selected_tournament_id"] = event_id
    st.session_state["nav_page"] = "Tournament hub"


def start_team_creation(event_id: str) -> None:
    st.session_state["create_tournament_id"] = event_id
    st.session_state["create_event"] = event_id
    st.session_state["nav_page"] = "Create team"


@lru_cache(maxsize=16)
def calculate_event_scores(teams_json: str, stats_json: str, include_assist_points: bool = False, include_contribution_points: bool = True):
    teams = pd.read_json(io.StringIO(teams_json), orient="records")
    stats = pd.read_json(io.StringIO(stats_json), orient="records")
    return calculate_leaderboard(teams, stats, include_assist_points, include_contribution_points)


def leaderboard(data: dict, event: dict):
    teams = team_frame(data, event["id"])
    stats = tournament_stats(event)
    if teams.empty or not stats:
        return None
    teams_json = teams.to_json(orient="records", date_format="iso")
    stats_json = pd.DataFrame(stats).to_json(orient="records", date_format="iso")
    board, points, warnings = calculate_event_scores(teams_json, stats_json, bool(event.get("include_assist_points", False)), bool(event.get("include_contribution_points", True)))
    board = board.copy()
    return board, points, warnings


def import_progress(event: dict) -> tuple[int, list[str]]:
    coverage = tournament_match_coverage(event)
    missing = [f"Match {number}" for number in range(1, 7) if number not in coverage]
    return len(coverage), missing


def render_leaderboard_cards(data: dict, event: dict, board: pd.DataFrame, player_points: pd.DataFrame) -> None:
    entries_by_id = {
        str(entry["id"]): entry
        for entry in data.get("teams", [])
        if entry.get("tournament_id") == event.get("id")
    }
    players_by_id = {player_identity(player): player for player in event.get("players", [])}
    for _, row in board.iterrows():
        entry = entries_by_id.get(str(row.get("entry_id", "")))
        if entry is None:
            continue
        player_cards = []
        for player in team_player_breakdown(entry, player_points, players_by_id):
            role_class = player["role"].lower()
            multiplier = f"{player['multiplier']:g}x"
            player_cards.append(
                f"<div class='leaderboard-player-card'>"
                f"<div class='leaderboard-player-top'><strong>{escape(player['player'])}</strong>"
                f"<span class='player-role {role_class}'>{escape(player['role'])}</span></div>"
                f"<div class='leaderboard-player-total'>{player['fantasy_points']:g}<small> pts</small></div>"
                f"<div class='leaderboard-player-bonus'>Contribution bonus +{player['contribution_points']} pts</div>"
                f"<div class='leaderboard-player-detail'>{player['elims']} elims · {player['elimination_points']:g} elim pts + {player['contribution_points']} bonus × {multiplier}</div>"
                f"</div>"
            )
        owner = escape(str(row.get("owner", "")))
        team_name = escape(str(row["team_name"]))
        rank = int(row["rank"])
        total_points = float(row["total_points"])
        total_elims = int(row["total_elims"])
        st.markdown(
            f"<section class='leaderboard-team-card'>"
            f"<header class='leaderboard-team-header'><div class='leaderboard-team-identity'>"
            f"<span class='leaderboard-rank'>#{rank}</span><div><h3>{team_name}</h3><p>Managed by {owner}</p></div>"
            f"</div><div class='leaderboard-team-score'><strong>{total_points:g}</strong><span>POINTS</span>"
            f"<small>{total_elims} eliminations</small></div></header>"
            f"<div class='leaderboard-player-grid'>{''.join(player_cards)}</div></section>",
            unsafe_allow_html=True,
        )


def team_errors(name: str, players: list[str], captain: str | None, vice: str | None) -> list[str]:
    errors = []
    if not 3 <= len(name.strip()) <= 30:
        errors.append("Team name must contain 3 to 30 characters.")
    if len(players) != 5:
        errors.append("Select exactly five players.")
    if captain not in players or vice not in players:
        errors.append("Choose Captain and Vice-Captain from your five players.")
    elif captain == vice:
        errors.append("Captain and Vice-Captain must be different players.")
    return errors


def player_identity(player: dict) -> str:
    return str(player.get("id") or player.get("player_id") or player["player"])


def ranked_player_pool(data: dict, event: dict) -> list[dict]:
    return rank_pool_by_overall(
        event.get("players", []),
        overall_elimination_totals(load_source_rows(), data.get("tournaments", [])),
    )


def player_option_label(player: dict) -> str:
    team_name = player.get("esports_team", "")
    return f"#{player['rank']} {player['player']} - {team_name} - Overall {player['overall_elims']} elims ({player['points']} pts)"


def tournament_lane(event: dict) -> str:
    status = str(event.get("status", "open")).casefold()
    if status == "open":
        return "live"
    if status in {"completed", "locked", "closed"}:
        return "completed"
    return "upcoming"


def tournament_status_label(event: dict) -> str:
    return {"live": "Live", "completed": "Completed", "upcoming": "Upcoming"}[tournament_lane(event)]


def display_tournament_lane(data: dict, event: dict) -> str:
    if event.get("is_master"):
        child_lanes = [tournament_lane(child) for child in master_rounds(data, event["id"])]
        if "live" in child_lanes:
            return "live"
        if "upcoming" in child_lanes:
            return "upcoming"
    return tournament_lane(event)


def master_rounds(data: dict, master_id: str) -> list[dict]:
    return [event for event in data.get("tournaments", []) if event.get("master_id") == master_id]


def load_round_csv(path: Path) -> tuple[list[dict], list[dict]]:
    frame = pd.read_csv(path)
    players = []
    stats = []
    for _, row in frame.iterrows():
        name = str(row.get("player", "")).strip()
        esports_team = str(row.get("esports_team", "")).strip()
        if not name or name.casefold() == "nan":
            continue
        player_id = f"{esports_team}::{name}" if esports_team else name
        elims = int(float(row.get("elims", 0) or 0))
        contribution = row.get("contribution", 0)
        players.append({"id": player_id, "player": name, "esports_team": esports_team, "period": "CEGC 2026", "rank": 0, "matches_played": int(float(row.get("MP", 0) or 0)), "elims": elims, "points": elims * POINTS_PER_ELIMINATION, "avg_elims": float(row.get("Avg", 0) or 0), "max_elims": int(float(row.get("Max Elims", 0) or 0))})
        stats.append({"player": name, "player_id": player_id, "esports_team": esports_team, "elims": elims, "contribution": contribution, "assists": int(float(row.get("assists", 0) or 0))})
    return players, stats


def create_cegc_master(data: dict) -> tuple[bool, str]:
    master_name = "CEGC 2026 - Chennai Esports Global Championship 2026"
    if any(event.get("name") == master_name for event in data.get("tournaments", [])):
        return False, "The CEGC 2026 master tournament already exists."
    import_dir = Path(__file__).parent / "cegc_import"
    rounds = [("Group Stage 1", "Group_Stage_1.csv"), ("Group Stage 2", "Group_Stage_2.csv"), ("Upper Bracket", "Upper_Bracket.csv"), ("Lower Bracket", "Lower_Bracket.csv")]
    master_id = "cegc-2026-" + uuid.uuid4().hex[:8]
    master = {"id": master_id, "name": master_name, "status": "completed", "is_master": True, "players": [], "stats": [], "stats_imported": True, "round_ids": []}
    combined_players = {}
    combined_stats = {}
    for round_name, filename in rounds:
        players, stats = load_round_csv(import_dir / filename)
        round_id = re.sub("[^a-z0-9]+", "-", round_name.lower()).strip("-") + "-" + uuid.uuid4().hex[:6]
        event = {"id": round_id, "name": round_name, "status": "completed", "master_id": master_id, "round_name": round_name, "period": "CEGC 2026", "players": players, "stats": stats, "stats_imported": True, "stats_imports": []}
        data["tournaments"].append(event)
        master["round_ids"].append(round_id)
        for player in players:
            combined_players[player["id"]] = player
        for stat in stats:
            key = stat["player_id"]
            if key not in combined_stats:
                combined_stats[key] = dict(stat)
                combined_stats[key]["elims"] = 0
            combined_stats[key]["elims"] += int(stat.get("elims", 0) or 0)
    master["players"] = list(combined_players.values())
    master["stats"] = list(combined_stats.values())
    for rank, player in enumerate(sorted(master["players"], key=lambda item: (-combined_stats.get(item["id"], {}).get("elims", 0), item["player"].casefold())), start=1):
        player["rank"] = rank
        player["elims"] = combined_stats.get(player["id"], {}).get("elims", 0)
        player["points"] = player["elims"] * POINTS_PER_ELIMINATION
    data["tournaments"].insert(0, master)
    return True, f"Created the CEGC master tournament with {len(rounds)} closed rounds and {len(master['players'])} players."


def create_pmgc_master(data: dict) -> tuple[bool, str]:
    master_name = "PUBG Mobile Global Championship 2026"
    if any(event.get("name") == master_name for event in data.get("tournaments", [])):
        return False, "The PMGC 2026 master tournament already exists."
    players, stats = load_round_csv(Path(__file__).parent / "pmgc_import" / "The_Gauntlet.csv")
    master_id = "pmgc-2026-" + uuid.uuid4().hex[:8]
    round_id = "the-gauntlet-" + uuid.uuid4().hex[:6]
    child = {"id": round_id, "name": "The Gauntlet", "status": "open", "master_id": master_id, "round_name": "The Gauntlet", "period": "PMGC 2026", "players": players, "stats": stats, "stats_imported": True, "include_assist_points": True, "include_contribution_points": True}
    master = {"id": master_id, "name": master_name, "status": "open", "is_master": True, "players": players, "stats": stats, "stats_imported": True, "round_ids": [round_id], "include_assist_points": True, "include_contribution_points": True}
    data["tournaments"].extend([master, child])
    return True, f"Created PMGC 2026 with The Gauntlet and {len(players)} players. Assist scoring is enabled at 0.5 points per assist."


def build_master_player_pool(master: dict, selected_teams: list[str]) -> list[dict]:
    selected = {str(team).casefold() for team in selected_teams}
    pool = [dict(player) for player in master.get("players", []) if str(player.get("esports_team", "")).casefold() in selected]
    pool.sort(key=lambda item: (-int(item.get("elims", 0) or 0), str(item.get("player", "")).casefold()))
    for rank, player in enumerate(pool, start=1):
        player["rank"] = rank
        player["overall_elims"] = int(player.get("elims", 0) or 0)
        player["points"] = player["overall_elims"] * POINTS_PER_ELIMINATION
    return pool


def tournament_logo_data(event: dict) -> str:
    event_name = str(event.get("name", ""))
    master_name = str(event.get("master_name", ""))
    is_pmgc = "PUBG Mobile Global Championship" in event_name or "PUBG Mobile Global Championship" in master_name or str(event.get("master_id", "")).startswith("pmgc-2026")
    is_cegc = "CEGC 2026" in event_name or "CEGC 2026" in master_name or str(event.get("master_id", "")).startswith("cegc-2026")
    if is_pmgc or is_cegc:
        logo_name = "pmgc-logo.png" if is_pmgc else "cegc-logo.png"
        logo = Path(__file__).parent / logo_name
        if logo.exists():
            return base64.b64encode(logo.read_bytes()).decode("ascii")
    return ""


def show_tournaments(data: dict):
    lanes = {
        "live": [event for event in data["tournaments"] if (event.get("is_master") or not event.get("master_id")) and display_tournament_lane(data, event) == "live"],
        "completed": [event for event in data["tournaments"] if (event.get("is_master") or not event.get("master_id")) and display_tournament_lane(data, event) == "completed"],
        "upcoming": [event for event in data["tournaments"] if (event.get("is_master") or not event.get("master_id")) and display_tournament_lane(data, event) == "upcoming"],
    }
    open_events = lanes["live"]
    total_entries = len(data["teams"])
    st.markdown(
        "<div class='dashboard-kicker'>FRAG DRAFT V · COMMUNITY ARENA</div>"
        "<h1 class='dashboard-title'>Pick your five.<br><span>Beat the board.</span></h1>"
        "<p class='dashboard-subtitle'>Build a fantasy squad from real BGMI players, lock your lineup, and track every elimination on the tournament leaderboard.</p>",
        unsafe_allow_html=True,
    )
    metric_one, metric_two, metric_three = st.columns(3)
    metric_one.metric("Live tournaments", len(open_events))
    metric_two.metric("Your squads", len(_current_user_entries(data)))
    metric_three.metric("Total squads", total_entries)
    lane_meta = [("live", "Live ongoing tournaments", "Pick a squad and enter before the admin locks entries."), ("completed", "Closed and completed tournaments", "Review results and see how the leaderboard finished."), ("upcoming", "Upcoming tournaments", "Events being prepared by the admin. Entries open when they go live.")]
    for lane, heading, description in lane_meta:
        st.markdown(f"<div class='tournament-lane tournament-lane-{lane}'>", unsafe_allow_html=True)
        st.markdown(f"<div class='section-eyebrow'>{escape(heading.upper())}</div>", unsafe_allow_html=True)
        st.caption(description)
        if not lanes[lane]:
            st.markdown("<div class='empty-lane'>No tournaments in this lane yet.</div>", unsafe_allow_html=True)
        for event in lanes[lane]:
            count = sum(item["tournament_id"] == event["id"] for item in data["teams"])
            cta = "Build a team" if lane == "live" else "View tournament"
            logo_data = tournament_logo_data(event)
            logo_html = f'<img class="tournament-icon" src="data:image/png;base64,{logo_data}" alt="CEGC logo">' if logo_data else ""
            st.markdown(f"""
            <div class="tournament-card tournament-card-{lane}">
              <div class="tournament-card-copy">{logo_html}<div><span class="event-chip">{escape({'live': 'Live', 'completed': 'Completed', 'upcoming': 'Upcoming'}[lane].upper())}</span><h3>{escape(event['name'])}</h3>
              <p>{len(event['players'])} eligible players · {len(event.get('selected_teams', []))} esports teams · {count} squads</p></div>
              </div>
              <div class="event-status {lane}">{escape(lane.upper())}</div>
            </div>""", unsafe_allow_html=True)
            if event.get("is_master"):
                rounds = master_rounds(data, event["id"])
                st.caption("Rounds: " + " · ".join(round_item["name"] for round_item in rounds))
            st.button(cta, key=f"open-{event['id']}", on_click=open_tournament, args=(event["id"],), type="primary" if lane == "live" else "secondary")
        st.markdown("</div>", unsafe_allow_html=True)


def _current_user_entries(data: dict) -> list[dict]:
    user = backend.current_user() if backend.is_configured() else None
    if user:
        return [entry for entry in data["teams"] if str(entry.get("user_id")) == str(user.id)]
    name = st.session_state.get("user_name", "").strip().casefold()
    return [entry for entry in data["teams"] if str(entry.get("owner", "")).casefold() == name] if name else []


def show_tournament_hub(data: dict):
    event_id = st.session_state.get("selected_tournament_id")
    if not event_id or not any(item["id"] == event_id for item in data["tournaments"]):
        st.info("Open a tournament from the Tournaments screen first.")
        return
    event = tournament(data, event_id)
    st.header(event["name"])
    if event.get("is_master"):
        rounds = master_rounds(data, event["id"])
        st.subheader("Tournament rounds")
        st.caption("Choose a round below to create a squad or view that round’s leaderboard.")
        if not rounds:
            st.info("The admin has not created any rounds yet.")
        rounds = sorted(rounds, key=lambda item: (0 if item.get("status") == "open" else 1, item.get("name", "").casefold()))
        for round_event in rounds:
            round_left, round_mid, round_right = st.columns([2.4, 1, 1])
            round_class = "round-row-open" if round_event.get("status") == "open" else "round-row-completed"
            round_logo = tournament_logo_data(round_event)
            round_icon = f'<img class="round-icon" src="data:image/png;base64,{round_logo}" alt="CEGC logo">' if round_logo else ""
            round_left.markdown(f"<div class='{round_class}'>{round_icon}<span><strong>{escape(round_event['name'])}</strong><br><span>{len(round_event.get('players', []))} players · {escape(round_event['status'].title())}</span></span></div>", unsafe_allow_html=True)
            round_mid.caption(f"{sum(item['tournament_id'] == round_event['id'] for item in data['teams'])} squads")
            if round_event.get("status") == "open":
                round_right.button("Create team", key=f"master-round-create-{round_event['id']}", on_click=start_team_creation, args=(round_event['id'],), type="primary")
            else:
                round_right.button("View round", key=f"master-round-view-{round_event['id']}", on_click=open_tournament, args=(round_event['id'],))
        st.divider()
    left, middle, right = st.columns(3)
    left.metric("Status", event["status"].title())
    middle.metric("Player pool", len(event["players"]))
    right.metric("Teams entered", sum(item["tournament_id"] == event["id"] for item in data["teams"]))
    if event["status"] == "open" and not event.get("is_master"):
        st.button("Create team and join tournament", type="primary", on_click=start_team_creation, args=(event["id"],))
    else:
        st.info("This tournament is locked. You can still view its rankings below.")
    st.subheader("Tournament leaderboard")
    result = leaderboard(data, event)
    if result is None:
        if not event.get("stats_imported"):
            st.info("Tournament results will appear after the admin imports the Match 1 kills list.")
        else:
            st.info("No fantasy teams have joined this tournament yet.")
        return
    board, player_points, warnings = result
    received_parts, missing_parts = import_progress(event)
    if missing_parts:
        st.warning(f"Provisional leaderboard: {received_parts}/6 matches covered. Waiting for {', '.join(missing_parts)}.")
    render_leaderboard_cards(data, event, board, player_points)
    for warning in warnings:
        st.warning(warning)


def show_create_team(data: dict):
    st.markdown("<div class='section-eyebrow'>TEAM BUILDER · STEP 1 OF 3</div>", unsafe_allow_html=True)
    st.header("Build your squad")
    st.caption("Choose five players, assign your Captain and Vice-Captain, then lock the lineup before entries close.")
    user = st.session_state.get("user_name", "").strip()
    if not user:
        st.warning("Enter your display name in the sidebar first.")
        return
    open_events = [item for item in data["tournaments"] if item["status"] == "open"]
    if not open_events:
        st.info("No matching tournaments are available.")
        return
    preferred = st.session_state.get("create_tournament_id")
    ids = [item["id"] for item in open_events]
    index = ids.index(preferred) if preferred in ids else 0
    event_id = st.selectbox("Open tournament", ids, index=index, key="create_event", format_func=lambda item_id: tournament(data, item_id)["name"])
    event = tournament(data, event_id)
    pool = ranked_player_pool(data, event)
    pool_by_id = {player["id"]: player for player in pool}
    player_ids = list(pool_by_id)
    stat_one, stat_two, stat_three = st.columns(3)
    stat_one.metric("Tournament", event["status"].title())
    stat_two.metric("Player pool", len(pool))
    stat_three.metric("Scoring", f"{POINTS_PER_ELIMINATION} pts / elim")
    st.caption("Suggestions are ranked using Overall eliminations. Scoring uses only the selected tournament’s imports.")
    name = st.text_input("1 · Name your squad", max_chars=30, placeholder="Example: Green Wall")
    selected = st.multiselect("Select exactly five players", player_ids, format_func=lambda identity: player_option_label(pool_by_id[identity]), max_selections=5)
    st.progress(len(selected) / 5, text=f"{len(selected)} of 5 players selected")
    render_indoor_arena(selected, pool)
    st.markdown("<div class='section-eyebrow'>2 · ASSIGN YOUR MULTIPLIERS</div>", unsafe_allow_html=True)
    captain = st.selectbox("Captain · 2x points", selected, index=None, placeholder="Choose your Captain", format_func=lambda identity: f"{pool_by_id[identity]['player']} · {pool_by_id[identity].get('esports_team_name', pool_by_id[identity].get('esports_team', ''))}")
    vice = st.selectbox("Vice-Captain · 1.5x points", selected, index=None, placeholder="Choose your Vice-Captain", format_func=lambda identity: f"{pool_by_id[identity]['player']} · {pool_by_id[identity].get('esports_team_name', pool_by_id[identity].get('esports_team', ''))}")
    with st.expander("Browse ranked player pool", expanded=not selected):
        player_cards = pd.DataFrame([{"Rank": player["rank"], "Player": player["player"], "Esports team": player.get("esports_team", ""), "Matches": player.get("matches_played", ""), "Overall eliminations": player["overall_elims"], "Suggestion points": player["points"]} for player in pool])
        player_cards["Selection"] = ["Selected" if player["id"] in selected else "Available" for player in pool]
        st.dataframe(player_cards, hide_index=True, use_container_width=True)
    st.markdown("<div class='section-eyebrow'>3 · LOCK IT IN</div>", unsafe_allow_html=True)
    if st.button("Lock squad and join tournament", type="primary"):
        errors = team_errors(name, selected, captain, vice)
        if errors:
            for error in errors:
                st.error(error)
            return
        create_team_entry(data, {"id": str(uuid.uuid4()), "tournament_id": event["id"], "owner": user, "team_name": name.strip(), "players": selected, "captain": captain, "vice_captain": vice, "created_at": utc_now()})
        st.success(f"{name.strip()} joined {event['name']}.")


def render_indoor_arena(selected: list[str], pool: list[dict]) -> None:
    slots = selected + [None] * (5 - len(selected))
    positions = ["front", "left", "center", "right", "rear"]
    team_by_player = {player_identity(item): item for item in pool}
    cards = []
    for slot_number, (position, player) in enumerate(zip(positions, slots), start=1):
        state = "filled" if player else "empty"
        player_item = team_by_player.get(player) if player else None
        player_name = escape(player_item["player"]) if player_item else f"Player {slot_number}"
        team_name = escape(player_item.get("esports_team", "")) if player_item else "Select a player above"
        cards.append(
            f'<div class="arena-player {position} {state}">'
            f'<span class="person-icon" aria-hidden="true"></span>'
            f'<span class="slot-name">{player_name}</span>'
            f'<span class="slot-meta">{team_name or "Player selected"}</span>'
            "</div>"
        )
    st.markdown(f"""
      <div class="arena-wrap">
        <div class="arena-label"><div><strong>YOUR SQUAD</strong><small>Indoor battleground · five-player lineup</small></div><span>{len(selected)}/5 SELECTED</span></div>
        <div class="arena-floor">{''.join(cards)}</div>
      </div>""", unsafe_allow_html=True)


def show_my_teams(data: dict):
    st.markdown("<div class='section-eyebrow'>YOUR DASHBOARD</div>", unsafe_allow_html=True)
    st.header("My squads")
    user = st.session_state.get("user_name", "").strip()
    mine = _current_user_entries(data)
    if not user:
        st.warning("Enter your display name in the sidebar first.")
    elif not mine:
        st.info("You have not created a team yet.")
    for item in mine:
        event = tournament(data, item["tournament_id"])
        with st.container(border=True):
            st.subheader(item["team_name"])
            st.caption(f"{event['name']} · {event['status'].title()}")
            captain, vice = st.columns(2)
            captain.metric("Captain", item["captain"])
            vice.metric("Vice-Captain", item["vice_captain"])
            pool_by_id = {player_identity(player): player for player in event.get("players", [])}
            labels = [f"{pool_by_id[player]['player']} ({pool_by_id[player].get('esports_team', '')})" if player in pool_by_id else player for player in item["players"]]
            st.write(" · ".join(labels))


def show_leaderboard(data: dict):
    st.header("Leaderboard")
    event = pick_tournament(data, "Tournament")
    if not event:
        return
    result = leaderboard(data, event)
    if result is None:
        if not event.get("stats_imported"):
            st.info("Import this tournament’s kills list to calculate its leaderboard.")
        else:
            st.info("No teams have joined yet.")
        return
    board, player_points, warnings = result
    received_parts, missing_parts = import_progress(event)
    if missing_parts:
        st.warning(f"Provisional leaderboard: {received_parts}/6 matches covered. Waiting for {', '.join(missing_parts)}.")
    top_three = board.head(3)
    if not top_three.empty:
        podium = st.columns(3)
        for column, (_, entry) in zip(podium, top_three.iterrows()):
            column.metric(f"#{entry['rank']} {entry['team_name']}", f"{entry['total_points']:.1f} pts")
        st.caption("Eliminations score 10 points each. Contribution adds a tiered bonus at 3+ eliminations; Captain scores 2× and Vice-Captain 1.5×.")
    render_leaderboard_cards(data, event, board, player_points)
    for warning in warnings:
        st.warning(warning)


def parse_players(value: str):
    rows, errors = [], []
    for number, line in enumerate(value.splitlines(), start=1):
        if not line.strip():
            continue
        parts = [part.strip() for part in line.split(",", 1)]
        if len(parts) != 2 or not all(parts):
            errors.append(f"Line {number}: enter Player Name,Esports Team.")
        else:
            rows.append({"player": parts[0], "esports_team": parts[1]})
    return rows, errors or (["Add at least one player."] if not rows else [])


def show_admin(data: dict):
    st.header("Admin")
    if backend.is_configured():
        if not backend.is_admin():
            st.error("This account is not an administrator.")
            return
        if not data["tournaments"]:
            st.info("This shared database is empty. Import the existing local demo once, or create a new tournament below.")
            if st.button("Import existing local demo data", type="primary"):
                try:
                    bootstrap_remote_from_local_data()
                    st.success("Existing tournaments and sample teams were imported.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Import failed: {exc}")
        st.caption("You are signed in with an administrator account.")
    elif not st.session_state.get("admin"):
        pin = st.text_input("Admin PIN", type="password")
        if st.button("Unlock admin"):
            if pin == ADMIN_PIN:
                st.session_state["admin"] = True
                st.rerun()
            st.error("Incorrect PIN.")
        st.caption("Local demo PIN: `admin123`. Set `BGMI_ADMIN_PIN` before deployment.")
        return
    status_tab, create, entries, pool, delete, stats = st.tabs(["Tournament status", "Create tournament", "Joined teams", "Manage pool", "Delete tournament", "Upload eliminations"])
    with status_tab:
        st.subheader("Arrange tournaments on the home screen")
        st.caption("Move an event between Live, Completed, and Upcoming. Live tournaments accept new squads; the other lanes are view-only.")
        if not data["tournaments"]:
            st.info("Create a tournament first.")
        else:
            event_ids = [event["id"] for event in data["tournaments"]]
            selected_id = st.selectbox("Tournament", event_ids, format_func=lambda event_id: tournament(data, event_id)["name"], key="status-event")
            selected_event = tournament(data, selected_id)
            status_options = ["live", "upcoming", "completed"]
            current_lane = tournament_lane(selected_event)
            new_lane = st.selectbox("Home screen lane", status_options, index=status_options.index(current_lane), format_func=lambda value: {"live": "Live ongoing", "upcoming": "Upcoming", "completed": "Closed and completed"}[value], key="status-lane")
            st.info(f"Current lane: {tournament_status_label(selected_event)}")
            if st.button("Save tournament placement", type="primary"):
                selected_event["status"] = {"live": "open", "upcoming": "upcoming", "completed": "completed"}[new_lane]
                save_store(data)
                st.success(f"{selected_event['name']} moved to {tournament_status_label(selected_event)}.")
                st.rerun()
    with create:
        st.subheader("Create a master tournament from prepared rounds")
        st.caption("This imports the four normalized CEGC round files, marks every round closed, and keeps their player history under one master tournament.")
        if st.button("Create CEGC 2026 master and rounds", type="primary"):
            try:
                created, message = create_cegc_master(data)
                if created:
                    save_store(data)
                    calculate_event_scores.cache_clear()
                    st.success(message)
                    st.rerun()
                else:
                    st.warning(message)
            except Exception as exc:
                st.error(f"CEGC import failed: {exc}")
        if st.button("Create PMGC 2026 master and The Gauntlet"):
            try:
                created, message = create_pmgc_master(data)
                if created:
                    save_store(data)
                    st.success(message)
                    st.rerun()
                else:
                    st.warning(message)
            except Exception as exc:
                st.error(f"PMGC import failed: {exc}")
        st.divider()
        name = st.text_input("Tournament name")
        masters = [event for event in data["tournaments"] if event.get("is_master")]
        master_ids = ["standalone"] + [event["id"] for event in masters]
        parent_id = st.selectbox("Parent master tournament", master_ids, format_func=lambda item_id: "Standalone tournament" if item_id == "standalone" else tournament(data, item_id)["name"], help="Choose a master to inherit only its esports teams and player pool.")
        parent = None if parent_id == "standalone" else tournament(data, parent_id)
        include_assist_points = st.checkbox("Include assist points (0.5 points per assist)", value=bool(parent and parent.get("include_assist_points", False)))
        include_contribution_points = st.checkbox("Include contribution points", value=True)
        source_rows = load_source_rows()
        periods = available_periods(source_rows)
        period = "CEGC 2026" if parent else st.selectbox("Player pool source period", periods, help="Choose which period supplies eligible players. Suggestions are ranked by Overall eliminations.")
        source_teams = sorted({str(player.get("esports_team", "")) for player in parent.get("players", []) if str(player.get("esports_team", "")).strip()}) if parent else available_teams(source_rows, period)
        team_sizes = {team: (sum(1 for player in parent.get("players", []) if str(player.get("esports_team", "")) == team) if parent else sum(1 for row in source_rows if row["period"] == period and row["esports_team"] == team)) for team in source_teams}
        selected_teams = st.multiselect(
            "Select esports teams from the selected pool",
            source_teams,
            max_selections=24,
            format_func=lambda team: f"{team} · {team_sizes[team]} players",
            help="Selecting a team automatically adds its players to the tournament pool.",
        )
        st.caption(f"{len(selected_teams)} teams selected. {('Teams and players are inherited from ' + parent['name'] + '.') if parent else 'Team names are matched to player tags from the source workbook.'}")
        if st.button("Create tournament"):
            errors = []
            if len(name.strip()) < 3:
                errors.append("Tournament name must contain at least 3 characters.")
            if parent:
                if not selected_teams:
                    errors.append("Select at least one esports team from the master tournament.")
            else:
                errors.extend(validate_tournament_teams(selected_teams, source_teams))
            if errors:
                for error in errors:
                    st.error(error)
            else:
                player_pool = build_master_player_pool(parent, selected_teams) if parent else build_player_pool(source_rows, period, selected_teams)
                if len(player_pool) < 5:
                    st.error("The selected teams do not have enough players in this period.")
                    return
                event_id = re.sub("[^a-z0-9]+", "-", name.lower()).strip("-") + "-" + uuid.uuid4().hex[:6]
                data["tournaments"].append({
                    "id": event_id,
                    "name": name.strip(),
                    "status": "open",
                    "period": period,
                    "master_id": parent_id if parent else None,
                    "include_assist_points": include_assist_points,
                    "include_contribution_points": include_contribution_points,
                    "selected_teams": selected_teams,
                    "players": player_pool,
                    "stats": [],
                    "stats_parts": {},
                    "stats_imported": False,
                })
                save_store(data)
                st.success(f"Tournament created with {len(selected_teams)} esports teams and {len(player_pool)} ranked players.")
    with entries:
        event = pick_tournament(data, "Tournament to review")
        if event:
            joined = [item for item in data["teams"] if item["tournament_id"] == event["id"]]
            owners = {item.get("owner", "") for item in joined}
            count_col, users_col = st.columns(2)
            count_col.metric("Teams joined", len(joined))
            users_col.metric("Users joined", len(owners))
            if not joined:
                st.info("No users have joined this tournament yet.")
            else:
                st.caption("One row per fantasy team. A user may have entered multiple teams.")
                st.dataframe(joined_team_frame(data, event), hide_index=True, use_container_width=True)
    with pool:
        event = pick_tournament(data, "Tournament to edit")
        if event:
            st.subheader("Add individual players")
            raw = st.text_area("Players, one per line", placeholder="Jonathan,Team A\nGoblin,Team A")
            if st.button("Add player pool"):
                additions, errors = parse_players(raw)
                if errors:
                    for error in errors:
                        st.error(error)
                else:
                    known = {player["player"].casefold() for player in event["players"]}
                    event["players"].extend(player for player in additions if player["player"].casefold() not in known)
                    save_store(data)
                    st.success("Player pool updated.")
            st.dataframe(pd.DataFrame(ranked_player_pool(data, event)), hide_index=True, use_container_width=True)
            st.divider()
            st.subheader("Remove an esports team from the pool")
            pool_teams = sorted({str(player.get("esports_team", "")).strip() for player in event.get("players", []) if str(player.get("esports_team", "")).strip()})
            if not pool_teams:
                st.info("This tournament pool has no esports-team labels to remove.")
            else:
                team_to_remove = st.selectbox("Esports team", pool_teams, key="admin_remove_pool_team")
                players_to_remove = [player for player in event["players"] if str(player.get("esports_team", "")).strip().casefold() == team_to_remove.casefold()]
                player_ids_to_remove = {player_identity(player) for player in players_to_remove}
                entries_using_players = [
                    item for item in data["teams"]
                    if item["tournament_id"] == event["id"] and player_ids_to_remove.intersection(map(str, item["players"]))
                ]
                if entries_using_players:
                    st.warning("This team cannot be removed while fantasy entries use its players: " + ", ".join(item["team_name"] for item in entries_using_players) + ".")
                else:
                    st.warning(f"This removes {len(players_to_remove)} players and their elimination stats from the pool.")
                    confirmation = st.text_input(f"Type {team_to_remove} to confirm", key="confirm_remove_pool_team")
                    if st.button("Remove team and players", type="primary", disabled=confirmation.strip().casefold() != team_to_remove.casefold()):
                        removed, blocked_entries = remove_pool_team(data, event["id"], team_to_remove)
                        if blocked_entries:
                            st.error("The team is used by fantasy entries: " + ", ".join(blocked_entries))
                        else:
                            save_store(data)
                            calculate_event_scores.cache_clear()
                            st.success(f"Removed {team_to_remove} and {removed} players from the tournament pool.")
                            st.rerun()
    with delete:
        st.subheader("Permanently delete a tournament")
        st.warning("Deleting a tournament also permanently deletes all fantasy entries in it.")
        if not data["tournaments"]:
            st.info("There are no tournaments to delete.")
        else:
            event_id = st.selectbox(
                "Tournament to delete",
                [event["id"] for event in data["tournaments"]],
                format_func=lambda item_id: tournament(data, item_id)["name"],
                key="admin_delete_event",
            )
            event = tournament(data, event_id)
            entry_count = sum(item["tournament_id"] == event_id for item in data["teams"])
            st.caption(f"{len(event.get('players', []))} pool players · {entry_count} fantasy entries")
            confirmation = st.text_input(f"Type {event['name']} to confirm", key="confirm_delete_tournament")
            if st.button("Delete tournament and entries", type="primary", disabled=confirmation.strip() != event["name"]):
                removed_entries = delete_tournament(data, event_id)
                save_store(data)
                calculate_event_scores.cache_clear()
                for key in ["selected_tournament_id", "create_tournament_id", "create_event"]:
                    if st.session_state.get(key) == event_id:
                        st.session_state.pop(key, None)
                if st.session_state.get("nav_page") == "Tournament hub":
                    st.session_state["nav_page"] = "Tournaments"
                st.success(f"Deleted {event['name']} and {removed_entries} fantasy entries.")
                st.rerun()
    with stats:
        event = pick_tournament(data, "Tournament to score")
        if event:
            if event.get("stats_imported") and event.get("stats") and not event.get("stats_parts") and "stats_imports" not in event:
                st.warning("This tournament has an older unsegmented import. Saving the first match range replaces those old stats.")
            upload_mode = st.radio(
                "Import matches",
                ["Choose a match range", "Use current 3-part schedule"],
                horizontal=True,
                key=f"import-mode-{event['id']}",
            )
            if upload_mode == "Choose a match range":
                start_column, end_column = st.columns(2)
                start_match = start_column.selectbox("First match", list(range(1, 7)), key=f"import-start-{event['id']}")
                end_options = list(range(start_match, 7))
                default_end = min(start_match + 1, 6)
                end_match = end_column.selectbox(
                    "Last match",
                    end_options,
                    index=end_options.index(default_end),
                    key=f"import-end-{event['id']}-{start_match}",
                )
            else:
                part_key = st.selectbox(
                    "Tournament upload part",
                    list(TOURNAMENT_IMPORT_PARTS),
                    format_func=lambda key: TOURNAMENT_IMPORT_PARTS[key],
                    key=f"import-part-{event['id']}",
                )
                start_match, end_match = TOURNAMENT_IMPORT_RANGES[part_key]
            range_label = f"Match {start_match}" if start_match == end_match else f"Matches {start_match}–{end_match}"
            range_id = f"matches-{start_match}-{end_match}"
            existing_batches = tournament_import_batches(event)
            received_parts, missing_parts = import_progress(event)
            st.caption(f"Tournament results: {received_parts}/6 matches covered. Re-uploading the same range replaces that import.")
            if missing_parts:
                st.info("Still expected: " + ", ".join(missing_parts) + ". The leaderboard remains provisional until all six matches are covered.")
            overlaps = [
                batch for batch in existing_batches
                if max(start_match, int(batch["start_match"])) <= min(end_match, int(batch["end_match"]))
                and (start_match, end_match) != (int(batch["start_match"]), int(batch["end_match"]))
            ]
            if overlaps:
                st.warning("This range overlaps an existing import. Remove the overlapping saved range below before importing it.")
            st.caption(f"Upload eliminations for {range_label} only. Required columns: player, elims. Optional: contribution (0–100% or ratio 0–1). At 3+ eliminations, each full 10% contribution adds 1 bonus point. Repeated player rows are summed.")
            upload = st.file_uploader(
                f"Upload {range_label} kills list",
                type="csv",
                key=f"stats-file-{event['id']}-{range_id}",
            )
            if upload:
                try:
                    frame = pd.read_csv(io.BytesIO(upload.getvalue()))
                    errors = validate_stats(frame)
                except Exception as error:
                    errors = [f"Could not read CSV: {error}"]
                    frame = pd.DataFrame()
                if not errors:
                    pool_players = event["players"]
                    by_name = {}
                    by_name_and_team = {}
                    by_id = {player_identity(player): player for player in pool_players}
                    for player in pool_players:
                        by_name.setdefault(player["player"].casefold(), []).append(player_identity(player))
                        by_name_and_team[(player["player"].casefold(), player.get("esports_team", "").casefold())] = player_identity(player)
                    mapped_ids = []
                    unknown = []
                    for _, row in frame.iterrows():
                        if "player_id" in frame and pd.notna(row.get("player_id")):
                            identity = str(row["player_id"])
                        elif "esports_team" in frame and pd.notna(row.get("esports_team")):
                            identity = by_name_and_team.get((str(row["player"]).casefold(), str(row["esports_team"]).casefold()), "")
                        else:
                            matches = by_name.get(str(row["player"]).casefold(), [])
                            identity = matches[0] if len(matches) == 1 else ""
                        if identity not in by_id:
                            unknown.append(str(row["player"]))
                        mapped_ids.append(identity)
                    if unknown:
                        errors.append("Unknown or ambiguous players: " + ", ".join(sorted(set(unknown))) + ". Include the player_id or esports_team column where needed.")
                    else:
                        frame["player_id"] = mapped_ids
                if errors:
                    for error in errors:
                        st.error(error)
                else:
                    st.caption(f"Preview: {len(frame)} stat rows · {frame['player'].nunique()} players")
                    st.dataframe(frame.head(8), hide_index=True, use_container_width=True)
                    if overlaps:
                        st.error("This upload was not saved because its match range overlaps another saved range.")
                    elif st.button(f"Save {range_label} and recalculate", type="primary"):
                        imported_rows = frame.to_dict("records")
                        batches = [
                            batch for batch in existing_batches
                            if (int(batch["start_match"]), int(batch["end_match"])) != (start_match, end_match)
                        ]
                        batches.append({
                            "id": range_id,
                            "start_match": start_match,
                            "end_match": end_match,
                            "rows": imported_rows,
                        })
                        event["stats_imports"] = sorted(batches, key=lambda batch: (int(batch["start_match"]), int(batch["end_match"])))
                        event.pop("stats_parts", None)
                        event["stats"] = tournament_stats(event)
                        event["stats_imported"] = bool(event["stats"])
                        save_store(data)
                        calculate_event_scores.cache_clear()
                        st.success(f"{range_label} saved. Tournament and Overall eliminations recalculated.")
            if existing_batches:
                with st.expander("Manage saved match-range imports"):
                    batch_labels = {
                        str(batch.get("id") or f"matches-{batch['start_match']}-{batch['end_match']}"): batch
                        for batch in existing_batches
                    }
                    batch_id = st.selectbox(
                        "Saved range to remove",
                        list(batch_labels),
                        format_func=lambda key: f"Matches {batch_labels[key]['start_match']}–{batch_labels[key]['end_match']} ({len(batch_labels[key].get('rows', []))} rows)",
                        key=f"remove-import-{event['id']}",
                    )
                    if st.button("Remove selected range", key=f"remove-import-button-{event['id']}"):
                        event["stats_imports"] = [batch for batch in existing_batches if str(batch.get("id") or f"matches-{batch['start_match']}-{batch['end_match']}") != batch_id]
                        event.pop("stats_parts", None)
                        event["stats"] = tournament_stats(event)
                        event["stats_imported"] = bool(event["stats"])
                        save_store(data)
                        calculate_event_scores.cache_clear()
                        st.success("Selected match-range import removed; totals recalculated.")
                        st.rerun()
            if event["status"] == "open" and st.button("Lock tournament"):
                event["status"] = "locked"
                save_store(data)
                st.success("Tournament locked.")


def show_authentication() -> None:
    logo_path = Path(__file__).parent / "frag-draft-v-helmet.png"
    logo_data = base64.b64encode(logo_path.read_bytes()).decode("ascii")
    st.markdown("""
    <style>
      .auth-shell { max-width:720px; margin:4vh auto 0; padding:0 1rem 3rem; }
      .auth-brand { display:flex; align-items:center; gap:14px; margin-bottom:26px; }
      .auth-logo { width:68px; height:68px; object-fit:contain; border-radius:18px; border:1px solid #b6ff0055; background:#121a0d; box-shadow:0 0 28px #b6ff0022; }
      .auth-brand-name { color:#f7f8f2; font-size:1.55rem; font-weight:800; letter-spacing:-.04em; text-transform:uppercase; }
      .auth-brand-name span { color:#b6ff00; }
      .auth-tagline { color:#b6ff00; font-size:.64rem; font-weight:800; letter-spacing:.18em; margin-top:2px; }
      .auth-card { padding:clamp(1.35rem,4vw,2.4rem); border:1px solid #b6ff0030; border-radius:24px; background:linear-gradient(145deg,#151d11e8,#0b0e0be8); box-shadow:0 18px 60px #0008; }
      .auth-card h1 { margin:0 0 .45rem; color:#f7f8f2; font-size:clamp(2rem,5vw,3.1rem); letter-spacing:-.055em; line-height:1; }
      .auth-card p { color:#aeb5a7; }
      .auth-card [data-testid="stTabs"] button { color:#aeb5a7; font-weight:700; }
      .auth-card [data-testid="stTabs"] button[aria-selected="true"] { color:#b6ff00; }
      .auth-card input { background:#0b0e0b; border-color:#ffffff22; }
      @media(max-width:520px){ .auth-shell { margin-top:1vh; }.auth-logo { width:56px; height:56px; }.auth-brand-name { font-size:1.25rem; } }
    </style>
    """, unsafe_allow_html=True)
    st.markdown(f'''<div class="auth-shell"><div class="auth-brand"><img class="auth-logo" src="data:image/png;base64,{logo_data}" alt="Frag Draft V helmet logo"><div><div class="auth-brand-name">Frag <span>Draft V</span></div><div class="auth-tagline">BGMI FANTASY</div></div></div><div class="auth-card">''', unsafe_allow_html=True)
    st.markdown("<h1>Pick your five.<br>Beat the board.</h1><p>Sign in to build teams, join tournaments, and keep your entries saved.</p>", unsafe_allow_html=True)
    sign_in_tab, sign_up_tab = st.tabs(["Sign in", "Create account"])
    with sign_in_tab:
        with st.form("sign-in-form"):
            email = st.text_input("Email", key="sign_in_email")
            password = st.text_input("Password", type="password", key="sign_in_password")
            submitted = st.form_submit_button("Sign in", type="primary")
        if submitted:
            try:
                _, message = backend.sign_in(email.strip(), password)
                st.success(message)
                st.rerun()
            except Exception as exc:
                st.error(f"Could not sign in: {exc}")
    with sign_up_tab:
        with st.form("sign-up-form"):
            display_name = st.text_input("Display name", max_chars=40)
            email = st.text_input("Email", key="sign_up_email")
            password = st.text_input("Password", type="password", key="sign_up_password", help="Use at least 8 characters.")
            submitted = st.form_submit_button("Create account", type="primary")
        if submitted:
            if len(display_name.strip()) < 2:
                st.error("Enter a display name with at least 2 characters.")
            elif len(password) < 8:
                st.error("Use a password with at least 8 characters.")
            else:
                try:
                    _, message = backend.sign_up(email.strip(), password, display_name.strip())
                    st.success(message)
                    if st.session_state.get("supabase_tokens"):
                        st.rerun()
                except Exception as exc:
                    st.error(f"Could not create the account: {exc}")
    st.markdown("</div></div>", unsafe_allow_html=True)


def main():
    st.markdown("""
    <style>
      :root { color-scheme:dark; --primary-color:#b6ff00; --color-primary:#b6ff00; accent-color:#b6ff00; }
      .stApp { background:#080a08 !important; color:#f7f8f2; font-family:"Segoe UI Variable","Segoe UI",Inter,Arial,sans-serif; font-weight:450; letter-spacing:.005em; }
      header[data-testid="stHeader"], [data-testid="stToolbar"] { background:#080a08 !important; color:#f7f8f2 !important; }
      .main, .main .block-container { background:#080a08 !important; }
      .main .block-container { box-sizing:border-box; width:100%; max-width:none; min-height:100vh; margin:0; padding:1rem clamp(1rem,2.4vw,2.5rem) 3rem; background:radial-gradient(ellipse at 50% -12%,#1e2a10 0,#11150e 42%,#080a08 100%) !important; }
      h1,h2,h3,p,span,button,input,label { font-family:"Segoe UI Variable","Segoe UI",Inter,Arial,sans-serif !important; }.stApp h1,.stApp h2 { letter-spacing:-.035em; font-weight:750; }
      .stButton>button { background:#b6ff00; color:#11150d; border:0; border-radius:18px; font-weight:800; width:100%; min-height:44px; box-shadow:none; transition:background-color .12s ease; }.stButton>button:hover { background:#d0ff55; border:0; color:#11150d; }
      .brand-hero { position:relative; isolation:isolate; height:278px; margin:-1rem calc(-1 * clamp(1rem,2.4vw,2.5rem)) 18px; overflow:hidden; border-bottom:1px solid #b6ff0033; background:#10150d; }
      .brand-hero:before,.brand-hero:after { position:absolute; content:""; inset:0; z-index:-1; pointer-events:none; }
      .brand-hero:before { background-image:linear-gradient(90deg,rgba(8,10,8,.14),rgba(8,10,8,.34) 58%,rgba(8,10,8,.68)),linear-gradient(0deg,#080a08 0%,rgba(8,10,8,.72) 13%,rgba(8,10,8,.08) 62%,rgba(8,10,8,.18)),linear-gradient(120deg,rgba(82,122,0,.22),transparent 62%),var(--arena-image); background-size:cover; background-position:center 43%; filter:saturate(.82); transform:scale(1.015); }
      .brand-hero:after { background:linear-gradient(90deg,transparent 72%,rgba(8,10,8,.28)),linear-gradient(0deg,rgba(8,10,8,.48),transparent 35%); }
      .app-brand { position:absolute; z-index:2; left:clamp(1rem,2.6vw,2.5rem); bottom:22px; display:flex; align-items:center; gap:13px; width:max-content; max-width:calc(100% - 2rem); padding:6px 14px 6px 6px; border:1px solid #ffffff20; border-radius:19px; background:rgba(13,17,11,.7); box-shadow:0 8px 24px #0006; backdrop-filter:blur(8px); }
      .brand-logo { display:block; width:76px; height:76px; flex:0 0 76px; object-fit:contain; }
      .app-brand-name { color:#f7f8f2; font-family:"Arial Black","Trebuchet MS",ui-sans-serif,sans-serif !important; font-weight:900; font-size:1.72rem; letter-spacing:-.065em; line-height:1; text-transform:uppercase; white-space:nowrap; }.app-brand-name span { color:#b6ff00; }.app-brand-tagline { margin-top:7px; color:#b6ff00; font-size:.67rem; letter-spacing:.2em; font-weight:800; }
      .st-key-app_mode { position:fixed !important; z-index:1001 !important; top:calc(env(safe-area-inset-top, 0px) + 12px) !important; right:16px !important; width:156px !important; padding:5px 10px !important; border:1px solid #ffffff1a !important; border-radius:16px !important; background:#151912ed !important; backdrop-filter:blur(12px); box-shadow:0 8px 24px #0005; }
      .st-key-app_mode [data-testid="stRadio"] > div { gap:4px; justify-content:center; }.st-key-app_mode [data-testid="stRadio"] label { padding:5px 9px; border-radius:12px; font-size:.78rem; }.st-key-app_mode [data-testid="stRadio"] label:has(input:checked) { background:#b6ff00; color:#15190e; }
      .brand { font-size:2rem; font-weight:800; letter-spacing:-.06em; margin:0; }.brand span { color:#b6ff00; }.subbrand { color:#c2c6b9; margin-top:-.25rem; font-weight:500; }
      .dashboard-kicker,.section-eyebrow { color:#b6ff00; font-size:.68rem; font-weight:850; letter-spacing:.16em; text-transform:uppercase; }
      .dashboard-kicker { margin-top:8px; }.dashboard-title { margin:.28rem 0 .4rem; max-width:760px; font-size:clamp(2.4rem,6vw,5.4rem) !important; line-height:.96 !important; letter-spacing:-.07em !important; }.dashboard-title span { color:#b6ff00; }.dashboard-subtitle { max-width:660px; margin:0 0 28px; color:#aeb5a2; font-size:1.02rem; line-height:1.55; }.section-eyebrow { margin:28px 0 8px; }
      .tournament-lane { margin:22px 0 28px; padding:2px 0 4px; }.tournament-lane-live { border-top:2px solid #b6ff00; }.tournament-lane-completed { border-top:2px solid #76806c; }.tournament-lane-upcoming { border-top:2px solid #8fa7c7; }.empty-lane { padding:20px; border:1px dashed #ffffff1f; border-radius:18px; color:#8f9887; background:#121611; }
      [data-testid="stSidebar"] { background:#10130e; border-right:1px solid #292e24; }
      .st-key-nav_page [data-testid="stRadio"] > div { gap:5px; }
      .st-key-nav_page [data-testid="stWidgetLabel"] { color:#9da593; font-size:.74rem; font-weight:800; letter-spacing:.12em; text-transform:uppercase; margin:4px 0 10px; }
      .st-key-nav_page [data-testid="stRadio"] label { box-sizing:border-box; min-height:44px; padding:10px 12px; margin:2px 0; border:1px solid transparent; border-radius:14px; color:#c7ccbf; font-size:.93rem; font-weight:600; letter-spacing:.01em; transition:background-color .14s ease,border-color .14s ease,color .14s ease,transform .14s ease; }
      .st-key-nav_page [data-testid="stRadio"] label:hover { background:#b6ff0014; border-color:#b6ff0033; color:#f4f7eb; transform:translateX(2px); }
      .st-key-nav_page [data-testid="stRadio"] label:has(input:checked) { background:linear-gradient(90deg,#b6ff0020,#b6ff0009); border-color:#b6ff0035; box-shadow:inset 3px 0 #b6ff00; color:#d5ff72; font-weight:750; }
      .st-key-nav_page input[type="radio"] { accent-color:#b6ff00; }
      .st-key-nav_page [data-baseweb="radio"] > div:first-child { border-color:#626b56 !important; }
      .st-key-nav_page label:hover [data-baseweb="radio"] > div:first-child { border-color:#b6ff00 !important; box-shadow:0 0 0 3px #b6ff001c; }
      .st-key-nav_page label:has(input:checked) [data-baseweb="radio"] > div:first-child { border-color:#b6ff00 !important; background:#b6ff00 !important; }
      .st-key-nav_page label:has(input:checked) [data-baseweb="radio"] > div:first-child:after { background:#b6ff00 !important; }
      .st-key-nav_page label[data-baseweb="radio"] > div:first-child { border-color:#626b56 !important; }
      .st-key-nav_page label[data-baseweb="radio"]:hover > div:first-child { border-color:#b6ff00 !important; box-shadow:0 0 0 3px #b6ff001c; }
      .st-key-nav_page label[data-baseweb="radio"]:has(input:checked) > div:first-child { border-color:#b6ff00 !important; background-color:transparent !important; }
      .st-key-nav_page label[data-baseweb="radio"]:has(input:checked) > div:first-child > div { background-color:#b6ff00 !important; }
      .st-key-nav_page label[data-baseweb="radio"]:has(input:checked) > div:first-child:before,
      .st-key-nav_page label[data-baseweb="radio"]:has(input:checked) > div:first-child:after { background-color:#b6ff00 !important; border-color:#b6ff00 !important; }
      .st-key-nav_page [role="radio"][aria-checked="true"] { border-color:#b6ff00 !important; background:#b6ff00 !important; }
      .st-key-nav_page [role="radio"] { transition:border-color .14s ease,background-color .14s ease; }
      [data-testid="stHorizontalBlock"] { gap:clamp(.5rem,2vw,1.25rem); }
      [data-testid="stVerticalBlock"] > [data-testid="element-container"] { min-width:0; }
      [data-testid="stDataFrame"] { overflow:hidden; border:1px solid #353a31; border-radius:14px; }
      [data-testid="stMetric"] { padding:13px; border:0; border-radius:18px; background:#20241e; }.stMetric label { color:#aeb5a2 !important; }.stMetric [data-testid="stMetricValue"] { color:#b6ff00; font-size:1.25rem; }
      div[data-baseweb="select"] > div,.stTextInput input { background:#22261f !important; border:1px solid #363d2e !important; color:#f7f8f2 !important; border-radius:16px !important; }.stProgress > div > div { background:#b6ff00; }
      .tournament-card { display:flex; justify-content:space-between; align-items:center; padding:19px 20px; margin:13px 0 8px; border:1px solid transparent; border-radius:24px; background:#20231f; box-shadow:inset 0 1px #ffffff0d; transition:opacity .2s ease, transform .2s ease, box-shadow .2s ease; }.tournament-card h3 { margin:9px 0 4px; color:#fff; letter-spacing:-.03em; }.tournament-card p { margin:0; color:#aeb5a2; }.tournament-card-live { border-color:#b6ff00aa; background:linear-gradient(105deg,#29391b,#20231f 70%); box-shadow:0 0 0 1px #b6ff0033, 0 10px 30px #b6ff0018, inset 0 1px #ffffff18; transform:translateY(-2px); }.tournament-card-live h3 { color:#f4ffd9; font-size:1.12rem; }.tournament-card-live p { color:#d0deb9; }.tournament-card-completed { opacity:.56; filter:saturate(.55); }.tournament-card-completed h3 { color:#aeb5a7; text-shadow:0 0 10px #aeb5a733; }.tournament-card-completed p { color:#7f887d; }.tournament-card-completed:hover { opacity:.78; }.event-chip { color:#15190f; background:#b6ff00; padding:4px 9px; border-radius:99px; font-size:.68rem; font-weight:800; }.event-status { font-size:.68rem; font-weight:800; padding:8px 10px; border-radius:99px; }.event-status.open { color:#b6ff00; background:#2b3920; }.event-status.locked { color:#d0d3c5; background:#353833; }
      .tournament-card-copy { display:flex; align-items:center; gap:14px; }.tournament-icon { width:58px; height:58px; object-fit:contain; border-radius:14px; background:#070807; border:1px solid #ffffff22; padding:4px; }.round-row-open,.round-row-completed { display:flex; align-items:center; gap:10px; }.round-icon { width:34px; height:34px; object-fit:contain; border-radius:8px; background:#070807; padding:2px; }.round-row-open { padding:10px 12px; border-left:3px solid #b6ff00; border-radius:8px; background:#b6ff0010; color:#f4ffd9; box-shadow:0 0 18px #b6ff0010; }.round-row-open span { color:#cfe7a9; }.round-row-completed { padding:10px 12px; border-left:3px solid #697266; color:#858d82; opacity:.5; filter:saturate(.45); }.round-row-completed strong { color:#9da69a; }.round-row-completed span { color:#70796e; }
      .leaderboard-team-card { margin:14px 0; padding:17px; border:1px solid #ffffff13; border-radius:22px; background:linear-gradient(145deg,#1d231a,#141713 74%); box-shadow:inset 0 1px #ffffff0a,0 10px 26px #0002; }
      .leaderboard-team-header { display:flex; align-items:center; justify-content:space-between; gap:16px; }
      .leaderboard-team-identity { display:flex; align-items:center; gap:13px; min-width:0; }.leaderboard-rank { display:grid; place-items:center; flex:none; width:42px; height:42px; border:1px solid #b6ff0055; border-radius:14px; background:#b6ff0018; color:#caff45; font-weight:900; }
      .leaderboard-team-identity h3 { overflow:hidden; margin:0; color:#f7f8f2; font-size:1.12rem; text-overflow:ellipsis; white-space:nowrap; }.leaderboard-team-identity p { margin:4px 0 0; color:#9da593; font-size:.79rem; }
      .leaderboard-team-score { display:flex; flex:none; flex-direction:column; align-items:flex-end; }.leaderboard-team-score strong { color:#b6ff00; font-size:1.65rem; line-height:1; }.leaderboard-team-score span { margin-top:4px; color:#9da593; font-size:.61rem; font-weight:850; letter-spacing:.12em; }.leaderboard-team-score small { margin-top:4px; color:#c5cabb; font-size:.72rem; }
      .leaderboard-player-grid { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:9px; margin-top:15px; }
      .leaderboard-player-card { min-width:0; padding:11px; border:1px solid #ffffff10; border-radius:15px; background:#0f120e; }
      .leaderboard-player-top { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:6px; }.leaderboard-player-top strong { overflow:hidden; color:#f3f5ee; font-size:.83rem; text-overflow:ellipsis; white-space:nowrap; }
      .player-role { padding:3px 6px; border-radius:99px; background:#252b21; color:#aeb5a2; font-size:.56rem; font-weight:850; text-transform:uppercase; }.player-role.captain { background:#b6ff00; color:#14180f; }.player-role.vice-captain { background:#b6ff0025; color:#caff45; }
      .leaderboard-player-total { margin-top:10px; color:#b6ff00; font-size:1.35rem; font-weight:850; line-height:1; }.leaderboard-player-total small { font-size:.7rem; font-weight:700; }
      .leaderboard-player-bonus { margin-top:7px; color:#caff45; font-size:.72rem; font-weight:800; }
      .leaderboard-player-detail { margin-top:7px; color:#9da593; font-size:.66rem; line-height:1.35; }
      .arena-wrap { margin:20px 0 16px; overflow:hidden; border:1px solid #ffffff0c; border-radius:22px; background:#141811; box-shadow:0 16px 38px #0003; }
      .arena-label { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:13px 17px; color:#f5f6ef; background:#20251e; }
      .arena-label strong { display:block; font-size:.72rem; font-weight:800; letter-spacing:.12em; }
      .arena-label small { display:block; margin-top:4px; color:#8f9887; font-size:.68rem; letter-spacing:0; }
      .arena-label > span { flex:none; color:#b6ff00; font-size:.7rem; font-weight:800; letter-spacing:.06em; }
      .arena-floor { height:340px; position:relative; overflow:hidden; isolation:isolate; background:radial-gradient(ellipse at 50% 46%,#252d21 0,#1a2018 54%,#121610 100%); }
      .arena-floor:before,.arena-floor:after { content:""; position:absolute; z-index:-1; border:1px solid #aabd8720; left:50%; top:50%; transform:translate(-50%,-50%); }
      .arena-floor:before { width:76%; height:72%; border-radius:34px; }
      .arena-floor:after { width:27%; height:72%; border-radius:50%; }
      .arena-player { position:absolute; z-index:2; display:flex; width:142px; min-height:100px; box-sizing:border-box; flex-direction:column; align-items:center; justify-content:center; gap:6px; padding:10px 9px; transform:translate(-50%,-50%); border:1px solid #ffffff12; border-radius:16px; background:#1d231cdf; text-align:center; color:#fff; }
      .arena-player.filled { border-color:#b6ff0050; background:linear-gradient(150deg,#28321e,#1b2118 70%); box-shadow:0 8px 22px #0003, inset 0 1px #b6ff0017; }
      .arena-player.empty { color:#c7ccbf; background:#191e18dc; }
      .slot-name { display:block; width:100%; overflow:hidden; color:#f4f6ef; font-size:.75rem; font-weight:750; text-overflow:ellipsis; white-space:nowrap; }
      .slot-meta { display:block; width:100%; overflow:hidden; color:#8f9887; font-size:.62rem; text-overflow:ellipsis; white-space:nowrap; }
      .arena-player.filled .slot-meta { color:#b6ff00b8; }
      .person-icon { position:relative; display:block; width:36px; height:36px; flex:none; border:1px solid #b6ff0030; border-radius:50%; background:#b6ff001a; }
      .arena-player.filled .person-icon { border-color:#b6ff00; background:#b6ff00; box-shadow:0 0 0 4px #b6ff0017; }
      .person-icon:before { content:""; position:absolute; width:9px; height:9px; border:1.7px solid #b6ff00; border-radius:50%; left:50%; top:7px; transform:translateX(-50%); }
      .person-icon:after { content:""; position:absolute; width:17px; height:9px; border:1.7px solid #b6ff00; border-bottom:0; border-radius:12px 12px 0 0; left:50%; bottom:6px; transform:translateX(-50%); }
      .arena-player.filled .person-icon:before,.arena-player.filled .person-icon:after { border-color:#182014; }
      .front{left:50%;top:23%}.left{left:25%;top:50%}.center{left:50%;top:50%}.right{left:75%;top:50%}.rear{left:50%;top:77%}
      @media(max-width:700px){
        .main .block-container { width:100%; padding:.8rem .8rem 2rem; }
        [data-testid="stHorizontalBlock"] { flex-wrap:wrap; gap:.55rem; }
        [data-testid="column"] { min-width:min(100%, 145px) !important; }
        .arena-floor { height:320px; }
        .tournament-card { flex-direction:column; align-items:stretch; gap:12px; padding:14px; border-radius:20px; }.tournament-card-copy { align-items:flex-start; gap:10px; }.tournament-icon { width:48px; height:48px; flex:none; }.tournament-card h3 { font-size:1rem; line-height:1.2; }.tournament-card p { font-size:.78rem; line-height:1.35; }.event-status { align-self:flex-start; }.stButton>button { min-height:48px; border-radius:15px; font-size:.86rem; }.round-row-open,.round-row-completed { min-height:54px; }
        .leaderboard-player-grid { grid-template-columns:repeat(2,minmax(0,1fr)); }
        .leaderboard-team-card { padding:13px; border-radius:18px; }
        .leaderboard-player-card { padding:9px; }
        .brand-hero { height:226px; margin:-.8rem -.8rem 16px; }.brand-hero:before { background-position:center 43%; }
        .app-brand { left:12px; bottom:16px; gap:9px; padding:4px 11px 4px 4px; border-radius:16px; }.brand-logo { width:61px; height:61px; flex-basis:61px; }.app-brand-name { font-size:1.32rem; }.app-brand-tagline { font-size:.57rem; margin-top:5px; }
        .st-key-app_mode { top:8px !important; right:9px !important; width:142px !important; padding:3px 4px !important; border-radius:14px !important; }.st-key-app_mode [data-testid="stRadio"] label { padding:5px 6px; font-size:.7rem; }
        [data-testid="stMetric"] { padding:10px; }
        .arena-player { width:116px; min-height:92px; padding:8px 6px; }
        .arena-floor:before { width:90%; }
        .arena-floor:after { width:37%; }
      }
      @media(max-width:420px){
        .brand-hero { height:205px; }.app-brand { left:10px; bottom:13px; gap:7px; }.brand-logo { width:52px; height:52px; flex-basis:52px; }.app-brand-name { font-size:1.08rem; }.app-brand-tagline { font-size:.52rem; }.st-key-app_mode { right:8px !important; width:132px !important; }
        .arena-floor { height:290px; }
        .arena-player { width:100px; min-height:88px; padding:7px 5px; }
        .arena-label { padding:12px; }
        .arena-label small { font-size:.61rem; }
        .slot-name { font-size:.68rem; }
        .slot-meta { font-size:.57rem; }
        .left { left:20%; }.right { left:80%; }
        .event-status { padding:6px 7px; }.tournament-card-copy { gap:8px; }.tournament-icon { width:42px; height:42px; }.tournament-card h3 { font-size:.92rem; }.tournament-card p { font-size:.72rem; }.stButton>button { min-height:46px; width:100%; }.section-eyebrow { font-size:.6rem; letter-spacing:.12em; }
        .leaderboard-player-grid { grid-template-columns:1fr; }
        .leaderboard-team-header { align-items:flex-start; }
      }
    </style>""", unsafe_allow_html=True)
    hosted = backend.is_configured()
    profile = backend.current_profile() if hosted else None
    if hosted and profile is None:
        show_authentication()
        return
    can_admin = backend.is_admin() if hosted else True
    role = st.radio("Mode", ["User", "Admin"], horizontal=True, label_visibility="collapsed", key="app_mode") if can_admin else "User"
    logo_bytes = (Path(__file__).parent / "frag-draft-v-helmet.png").read_bytes()
    logo_data = base64.b64encode(logo_bytes).decode("ascii")
    arena_bytes = (Path(__file__).parent / "frag-draft-v-arena.jpg").read_bytes()
    arena_data = base64.b64encode(arena_bytes).decode("ascii")
    st.markdown(f'<div class="brand-hero" style="--arena-image:url(data:image/jpeg;base64,{arena_data})"><div class="app-brand"><img class="brand-logo" src="data:image/png;base64,{logo_data}" alt="Frag Draft V helmet logo"><div><div class="app-brand-name">Frag <span>Draft V</span></div><div class="app-brand-tagline">BGMI FANTASY</div></div></div></div>', unsafe_allow_html=True)
    if hosted:
        st.session_state["user_name"] = profile["display_name"]
        st.sidebar.caption(f"Signed in as {profile['display_name']}")
        if st.sidebar.button("Sign out"):
            backend.sign_out()
            st.rerun()
    else:
        st.session_state["user_name"] = st.sidebar.text_input("Your display name", st.session_state.get("user_name", "")).strip()
        st.sidebar.caption("Demo users may enter multiple teams.")
    data = load_store()
    user_pages = ["Tournaments", "Tournament hub", "Create team", "My teams", "Leaderboard"]
    available_pages = user_pages if role == "User" else ["Admin", "Leaderboard"]
    if st.session_state.get("nav_page") not in available_pages:
        st.session_state["nav_page"] = available_pages[0]
    page = st.sidebar.radio("Navigate", available_pages, key="nav_page")
    {"Tournaments": show_tournaments, "Tournament hub": show_tournament_hub, "Create team": show_create_team, "My teams": show_my_teams, "Leaderboard": show_leaderboard, "Admin": show_admin}[page](data)


if __name__ == "__main__":
    main()

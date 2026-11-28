import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import backend


ROOT = Path(__file__).parent
STORE_PATH = ROOT / "data.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _local_store() -> dict:
    if STORE_PATH.exists():
        return json.loads(STORE_PATH.read_text(encoding="utf-8"))
    stats = pd.read_csv(ROOT / "stats.csv")
    teams = pd.read_csv(ROOT / "teams.csv")
    players = stats[["player", "esports_team"]].drop_duplicates().to_dict("records")
    return {"tournaments": [{"id": "demo", "name": "BGMI Basic Test Tournament", "status": "open", "players": players, "stats": stats.to_dict("records")}], "teams": [{"id": f"seed-{number}", "tournament_id": "demo", "owner": "Seeded demo", "team_name": row["team_name"], "players": [row[f"player{position}"] for position in range(1, 6)], "captain": row["captain"], "vice_captain": row["vice_captain"], "created_at": utc_now()} for number, (_, row) in enumerate(teams.iterrows(), start=1)]}


def load_store() -> dict:
    if backend.is_configured():
        return backend.load_shared_store()
    return _local_store()


def save_store(data: dict) -> None:
    if backend.is_configured():
        backend.save_tournaments(data["tournaments"])
        return
    STORE_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def create_team_entry(data: dict, entry: dict) -> None:
    if backend.is_configured():
        backend.submit_team(entry)
        return
    data["teams"].append(entry)
    save_store(data)


def bootstrap_remote_from_local_data() -> None:
    """Copy this archive's tournaments and sample entries into Supabase once."""
    if not backend.is_configured():
        raise RuntimeError("Supabase is not configured.")
    source = _local_store()
    backend.save_tournaments(source["tournaments"])
    backend.seed_entries(source["teams"])


def tournament(data: dict, tournament_id: str) -> dict:
    return next(item for item in data["tournaments"] if item["id"] == tournament_id)


def team_frame(data: dict, tournament_id: str) -> pd.DataFrame:
    teams = [item for item in data["teams"] if item["tournament_id"] == tournament_id]
    return pd.DataFrame([{"entry_id": item["id"], "team_name": item["team_name"], "player1": item["players"][0], "player2": item["players"][1], "player3": item["players"][2], "player4": item["players"][3], "player5": item["players"][4], "captain": item["captain"], "vice_captain": item["vice_captain"], "owner": item["owner"]} for item in teams])


def joined_team_frame(data: dict, event: dict) -> pd.DataFrame:
    players_by_id = {
        str(player.get("id") or player.get("player_id") or player.get("player", "")): player
        for player in event.get("players", [])
    }
    entries = [item for item in data["teams"] if item["tournament_id"] == event["id"]]
    rows = []
    for entry in entries:
        roster = []
        for identity in entry.get("players", []):
            player = players_by_id.get(str(identity))
            if player:
                label = str(player.get("player", identity))
                esports_team = str(player.get("esports_team", "")).strip()
                if esports_team:
                    label = f"{label} ({esports_team})"
            else:
                label = str(identity)
            roster.append(label)

        def player_label(identity: str) -> str:
            player = players_by_id.get(str(identity))
            if player:
                return str(player.get("player", identity))
            return str(identity)

        rows.append({
            "Fantasy team": entry.get("team_name", ""),
            "Owner": entry.get("owner", ""),
            "Players": " · ".join(roster),
            "Captain": player_label(entry.get("captain", "")),
            "Vice-Captain": player_label(entry.get("vice_captain", "")),
            "Joined": entry.get("created_at", ""),
        })
    return pd.DataFrame(rows, columns=["Fantasy team", "Owner", "Players", "Captain", "Vice-Captain", "Joined"])


def delete_tournament(data: dict, tournament_id: str) -> int:
    existing = any(item["id"] == tournament_id for item in data["tournaments"])
    if not existing:
        return 0
    data["tournaments"] = [item for item in data["tournaments"] if item["id"] != tournament_id]
    retained = [item for item in data["teams"] if item["tournament_id"] != tournament_id]
    removed_entries = len(data["teams"]) - len(retained)
    data["teams"] = retained
    return removed_entries


def remove_pool_team(data: dict, tournament_id: str, esports_team: str) -> tuple[int, list[str]]:
    event = next((item for item in data["tournaments"] if item["id"] == tournament_id), None)
    if event is None:
        return 0, []
    team_key = esports_team.strip().casefold()
    removed_players = [
        player for player in event.get("players", [])
        if str(player.get("esports_team", "")).strip().casefold() == team_key
    ]
    removed_ids = {
        str(player.get("id") or player.get("player_id") or player.get("player", ""))
        for player in removed_players
    }
    dependent_entries = [
        item for item in data["teams"]
        if item["tournament_id"] == tournament_id and removed_ids.intersection(map(str, item["players"]))
    ]
    if dependent_entries:
        return 0, [item["team_name"] for item in dependent_entries]
    event["players"] = [player for player in event.get("players", []) if player not in removed_players]
    event["stats"] = [
        stat for stat in event.get("stats", [])
        if str(stat.get("player_id") or stat.get("player", "")) not in removed_ids
    ]
    event["selected_teams"] = [
        team for team in event.get("selected_teams", []) if str(team).strip().casefold() != team_key
    ]
    return len(removed_players), []

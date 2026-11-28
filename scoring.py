from collections.abc import Iterable

import pandas as pd


REQUIRED_TEAM_COLUMNS = [
    "team_name", "player1", "player2", "player3", "player4", "player5", "captain", "vice_captain"
]
REQUIRED_STATS_COLUMNS = ["player", "elims"]
POINTS_PER_ELIMINATION = 10
MIN_ELIMS_FOR_CONTRIBUTION_BONUS = 3


def validate_teams(teams: pd.DataFrame) -> list[str]:
    errors = missing_columns(teams, REQUIRED_TEAM_COLUMNS, "teams.csv")
    if errors:
        return errors
    for _, team in teams.iterrows():
        players = [team[f"player{position}"] for position in range(1, 6)]
        if len(set(players)) != 5:
            errors.append(f"{team['team_name']}: exactly five different players are required.")
        if team["captain"] not in players or team["vice_captain"] not in players:
            errors.append(f"{team['team_name']}: Captain and Vice-Captain must be selected players.")
        if team["captain"] == team["vice_captain"]:
            errors.append(f"{team['team_name']}: Captain and Vice-Captain must be different players.")
    return errors


def validate_stats(stats: pd.DataFrame) -> list[str]:
    errors = missing_columns(stats, REQUIRED_STATS_COLUMNS, "stats.csv")
    if errors:
        return errors
    elims = pd.to_numeric(stats["elims"], errors="coerce")
    if elims.isna().any():
        errors.append("stats.csv: elims must contain numbers.")
    if errors:
        return errors
    if (elims < 0).any() or (elims % 1 != 0).any():
        errors.append("stats.csv: elims must be non-negative whole numbers.")
    if stats["player"].isna().any() or stats["player"].astype(str).str.strip().eq("").any():
        errors.append("stats.csv: player names cannot be blank.")
    if "contribution" in stats:
        contribution = contribution_percentages(stats["contribution"])
        if contribution.isna().any() or (contribution < 0).any() or (contribution > 100).any():
            errors.append("stats.csv: contribution must be a percentage from 0 to 100 (or a ratio from 0 to 1).")
    return errors


def missing_columns(data: pd.DataFrame, required: Iterable[str], filename: str) -> list[str]:
    absent = [column for column in required if column not in data.columns]
    return [f"{filename}: missing required columns: {', '.join(absent)}."] if absent else []


def calculate_player_points(stats: pd.DataFrame) -> pd.DataFrame:
    data = stats.copy()
    if "elims" not in data and "kills" in data:
        data["elims"] = data["kills"]
    data["elims"] = pd.to_numeric(data["elims"], errors="coerce").fillna(0)
    if "player_id" not in data:
        data["player_id"] = data["player"]
    data["contribution_percent"] = contribution_percentages(data.get("contribution", pd.Series(0, index=data.index))).fillna(0)
    data["elimination_points"] = data["elims"] * POINTS_PER_ELIMINATION
    eligible = data["elims"] >= MIN_ELIMS_FOR_CONTRIBUTION_BONUS
    data["contribution_points"] = 0
    data.loc[eligible, "contribution_points"] = (data.loc[eligible, "contribution_percent"] // 10).astype(int)
    data["assist_points"] = pd.to_numeric(data.get("assists", pd.Series(0, index=data.index)), errors="coerce").fillna(0) * 0.5
    data["total"] = data["elimination_points"]
    if bool(data.attrs.get("include_contribution_points", True)):
        data["total"] = data["total"] + data["contribution_points"]
    if bool(data.attrs.get("include_assist_points", False)):
        data["total"] = data["total"] + data["assist_points"]
    return data


def contribution_percentages(values: pd.Series) -> pd.Series:
    text_values = values.astype(str).str.strip()
    blank_values = values.isna() | text_values.eq("")
    has_percent_symbol = text_values.str.endswith("%")
    numeric = pd.to_numeric(text_values.str.rstrip("%"), errors="coerce").mask(blank_values, 0)
    ratios = ~has_percent_symbol & numeric.between(0, 1, inclusive="both")
    return numeric.where(~ratios, numeric * 100)


def calculate_leaderboard(teams: pd.DataFrame, stats: pd.DataFrame, include_assist_points: bool = False, include_contribution_points: bool = True) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    stats = stats.copy()
    stats.attrs["include_assist_points"] = include_assist_points
    stats.attrs["include_contribution_points"] = include_contribution_points
    player_points = calculate_player_points(stats)
    aggregates = {"player": ("player", "first"), "total": ("total", "sum"), "elims": ("elims", "sum"), "assist_points": ("assist_points", "sum")}
    if "esports_team" in player_points:
        aggregates["esports_team"] = ("esports_team", "first")
    totals = player_points.groupby("player_id", as_index=False).agg(**aggregates)
    warnings = []
    team_rows = []
    for _, team in teams.iterrows():
        score = 0.0
        kills = 0
        for position in range(1, 6):
            player = team[f"player{position}"]
            player_total = totals.loc[totals["player_id"] == player]
            if player_total.empty:
                warnings.append(f"{player} is used by {team['team_name']} but has no stats; scored 0.")
                continue
            total = player_total.iloc[0]
            multiplier = 2 if player == team["captain"] else 1.5 if player == team["vice_captain"] else 1
            score += total["total"] * multiplier
            kills += int(total["elims"])
        team_rows.append({
            "entry_id": team.get("entry_id"),
            "team_name": team["team_name"],
            "owner": team.get("owner", ""),
            "total_points": round(score, 1),
            "total_elims": kills,
        })
    leaderboard = pd.DataFrame(team_rows).sort_values(
        ["total_points", "total_elims", "team_name"], ascending=[False, False, True]
    ).reset_index(drop=True)
    leaderboard["rank"] = leaderboard["total_points"].rank(method="min", ascending=False).astype(int)
    return leaderboard, player_points, warnings


def team_player_breakdown(entry: dict, player_points: pd.DataFrame, players_by_id: dict[str, dict]) -> list[dict]:
    totals_by_player = {}
    for _, row in player_points.iterrows():
        identity = str(row.get("player_id") or row.get("player", ""))
        total = totals_by_player.setdefault(identity, {
            "elims": 0,
            "elimination_points": 0.0,
            "contribution_points": 0,
            "base_points": 0.0,
        })
        total["elims"] += int(row["elims"])
        total["elimination_points"] += float(row["elimination_points"])
        total["contribution_points"] += int(row["contribution_points"])
        total["base_points"] += float(row["total"])

    breakdown = []
    for identity in entry.get("players", []):
        identity = str(identity)
        player = players_by_id.get(identity, {})
        role = "Captain" if identity == entry.get("captain") else "Vice-Captain" if identity == entry.get("vice_captain") else "Player"
        multiplier = 2.0 if role == "Captain" else 1.5 if role == "Vice-Captain" else 1.0
        total = totals_by_player.get(identity, {
            "elims": 0,
            "elimination_points": 0.0,
            "contribution_points": 0,
            "base_points": 0.0,
        })
        base_points = total["base_points"]
        breakdown.append({
            "player": str(player.get("player", identity)),
            "esports_team": str(player.get("esports_team", "")),
            "role": role,
            "elims": total["elims"],
            "elimination_points": total["elimination_points"],
            "contribution_points": total["contribution_points"],
            "multiplier": multiplier,
            "base_points": base_points,
            "fantasy_points": round(base_points * multiplier, 1),
        })
    return breakdown

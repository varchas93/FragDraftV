from functools import lru_cache
from pathlib import Path

import pandas as pd


SOURCE_PATH = Path(__file__).parent / "player_stats.csv"
POINTS_PER_ELIMINATION = 10
TOURNAMENT_IMPORT_PARTS = {
    "match_1": "Match 1",
    "matches_2_4": "Matches 2–4",
    "matches_5_6": "Matches 5–6",
}
TOURNAMENT_IMPORT_RANGES = {
    "match_1": (1, 1),
    "matches_2_4": (2, 4),
    "matches_5_6": (5, 6),
}


def tournament_import_batches(event: dict) -> list[dict]:
    imports = event.get("stats_imports")
    if isinstance(imports, list):
        return imports
    parts = event.get("stats_parts")
    if isinstance(parts, dict):
        return [
            {
                "id": part_key,
                "start_match": TOURNAMENT_IMPORT_RANGES[part_key][0],
                "end_match": TOURNAMENT_IMPORT_RANGES[part_key][1],
                "rows": rows,
            }
            for part_key, rows in parts.items()
            if part_key in TOURNAMENT_IMPORT_RANGES and rows
        ]
    return []


def tournament_stats(event: dict) -> list[dict]:
    if "stats_imports" in event or "stats_parts" in event:
        return [
            stat
            for batch in tournament_import_batches(event)
            for stat in batch.get("rows", [])
        ]
    return event.get("stats", []) if event.get("stats_imported") else []


def tournament_match_coverage(event: dict) -> set[int]:
    return {
        match_number
        for batch in tournament_import_batches(event)
        for match_number in range(int(batch["start_match"]), int(batch["end_match"]) + 1)
    }
@lru_cache(maxsize=1)
def load_source_rows() -> tuple[dict, ...]:
    frame = pd.read_csv(SOURCE_PATH)
    return tuple(frame.to_dict("records"))


def available_periods(source_rows: tuple[dict, ...] | list[dict]) -> list[str]:
    ordered = ["Overall", "Week 1", "Week 2", "Week 3", "Upper Bracket"]
    available = {str(row["period"]) for row in source_rows}
    return [period for period in ordered if period in available]


def available_teams(source_rows: tuple[dict, ...] | list[dict], period: str) -> list[str]:
    return sorted({str(row["esports_team"]) for row in source_rows if str(row["period"]) == period})


def build_player_pool(
    source_rows: tuple[dict, ...] | list[dict], period: str, selected_teams: list[str]
) -> list[dict]:
    def numeric(value, default=0):
        return default if pd.isna(value) else value

    selected = set(selected_teams)
    candidates = [
        row for row in source_rows
        if str(row["period"]) == period and str(row["esports_team"]) in selected
    ]
    candidates.sort(
        key=lambda row: (
            -int(row["elims"]),
            int(row.get("source_rank", 0)),
            str(row["player"]).casefold(),
            str(row["esports_team"]).casefold(),
        )
    )
    return [
        {
            "id": f"{row['esports_team']}::{row['player']}",
            "player": str(row["player"]),
            "esports_team": str(row["esports_team"]),
            "period": period,
            "rank": rank,
            "matches_played": int(row["matches_played"]),
            "elims": int(row["elims"]),
            "points": int(row["elims"]) * POINTS_PER_ELIMINATION,
            "avg_elims": float(row["avg_elims"]),
            "max_elims": int(numeric(row.get("max_elims"))),
        }
        for rank, row in enumerate(candidates, start=1)
    ]


def overall_elimination_totals(
    source_rows: tuple[dict, ...] | list[dict], tournaments: list[dict]
) -> dict[str, int]:
    totals: dict[str, int] = {}
    for row in source_rows:
        if str(row["period"]) != "Overall":
            continue
        identity = f"{row['esports_team']}::{row['player']}"
        totals[identity] = totals.get(identity, 0) + int(row["elims"])
    for event in tournaments:
        if not event.get("stats_imported"):
            continue
        for stat in tournament_stats(event):
            identity = str(stat.get("player_id") or stat.get("player", ""))
            elims = stat.get("elims", stat.get("kills", 0)) or 0
            totals[identity] = totals.get(identity, 0) + int(elims)
    return totals


def rank_pool_by_overall(players: list[dict], overall_totals: dict[str, int]) -> list[dict]:
    ranked = []
    for item in players:
        player = dict(item)
        identity = str(player.get("id") or player.get("player_id") or player["player"])
        elims = overall_totals.get(identity, 0)
        player["id"] = identity
        player["overall_elims"] = elims
        player["elims"] = elims
        player["points"] = elims * POINTS_PER_ELIMINATION
        ranked.append(player)
    ranked.sort(key=lambda item: (-item["overall_elims"], item["player"].casefold(), item.get("esports_team", "").casefold()))
    for rank, player in enumerate(ranked, start=1):
        player["rank"] = rank
    return ranked


def validate_tournament_teams(selected_teams: list[str], available: list[str]) -> list[str]:
    errors = []
    if not 16 <= len(selected_teams) <= 24:
        errors.append("Select between 16 and 24 esports teams.")
    if len(set(selected_teams)) != len(selected_teams):
        errors.append("Each esports team can only be selected once.")
    unknown = sorted(set(selected_teams) - set(available))
    if unknown:
        errors.append("Unknown teams for this period: " + ", ".join(unknown))
    return errors

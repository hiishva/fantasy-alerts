import json
import requests
import os
import shutil
from dotenv import load_dotenv

load_dotenv()

## CONFIGS
# ROSTER_FILE = "roster.json"

LEAGUE_ID = os.getenv("ESPN_LEAGUE_ID")
ESPN_SWID = os.getenv("ESPN_SWID")
ESPN_S2 = os.getenv("ESPN_S2")
ESPN_YEAR = 2026

INJURY_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries"
SCHEDULE_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
ESPN_URL = (
    f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/"
    f"seasons/{ESPN_YEAR}/segments/0/leagues/{LEAGUE_ID}"
)

## INJURY STATUSES
INJURY_STATUSES = {
    "QUESTIONABLE",
    "DOUBTFUL",
    "OUT",
    "INJURED_RESERVE",
    "IR"
}

NFL_TEAM_ABBREVIATIONS = {
    1: "ATL", 2: "BUF", 3: "CHI", 4: "CIN", 5: "CLE",
    6: "DAL", 7: "DEN", 8: "DET", 9: "GB", 10: "TEN",
    11: "IND", 12: "KC", 13: "LV", 14: "LAR", 15: "MIA",
    16: "MIN", 17: "NE", 18: "NO", 19: "NYG", 20: "NYJ",
    21: "PHI", 22: "ARI", 23: "PIT", 24: "LAC", 25: "SF",
    26: "SEA", 27: "TB", 28: "WSH", 29: "CAR", 30: "JAX",
    33: "BAL", 34: "HOU"
}

## LOAD ROSTER
def get_espn_league_data(scoring_period_id=None):
    cookies = {
        "SWID": ESPN_SWID,
        "espn_s2": ESPN_S2
    }

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/140.0.0.0 Safari/537.36"
        )
    }

    try:
        params = {
            "view": ["mTeam", "mRoster", "mMatchup", "mMatchupScore"]
        }
        if scoring_period_id is not None:
            params["scoringPeriodId"] = scoring_period_id

        response = requests.get(
            ESPN_URL,
            cookies=cookies,
            headers=headers,
            params=params,
            timeout=10
        )
        response.raise_for_status()
        return response.json()
    except requests.RequestException as err:
        print(f"ERROR - Could not retrieve ESPN league data: {err}")
        return {}

def build_rosters(data):
    rosters = {}
    for team in data.get("teams", []):
        team_name = team.get("name", "Unknown Team")
        starters = []
        bench = []
        ir_players = []

        roster_entries = team.get("roster", {}).get("entries", [])
        for entry in roster_entries:
            player_pool_entry = entry.get("playerPoolEntry", {})
            player = player_pool_entry.get("player", {})
            player_name = player.get("fullName")
            pro_team = NFL_TEAM_ABBREVIATIONS.get(player.get("proTeamId"))
            position_id = player.get("defaultPositionId")

            if not player_name:
                continue

            player_id = player.get("id")

            player_info = {
                "name": player_name,
                "team": pro_team,
                "position": position_id,
                "playerId": player_id,
                "headshot": (
                    f"https://a.espncdn.com/i/headshots/nfl/players/full/{player_id}.png"
                    if player_id else None
                )
            }

            lineup_slot = entry.get("lineupSlotId")

            # ESPN lineupSlotId 20 = bench, 21 = injured reserve
            if lineup_slot == 20:
                bench.append(player_info)
            elif lineup_slot == 21:
                ir_players.append(player_info)

            else:
                starters.append(player_info)

        rosters[team_name] = {
            "starters": starters,
            "bench": bench,
            "ir": ir_players
        }

    return rosters

def build_standings(data):
    standings = []

    for team in data.get("teams", []):
        record = team.get("record", {}).get("overall", {})
        standings.append({
            "team": team.get("name", "Unknown Team").strip(),
            "wins": record.get("wins", 0),
            "losses": record.get("losses", 0),
            "ties": record.get("ties", 0),
            "points": team.get("points", 0)
        })

    standings.sort(
        key=lambda team: (team["wins"], team["points"]),
        reverse=True
    )

    return standings


def build_playoff_bracket(data):
    teams = {
        str(team.get("id")): team.get("name", "Unknown Team").strip()
        for team in data.get("teams", [])
    }
    matchups_by_period = {}

    for matchup in data.get("schedule", []):
        if matchup.get("playoffTierType") != "WINNERS_BRACKET":
            continue

        period_id = matchup.get("matchupPeriodId")
        if not isinstance(period_id, int):
            continue

        home = matchup.get("home") or {}
        away = matchup.get("away") or {}
        home_id = home.get("teamId")
        away_id = away.get("teamId")
        home_team = teams.get(str(home_id)) if home_id is not None else None
        away_team = teams.get(str(away_id)) if away_id is not None else None
        matchup_winner = matchup.get("winner")
        winner = (
            home_team if matchup_winner == "HOME"
            else away_team if matchup_winner == "AWAY"
            else None
        )

        matchups_by_period.setdefault(period_id, []).append({
            "homeTeam": home_team or "BYE",
            "homePoints": home.get("totalPoints"),
            "awayTeam": away_team or "BYE",
            "awayPoints": away.get("totalPoints"),
            "winner": winner
        })

    return [
        {
            "round": round_number,
            "matchupPeriod": period_id,
            "matchups": matchups_by_period[period_id]
        }
        for round_number, period_id in enumerate(sorted(matchups_by_period), start=1)
    ]


def build_top_scorers(data, week, limit=5):
    team_names = {
        team.get("id"): team.get("name", "Unknown Team").strip()
        for team in data.get("teams", [])
    }
    top_scorers = []
    scoring_period_id = int(week)

    for team in data.get("teams", []):
        team_name = team_names.get(team.get("id"))
        roster_entries = team.get("roster", {}).get("entries", [])

        for entry in roster_entries:
            player_pool_entry = entry.get("playerPoolEntry", {})
            player = player_pool_entry.get("player", {})
            player_name = player.get("fullName")
            score = player_pool_entry.get("appliedStatTotal")

            if score is None:
                for stat in player.get("stats", []):
                    if (
                        stat.get("scoringPeriodId") == scoring_period_id
                        and stat.get("statSourceId") == 0
                    ):
                        score = stat.get("appliedTotal")
                        break

            if not player_name or not team_name or score is None:
                continue

            try:
                points = float(score)
            except (TypeError, ValueError):
                continue

            player_id = player.get("id")
            top_scorers.append({
                "player": player_name,
                "team": team_name,
                "position": player.get("defaultPositionId"),
                "points": points,
                "headshot": (
                    f"https://a.espncdn.com/i/headshots/nfl/players/full/{player_id}.png"
                    if player_id else None
                )
            })

    top_scorers.sort(key=lambda scorer: (-scorer["points"], scorer["player"]))
    return top_scorers[:limit]

# def load_roster():
#     try:
#         with open(ROSTER_FILE, "r") as f:
#             return json.load(f)
#     except FileNotFoundError:
#         print(f"ERROR - Could not find {ROSTER_FILE}.")
#         raise
#     except json.JSONDecodeError:
#         print(f"ERROR - {ROSTER_FILE} contains invalid JSON")
#         raise

## GET INJURY DATA
def get_injury_data():
    try:
        response = requests.get(INJURY_URL,timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        print(f"ERROR - Failed to fetch injury data: {e}")
        return {}

## GET BYE WEEK DATA
def get_schedule_data(week=1):
    try:
        response = requests.get(
            SCHEDULE_URL,
            params={
                "limit": 1000,
                "dates": 2026,
                "seasontype": 2,
                "week": week
            },
            timeout=10
        )

        response.raise_for_status()
        return response.json()
    except requests.RequestException as err:
        print(f"ERROR - Could not retrieve schedule data: {err}")
        return {}
## INJURY LOOKUP
def build_injury_lookup(data):
    injury_lookup = {}
    for team in data.get("injuries", []):
        for injury in team.get("injuries", []):
            athlete = injury.get("athlete", {})
            player_name = athlete.get("displayName")
            status = injury.get("status", "")

            if player_name and status:
                normalized_status = status.upper().replace(" ", "_")
                injury_lookup[player_name.lower()] = normalized_status
    return injury_lookup

## LIST OF TEAMS PLAYING
def build_teams_playing(schedule_data):
    teams_playing = set()
    for event in schedule_data.get("events", []):
        for competition in event.get("competitions", []):
            for competitor in competition.get("competitors", []):
                team = competitor.get("team", {})
                abbr = team.get("abbreviation")
                if abbr:
                    teams_playing.add(abbr.upper())
    return teams_playing


## CHECK ROSTER
def check_roster(roster, injury_lookup, teams_playing):
    alerts = {}
    for manager, roster in roster.items():
        manager_alerts = []
        bye_count = 0

        starters = roster.get("starters", [])
        for player in starters:
            player_name = player.get("name")
            team = player.get("team")
            position = player.get("position")

            if not player_name or not team:
                continue
            team = team.upper()

            ### CHECK BYE WEEK
            if team not in teams_playing:
                manager_alerts.append({
                    "player": player_name,
                    "team": team,
                    "position": position,
                    "reason": "BYE WEEK",
                    "headshot": player.get("headshot")
                })
                bye_count += 1
                continue

            ### CHECK INJURY
            injury_status = injury_lookup.get(
                player_name.lower()
            )

            if injury_status in INJURY_STATUSES:
                manager_alerts.append({
                    "player": player_name,
                    "team": team,
                    "position": position,
                    "reason": f"INJURY: {injury_status}",
                    "headshot": player.get("headshot")
                })
        alerts[manager] = {
            "alerts": manager_alerts,
            "bye_count": bye_count
        }
    return alerts

## CREATE WEEKLY WRAPPED
def create_weekly_wrap_data(
    alerts, week, standings, top_scorers=None, playoff_bracket=None
):
    total_alerts = 0
    injury_alerts = 0
    bye_alerts = 0
    teams = []

    for manager, manager_data in alerts.items():
        manager_alerts = manager_data["alerts"]
        bye_count = manager_data["bye_count"]

        total_alerts += len(manager_alerts)
        bye_alerts += bye_count

        team_alerts = []

        for alert in manager_alerts:
            reason = alert["reason"]

            if reason.startswith("INJURY"):
                injury_alerts += 1
            team_alerts.append({
                "player": alert["player"],
                "team": alert["team"],
                "position": alert["position"],
                "reason": reason,
                "headshot": alert.get("headshot")
            })
        teams.append({
            "name": manager,
            "alerts": team_alerts,
            "byeCount": bye_count
        })

    ## Add standings info
    standings_data = []

    for rank, team in enumerate(standings, start=1):
        standings_data.append({
            "rank": rank,
            "team": team["team"],
            "wins": team["wins"],
            "losses": team["losses"],
            "ties": team["ties"],
            "points": team["points"]

        })
    return{
        "week": int(week),
        "teamsChecked": len(teams),
        "totalAlerts": total_alerts,
        "injuryAlerts": injury_alerts,
        "byeAlerts": bye_alerts,
        "standings": standings_data,
        "topScorers": top_scorers or [],
        "playoffBracket": playoff_bracket or [],
        "teams": teams
    }


## SAVE TO JSON
def save_weekly_wrap(data):
    backend_file = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "weekly_wrap.json"
    )
    with open(backend_file, "w") as f:
        json.dump(data, f, indent=2)
    print(f"INFO - weekly_wrap.json created at {backend_file}")

    #Copy JSON to react directory
    frontend_file = os.path.abspath(
        os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..",
            "fantasy-weekly-wrap",
            "public",
            "weekly_wrap.json"
        )
    )
    try:
        shutil.copy2(backend_file, frontend_file)
        print(f"INFO - weekly_wrap.json copied to {frontend_file}")
    except OSError as err:
        print(f"ERROR - Could not copy weekly_wrap.json: {err}")
    

## CREATE MESSAGE
def create_message(alerts, week, standings):
    week = week if week else "N/A"
    msg = [f"Week {week} Lineup Check:"]

    for manager, manager_data in alerts.items():
        manager_alerts = manager_data["alerts"]
        bye_count = manager_data["bye_count"]

        if manager_alerts:
            msg.append(f"🚨{manager}:")

            for alert in manager_alerts:
                player = alert.get("player", "Unknown Player")
                reason = alert.get("reason", "Needs Checking")
                msg.append(f"* {player} - {reason}")
            
        else:
            msg.append(f"✅{manager}:")
            msg.append(f"* No players flagged")
            
        if bye_count == 0:
            msg.append("* No starters on bye week")
        else:
            msg.append(f"* {bye_count} starter(s) on bye week")
        msg.append("")

    msg.append("League Standings:")
    for rank, team in enumerate(standings, start=1):
        record = f"{team['wins']}-{team['losses']}"
        if team["ties"]:
            record += f"-{team['ties']}"
        msg.append(
            f"{rank}. {team['team']} ({record}) - "
            f"{team['points']:.2f} points"
        )

    msg.append("")
    msg.append(
        "⚠️ Please review your lineup and make any necessary changes."
    )
    return "\n".join(msg)

def main():
    print("INFO - Connecting to ESPN..\n")
    espn_data = get_espn_league_data()
    if not espn_data:
        print("ERROR - Could not retireve ESPN League data")
        return
    rosters = build_rosters(espn_data)
    standings = build_standings(espn_data)
    print("INFO - ESPN rosters retrieved\n")
    print("INFO - ESPN roster players:")

    for manager, roster in rosters.items():
        print(f"\n{manager}:")

        for lineup, players in roster.items():
            lineup_label = "IR" if lineup == "ir" else lineup.title()
            print(f"  {lineup_label}:")
            for player in players:
                print(
                    f"    - {player['name']} | "
                    f"{player['team']} | position {player['position']}"
                )
    print()

    week = input("What week number is it? ").strip()
    print(f"\nINFO - Week {week} selected\n")

    scoring_data = get_espn_league_data(week)
    top_scorers = build_top_scorers(scoring_data, week) if scoring_data else []
    if not top_scorers:
        print("INFO - No weekly player scores were available for the wrap\n")

    ### Injury data
    injury_data = get_injury_data()
    injury_lookup = build_injury_lookup(injury_data)

    ### Schedule data
    schedule_data = get_schedule_data(week)
    teams_playing = build_teams_playing(schedule_data)
    alerts = check_roster(
        rosters,
        injury_lookup,
        teams_playing
    )

    print("INFO - Alerts generated\n")

    ## CREATE DATA FOR WEEKLY WRAP
    wrap_data = create_weekly_wrap_data(
        alerts,
        week,
        standings,
        top_scorers,
        build_playoff_bracket(espn_data)
    )
    save_weekly_wrap(wrap_data)

    print()
    print("INFO - Creating message...\n")
    msg = create_message(alerts, week, standings)

    ## DISPLAY MESSAGE
    print("=" * 50)
    print("COPY/PASTE MESSAGE")
    print("=" * 50)
    print()
    print(msg)
    print()
    print("=" * 50)

if __name__ == "__main__":
    main()
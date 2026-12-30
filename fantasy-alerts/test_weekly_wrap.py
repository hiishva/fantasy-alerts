import unittest

from main import build_playoff_bracket, create_weekly_wrap_data


class BuildPlayoffBracketTests(unittest.TestCase):
    def test_groups_winners_bracket_matchups_into_rounds(self):
        data = {
            "teams": [
                {"id": 1, "name": "First Team"},
                {"id": 2, "name": "Second Team"},
                {"id": 3, "name": "Third Team"},
                {"id": 4, "name": "Fourth Team"},
            ],
            "schedule": [
                {
                    "matchupPeriodId": 17,
                    "playoffTierType": "WINNERS_BRACKET",
                    "home": {"teamId": 1, "totalPoints": 120.5},
                    "away": {"teamId": 2, "totalPoints": 105.0},
                    "winner": "HOME",
                },
                {
                    "matchupPeriodId": 16,
                    "playoffTierType": "WINNERS_BRACKET",
                    "home": {"teamId": 3, "totalPoints": 98.0},
                    "away": {"teamId": 4, "totalPoints": 101.0},
                    "winner": "AWAY",
                },
                {
                    "matchupPeriodId": 16,
                    "playoffTierType": "LOSERS_BRACKET",
                    "home": {"teamId": 1, "totalPoints": 0},
                    "away": {"teamId": 2, "totalPoints": 0},
                },
            ],
        }

        bracket = build_playoff_bracket(data)

        self.assertEqual([round_data["round"] for round_data in bracket], [1, 2])
        self.assertEqual(bracket[0]["matchups"][0]["homeTeam"], "Third Team")
        self.assertEqual(bracket[0]["matchups"][0]["winner"], "Fourth Team")
        self.assertEqual(bracket[1]["matchups"][0]["homePoints"], 120.5)
        self.assertEqual(bracket[1]["matchups"][0]["winner"], "First Team")

    def test_returns_empty_bracket_outside_playoffs(self):
        self.assertEqual(
            build_playoff_bracket({
                "schedule": [{
                    "matchupPeriodId": 17,
                    "playoffTierType": "NONE",
                    "home": {"teamId": 1},
                    "away": {"teamId": 2},
                }]
            }),
            []
        )

    def test_includes_bracket_in_weekly_wrap_data(self):
        bracket = [{"round": 2, "matchups": []}]

        wrap_data = create_weekly_wrap_data(
            alerts={},
            week=17,
            standings=[],
            playoff_bracket=bracket
        )

        self.assertEqual(wrap_data["playoffBracket"], bracket)


if __name__ == "__main__":
    unittest.main()

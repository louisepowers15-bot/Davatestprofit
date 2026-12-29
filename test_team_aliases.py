import unittest
import history_store


class TeamAliasTests(unittest.TestCase):
    def test_provider_names_resolve_to_same_club(self):
        pairs = [
            ("Hull", "Hull City"),
            ("Cambridge", "Cambridge United"),
            ("Leicester", "Leicester City"),
            ("Ipswich", "Ipswich Town"),
            ("Newcastle", "Newcastle United"),
            ("Norwich", "Norwich City"),
            ("Birmingham", "Birmingham City"),
            ("Cardiff", "Cardiff City"),
            ("Swansea", "Swansea City"),
            ("Stoke", "Stoke City"),
            ("Rotherham", "Rotherham United"),
            ("Preston", "Preston North End"),
            ("Oxford", "Oxford United"),
            ("Sheffield Weds", "Sheffield Wednesday"),
            ("Brighton", "Brighton & Hove Albion"),
            ("West Brom", "West Bromwich Albion"),
            ("Wolves", "Wolverhampton Wanderers"),
            ("QPR", "Queens Park Rangers"),
        ]
        for source_name, display_name in pairs:
            with self.subTest(source=source_name, display=display_name):
                self.assertEqual(history_store.norm(source_name), history_store.norm(display_name))

    def test_distinct_clubs_remain_distinct(self):
        self.assertNotEqual(history_store.norm("Hull City"), history_store.norm("Crystal Palace"))
        self.assertNotEqual(history_store.norm("Bristol City"), history_store.norm("Bristol Rovers"))
        self.assertNotEqual(history_store.norm("Manchester City"), history_store.norm("Manchester United"))


if __name__ == "__main__":
    unittest.main()

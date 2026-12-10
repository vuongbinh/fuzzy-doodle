import unittest
from predbot.statutes import ARTICLES, DRUG_THRESHOLDS, FRAMES_2017


class StatutesTest(unittest.TestCase):
    def test_supported_articles_and_groups(self):
        self.assertEqual(set(ARTICLES.keys()), {173, 249, 250, 251, 255, 260, 321, 322})
        self.assertEqual(ARTICLES[173].group, "trom")
        self.assertEqual(ARTICLES[249].group, "matuy")
        self.assertEqual(ARTICLES[260].group, "giaothong")
        self.assertEqual(ARTICLES[322].group, "danhbac")

    def test_frames_match_2017_penal_code_months(self):
        self.assertEqual(FRAMES_2017[("173", 1)], (6.0, 36.0))
        self.assertEqual(FRAMES_2017[("173", 4)], (144.0, 240.0))
        self.assertEqual(FRAMES_2017[("249", 4)], (180.0, 240.0))
        self.assertEqual(FRAMES_2017[("250", 4)], (240.0, 240.0))
        self.assertEqual(FRAMES_2017[("251", 4)], (240.0, 240.0))
        self.assertEqual(FRAMES_2017[("255", 4)], (240.0, 240.0))
        self.assertEqual(FRAMES_2017[("260", 4)], (3.0, 12.0))
        self.assertEqual(FRAMES_2017[("321", 2)], (36.0, 84.0))
        self.assertEqual(FRAMES_2017[("322", 2)], (60.0, 120.0))

    def test_life_and_death_flags_and_clause_counts(self):
        self.assertEqual(len(ARTICLES[173].clauses), 4)
        self.assertEqual(len(ARTICLES[321].clauses), 2)
        self.assertEqual(len(ARTICLES[322].clauses), 2)
        c249_4 = ARTICLES[249].clauses[3].to_dict()
        self.assertTrue(c249_4["life"])
        self.assertFalse(c249_4["death"])
        c251_4 = ARTICLES[251].clauses[3].to_dict()
        self.assertEqual((c251_4["min"], c251_4["max"], c251_4["life"], c251_4["death"]), (20, 20, True, True))
        self.assertEqual(DRUG_THRESHOLDS["heroin"], (0.1, 5, 30, 100))
        self.assertEqual(DRUG_THRESHOLDS["ketamine"], (1, 20, 100, 300))

    def test_mobile_concise_clause_descriptions_and_bilingual_fields(self):
        for art in ARTICLES.values():
            self.assertTrue(art.name["vi"] and art.name["en"] and art.name_vi)
            for idx, cl in enumerate(art.clauses, start=1):
                self.assertEqual(cl.clause, idx)
                self.assertLessEqual(len(cl.when["vi"]), 115)
                self.assertLessEqual(len(cl.when["en"]), 115)


if __name__ == "__main__":
    unittest.main()

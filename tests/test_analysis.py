import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from city_guide.analysis.pipeline import read_snapshot, prepare, hypothesis, proportions

ROOT = Path(__file__).resolve().parents[1]


class AdultAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = read_snapshot(ROOT / "data/raw/adult.zip")
        cls.frame, cls.audit = prepare(cls.raw)
        cls.result, cls.jobs, cls.table = hypothesis(cls.frame)

    def test_official_split_and_rows(self):
        self.assertEqual(self.audit["source_rows"], {"adult.data": 32561, "adult.test": 16281})
        self.assertEqual(len(self.frame), 48842)

    def test_labels_and_missing_values(self):
        self.assertEqual(set(self.frame.income), {"<=50K", ">50K"})
        self.assertEqual(self.audit["missing_occupation"], 2809)
        self.assertFalse(self.frame.income.str.endswith(".").any())

    def test_no_under40_in_primary_comparison(self):
        self.assertEqual(int(self.table.to_numpy().sum()), 37155)
        self.assertEqual(self.table.loc["40", 1], 4850)
        self.assertEqual(self.table.loc[">40", 1], 5742)
        self.assertEqual(self.audit["under_40_excluded_from_hypothesis"], 11687)

    def test_chi_square_independent_calculation(self):
        obs = self.table.to_numpy()
        expected = np.outer(obs.sum(axis=1), obs.sum(axis=0)) / obs.sum()
        self.assertAlmostEqual(float(((obs-expected)**2/expected).sum()), self.result["chi2"], places=9)
        self.assertGreater(self.result["min_expected"], 5)
        self.assertTrue(self.result["reject_h0"])

    def test_hour_bin_boundaries(self):
        sample = self.raw.iloc[:6].copy()
        sample["hours-per-week"] = ["20", "21", "39", "40", "41", "99"]
        frame, _ = prepare(sample)
        self.assertEqual(frame.hours_band.tolist(), ["1–20", "21–39", "21–39", "40", "41–49", "60–99"])

    def test_invalid_research_fields_excluded(self):
        sample = self.raw.iloc[:3].copy()
        sample["hours-per-week"] = ["?", "40.5", "40"]
        frame, audit = prepare(sample)
        self.assertEqual(len(frame), 1)
        self.assertEqual(audit["excluded_invalid_research_fields"], 2)

    def test_occupation_and_multiple_testing(self):
        self.assertEqual(len(self.jobs), 14)
        self.assertTrue((self.jobs.p_holm >= self.jobs.p_value).all())
        self.assertEqual(int(self.jobs.reject_holm.sum()), 11)
        self.assertEqual(self.jobs.set_index("occupation").loc["Armed-Forces", "test"], "Fisher")
        self.assertEqual(self.result["occupation_adjusted"]["n"], 35685)
        self.assertGreater(self.result["occupation_adjusted"]["common_odds_ratio_ci95"][0], 1)

    def test_integrity_rejects_modified_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "adult.zip"
            p.write_bytes(b"invalid")
            p.with_suffix(".json").write_text(json.dumps({"sha256": "0"*64}))
            with self.assertRaisesRegex(ValueError, "Контрольная сумма"):
                read_snapshot(p)

    def test_intervals_include_observed_shares(self):
        data = proportions(self.frame, "hours_band")
        self.assertTrue((data.ci_low <= data.share + 1e-12).all())
        self.assertTrue((data.ci_high >= data.share - 1e-12).all())


if __name__ == "__main__":
    unittest.main()

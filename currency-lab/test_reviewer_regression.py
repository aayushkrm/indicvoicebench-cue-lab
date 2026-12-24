"""Reproduce the previously frozen fictional reviewer controls, now visible regression data."""
import unittest
from pathlib import Path
from evaluate_controls import load_exact, evaluate

HERE=Path(__file__).resolve().parent
REVIEW_SHA="0f26179f7f8d6781ff073da525d45e8db047f6325e843de845eb069895da765a"
SIDE_SHA="ac13879cf9bc59796457eb3c7443f7b41b754734e68296ca49496cb89bb50929"

class ReviewerRegression(unittest.TestCase):
    def test_fictional_reviewer_labels_and_minor_units(self):
        data=load_exact(HERE/"reviewer-controls.json",REVIEW_SHA)
        sides=load_exact(HERE/"reviewer-side-values.json",SIDE_SHA)
        results=evaluate(data["cases"])
        self.assertEqual((results["n"],results["label_agreement_count"],results["decisive_count"],results["false_decisive_count"]), (60,60,32,0))
        self.assertEqual(results["matrix_expected_to_actual"],{
            "ACCEPT":{"ACCEPT":16,"REJECT":0,"ABSTAIN":0},
            "REJECT":{"ACCEPT":0,"REJECT":16,"ABSTAIN":0},
            "ABSTAIN":{"ACCEPT":0,"REJECT":0,"ABSTAIN":28}
        })
        self.assertEqual(len(sides["cases"]),60)
        counts={"numeric":0,"null":0}
        for observed,expected in zip(results["rows"],sides["cases"]):
            self.assertEqual(observed["id"],expected["id"])
            for side in ("reference","candidate"):
                v=expected[side+"_paise_if_supported"]
                parsed=observed["trace"][side]
                if v is None:
                    self.assertFalse(parsed["supported"])
                    self.assertIsNone(parsed["minor_units"])
                    counts["null"]+=1
                else:
                    self.assertIs(type(v),int)
                    self.assertTrue(parsed["supported"])
                    self.assertEqual(parsed["minor_units"],v)
                    counts["numeric"]+=1
        self.assertEqual(counts,{"numeric":93,"null":27})

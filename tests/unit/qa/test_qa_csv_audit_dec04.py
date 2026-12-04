"""
Regression tests for the 2026-12-04 qa_results.csv follow-up audit.

Three rows from the 2026-12-03 run were still handled by the wrong pattern:

#261  "If offered the role, within how many days will you be able to join?"
      was answered ``Yes``.  ``joining_date`` already owns this trigger, but its
      ``negative_patterns`` contained the bare ``"offer"`` entry, which also
      matches "**offer**ed the role" — so the join-date group disqualified
      itself and the prompt fell through to the broad
      ``yes_no_will_you_be_able_to`` ("will you be able to") yes/no group.
      Dropping the bare ``"offer"`` negative restores the ``15`` answer while
      ``"offers in hand"`` still keeps genuine offer questions away.

#287  "Have you ever heard about Sprinto before applying?" was answered
      ``LinkedIn Ad (India)`` via the ``referral_source`` group ("heard
      about").  It is a Yes/No awareness question, so
      ``heard_about_company_before_applying`` answers ``Yes`` and disqualifies
      the genuine "where/how did you hear about us" prompts.

#288  "What was the size of your last organization?" was answered ``Fiserv``
      via ``previous_employer`` ("last organization").  The existing
      ``organization_size`` group already answers ``1000+ employees``; it just
      did not own the "last organization" phrasings.  Those triggers were added
      and its priority raised above ``previous_employer``.

The tests also lock the referral-source, employer-name and offer questions so
the fixes do not steal them.
"""

import unittest
from pathlib import Path

from src.patterns.pattern_loader import load_patterns
from src.sentinel.agent import SentinelAgent

ROOT = Path(__file__).resolve().parents[3]


class TestQACSVAuditDec04(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_patterns(str(ROOT / "config" / "qa_patterns.json"))
        cls.agent = SentinelAgent()

    def setUp(self):
        self.agent._current_platform = "linkedin"

    def tearDown(self):
        self.agent._current_platform = None

    # --- #261: join-date question must not inherit the Yes/No answer ---------
    def test_join_days_question_answers_15(self):
        ans, conf = self.agent._fuzzy_match_question(
            "If offered the role, within how many days will you be able to join?"
        )
        self.assertEqual(ans, "15")
        self.assertGreaterEqual(conf, 0.95)

    def test_join_days_variants_are_numeric(self):
        for q in (
            "How soon can you join?",
            "When can you join us?",
            "Within how many days will you be able to join?",
        ):
            ans, _ = self.agent._fuzzy_match_question(q)
            # Any join window is fine as long as it is a number of days and
            # never the bare Yes/No answer the broad group would give.
            self.assertIn("15", ans, q)
            self.assertNotEqual(ans, "Yes", q)

    def test_generic_able_to_question_still_yes(self):
        ans, _ = self.agent._fuzzy_match_question(
            "Will you be able to work from office 3 days a week?"
        )
        self.assertEqual(ans, "Yes")

    def test_offers_in_hand_still_not_join_date(self):
        ans, _ = self.agent._fuzzy_match_question("Do you have any offers in hand?")
        self.assertEqual(ans, "No")

    # --- #287: awareness question is Yes/No, referral questions keep source --
    def test_heard_about_company_before_applying_is_yes(self):
        ans, conf = self.agent._fuzzy_match_question(
            "Have you ever heard about Sprinto before applying?"
        )
        self.assertEqual(ans, "Yes")
        self.assertGreaterEqual(conf, 0.9)

    def test_referral_source_questions_keep_source(self):
        ans, _ = self.agent._fuzzy_match_question("Where did you hear about this job?")
        self.assertNotEqual(ans, "Yes")
        ans2, _ = self.agent._fuzzy_match_question("How did you learn about us?")
        self.assertEqual(ans2, "LinkedIn Ad (India)")

    # --- #288: org-size question asks for headcount, not the employer name ---
    def test_last_organization_size_answers_headcount(self):
        ans, conf = self.agent._fuzzy_match_question(
            "What was the size of your last organization?"
        )
        self.assertEqual(ans, "1000+ employees")
        self.assertGreaterEqual(conf, 0.95)

    def test_employer_name_questions_unchanged(self):
        ans, _ = self.agent._fuzzy_match_question(
            "What is the name of your previous company?"
        )
        self.assertEqual(ans, "Fiserv")
        ans2, _ = self.agent._fuzzy_match_question(
            "Which company are you currently working at?"
        )
        self.assertEqual(ans2, "Everbridge")

    # --- Hirist CTC-in-Lacs rows logged at 2026-12-03 20:51 as "5" ------------
    def test_hirist_ctc_in_lacs_exact_logged_rows(self):
        """The '0 /500' suffix from Hirist's character counter must not change the answer.

        These rows were logged before commit 3e32025 added the dedicated
        current_ctc_in_lacs / expected_ctc_in_lacs groups at 2026-12-03 23:01.
        Replaying them today must yield 23 / 30, never the old '5'.
        """
        self.agent._current_platform = "hirist"
        cases = (
            ("What is your current CTC in Lacs per annum? 0 /500", "23"),
            ("What is your expected CTC in Lacs per annum? 0 /500", "30"),
        )
        for question, expected in cases:
            answer, confidence = self.agent._fuzzy_match_question(question)
            self.assertEqual(answer, expected, question)
            self.assertGreaterEqual(confidence, 0.95, question)

    # --- config-level locks --------------------------------------------------
    def test_joining_date_negative_patterns(self):
        """The bare 'offer' negative must not shadow 'offered the role'."""
        neg = self.cfg["patterns"]["joining_date"]["negative_patterns"]
        self.assertNotIn("offer", neg)
        self.assertIn("offers in hand", neg)
        self.assertIn(
            "if offered the role, within how many days will you be able to join",
            self.cfg["patterns"]["joining_date"]["patterns"],
        )

    def test_organization_size_owns_last_org_and_beats_employer(self):
        grp = self.cfg["patterns"]["organization_size"]
        self.assertEqual(grp["default"], "1000+ employees")
        self.assertIn("size of your last organization", grp["patterns"])
        self.assertGreater(
            grp["priority"], self.cfg["patterns"]["previous_employer"]["priority"]
        )

    def test_heard_about_group_present(self):
        grp = self.cfg["patterns"]["heard_about_company_before_applying"]
        self.assertEqual(grp["default"], "Yes")
        self.assertEqual(grp["input_type_defaults"]["radio"], "Yes")

    def test_no_duplicate_trigger_groups_for_fixes(self):
        """Each fix trigger must have exactly one owning group."""
        triggers = (
            "if offered the role, within how many days will you be able to join",
            "have you ever heard about",
            "size of your last organization",
        )
        owners = {}
        for pid, data in self.cfg["patterns"].items():
            for trig in data.get("patterns", []):
                owners.setdefault(trig, set()).add(pid)
        for trig in triggers:
            self.assertEqual(len(owners.get(trig, set())), 1, (trig, owners.get(trig)))


if __name__ == "__main__":
    unittest.main()
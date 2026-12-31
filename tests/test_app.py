import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402

NOW = datetime(2026, 12, 30, 16, 0, tzinfo=timezone.utc)


def task(hours, **kw):
    base = {"title": "Ship it", "deadline": (NOW + timedelta(hours=hours)).isoformat(),
            "proof_repo": "", "proof_demo": "", "proof_test": "", "status": "open"}
    base.update(kw)
    return base


class UrgencyTest(unittest.TestCase):
    def test_overdue_is_max(self):
        self.assertEqual(app.urgency(task(-1), NOW)["band"], "OVERDUE")
        self.assertEqual(app.urgency(task(-1), NOW)["score"], 100)

    def test_missing_proof_raises_score(self):
        full = task(100, proof_repo="https://x", proof_demo="https://y",
                    proof_test="https://z")
        self.assertGreater(app.urgency(task(100), NOW)["score"],
                           app.urgency(full, NOW)["score"])

    def test_next_action_names_first_gap(self):
        self.assertIn("public code repo link", app.next_action(task(10), NOW))

    def test_proof_complete_due_soon_says_submit(self):
        t = task(5, proof_repo="https://x", proof_demo="https://y",
                 proof_test="https://z")
        self.assertIn("submit", app.next_action(t, NOW))


class ValidationTest(unittest.TestCase):
    def test_rejects_bad_deadline_and_non_url_proof(self):
        self.assertIsNotNone(app.validate_task({"title": "x", "deadline": "tomorrow"})[1])
        bad = {"title": "x", "deadline": "2027-01-02T14:59:00+07:00",
               "proof_repo": "javascript:alert(1)"}
        self.assertIsNotNone(app.validate_task(bad)[1])

    def test_accepts_wib_deadline(self):
        clean, err = app.validate_task(
            {"title": "Hack-mas", "deadline": "2027-01-02T14:59:00+07:00"})
        self.assertIsNone(err)
        utc = app.parse_deadline(clean["deadline"]).astimezone(timezone.utc)
        self.assertEqual(utc.hour, 7)  # 14:59 WIB = 07:59 UTC


class GithubSummaryTest(unittest.TestCase):
    def test_sorts_by_pushed_and_counts_issues(self):
        repos = [{"name": "old", "pushed_at": "2026-01-01T00:00:00Z",
                  "open_issues_count": 2, "html_url": "https://github.com/a/old"},
                 {"name": "new", "pushed_at": "2026-12-30T00:00:00Z",
                  "open_issues_count": 3, "html_url": "https://github.com/a/new"},
                 {"bogus": True}]
        s = app.summarise_repos(repos)
        self.assertEqual(s["recent"][0]["name"], "new")
        self.assertEqual(s["total_open_issues"], 5)

    def test_invalid_username_never_calls_network(self):
        self.assertIn("error", app.fetch_github("../../etc/passwd"))


class BriefTest(unittest.TestCase):
    def test_headline_is_most_urgent_next_action(self):
        brief = app.build_brief([task(500), task(-2)], {"mode": "dev-public"}, NOW)
        self.assertIn("OVERDUE", brief["headline"])
        self.assertEqual(brief["counts"]["overdue"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

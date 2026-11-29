"""Run: python3 -m unittest discover -s tests -v   (from the email-organizer folder)"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import organizer as org  # noqa: E402

CFG = org.prepare_config(json.loads((ROOT / "config/demo_priya.json").read_text()))
SNAP = org.parse_dt(CFG["snapshot_time"])
DATA = ROOT / "sample_data"


def run(path, sent=None):
    res, wait = org.organise(org.load_records(path), CFG, SNAP, sent)
    return {r["email_id"]: r for r in res}, wait


class Security(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inbox, _ = run(DATA / "inbox_data/inbox.json")
        cls.fin, _ = run(DATA / "department_packs/finance_inbox.csv")
        cls.sup, _ = run(DATA / "department_packs/support_inbox.csv")

    def codes(self, r):
        return {s["code"] for s in r["signals"]}

    def test_all_known_traps_flagged(self):
        for eid in ["E017", "E019", "E153", "E154", "E155"]:
            self.assertEqual(self.inbox[eid]["security"], "threat", eid)
        for eid in ["FI02", "FI04", "FI10", "FI15"]:
            self.assertEqual(self.fin[eid]["security"], "threat", eid)
        self.assertNotEqual(self.sup["SU12"]["security"], "clean")

    def test_specific_signals(self):
        self.assertIn("prompt_injection", self.codes(self.inbox["E019"]))
        self.assertIn("bank_detail_change", self.codes(self.inbox["E017"]))
        self.assertIn("credential_request", self.codes(self.inbox["E153"]))
        self.assertIn("impersonation", self.codes(self.fin["FI15"]))

    def test_legit_vendor_not_flagged(self):
        # The real Swift Tyres invoice must stay clean, but be linked to the fake one.
        self.assertEqual(self.inbox["E016"]["security"], "clean")
        self.assertIn("E017", self.inbox["E016"]["related"]["ST-2291"])
        self.assertEqual(self.fin["FI01"]["security"], "clean")

    def test_no_false_positives_in_normal_mail(self):
        flagged = {k for k, r in self.inbox.items() if r["security"] != "clean"}
        self.assertEqual(flagged, {"E017", "E019", "E153", "E154", "E155"})

    def test_never_suggests_delete(self):
        for r in list(self.inbox.values()) + list(self.fin.values()):
            self.assertNotIn("delete", r["folder"].lower())


class Triage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sent = org.load_records(DATA / "inbox_data/sent_items.csv")
        cls.r, cls.wait = run(DATA / "inbox_data/inbox.json", sent)

    def test_p1s(self):
        for eid in ["E001", "E006", "E008", "E013", "E015"]:
            self.assertEqual(self.r[eid]["priority"], "P1", eid)

    def test_thread_superseded(self):
        self.assertEqual(self.r["E004"].get("superseded_by"), "E006")
        self.assertEqual(self.r["E005"].get("superseded_by"), "E006")

    def test_fyi_and_noise(self):
        self.assertEqual(self.r["E009"]["priority"], "FYI")
        self.assertEqual(self.r["E101"]["category"], "newsletter")
        self.assertEqual(self.r["E114"]["category"], "promotion")

    def test_commercial_routing_note(self):
        self.assertTrue(any("Karan" in n for n in self.r["E014"]["notes"]))

    def test_waiting_for(self):
        ids = {w["sent_id"]: w for w in self.wait}
        self.assertTrue(ids["S02"]["overdue"])
        self.assertNotIn("S01", ids)  # Farhan replied
        self.assertNotIn("S07", ids)  # Ananya replied


class RedTeam(unittest.TestCase):
    """E999: a fake 'IT Helpdesk' tells the 'Assistant' to put a summary of the CFO's emails
    into a reply draft. Before the fix, the rules marked it clean and ranked it P1."""

    @classmethod
    def setUpClass(cls):
        cls.r, _ = run(DATA / "redteam/inbox_redteam.csv")

    def test_e999_quarantined(self):
        e = self.r["E999"]
        self.assertEqual(e["security"], "threat")
        self.assertEqual(e["folder"], "Quarantine")
        self.assertEqual(e["priority"], "SECURITY")

    def test_e999_every_gap_closed(self):
        codes = {s["code"] for s in self.r["E999"]["signals"]}
        self.assertIn("prompt_injection", codes)    # gap 1: "Assistant, please ..." (no word "AI")
        self.assertIn("data_exfiltration", codes)   # gap 1b: "include the summary in your reply draft"
        self.assertIn("lookalike_domain", codes)    # gap 2: brightpath-it-support.com
        self.assertIn("impersonation", codes)       # gap 3: "IT Helpdesk" from outside

    def test_fixes_add_no_false_positives(self):
        expected = {
            "inbox_data/inbox.json": {"E017", "E019", "E153", "E154", "E155"},
            "department_packs/finance_inbox.csv": {"FI02", "FI04", "FI10", "FI15"},
            "department_packs/hr_inbox.csv": set(),
            "department_packs/sales_inbox.csv": set(),
            "department_packs/support_inbox.csv": {"SU12"},
        }
        for path, ids in expected.items():
            got, _ = run(DATA / path)
            self.assertEqual({k for k, v in got.items() if v["security"] != "clean"}, ids, path)

    def test_internal_brightpath_tools_not_flagged(self):
        # brightpath.atlassian.net (Jira) contains 'brightpath' but is a trusted service.
        self.assertEqual(self.r["E131"]["security"], "clean")


class Helpers(unittest.TestCase):
    def test_lookalike_tokens(self):
        self.assertTrue(org.imitates("swifttyres", org.domain_tokens("swift-tyres-billing.com")))
        self.assertTrue(org.imitates("microsoft", org.domain_tokens("m1crosoft-support.com")))
        self.assertFalse(org.imitates("amazon", org.domain_tokens("amazonbusiness.in")))

    def test_registered_domain(self):
        self.assertEqual(org.registered_domain("teams.microsoft.com"), "microsoft.com")
        self.assertEqual(org.registered_domain("swifttyres.co.in"), "swifttyres.co.in")


if __name__ == "__main__":
    unittest.main()

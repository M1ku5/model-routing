"""Testy route.py i candidates.py: python3 -I -m unittest discover -s skills/model-routing/tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")
sys.path.insert(0, SCRIPTS)
import route  # noqa: E402
import candidates  # noqa: E402


def row(slug, variant, intel, tokens, price_out, **extra):
    return {"slug": slug, "variant": variant, "source": "test",
            "metrics": {"intelligence": intel, "output_tokens_m": tokens, "price_out": price_out, **extra}}


SNAP = {"fetched_at": "2026-12-04T00:00:00Z", "sources": [], "rows": [
    row("big", "max", 60, 200, 20, terminalbench=60),
    row("big", "high", 52, 56, 20),
    row("small", "xhigh", 35, 150, 0.5),
    row("small", "max", 37, 300, 0.5, terminalbench=33),
    row("rival", "high", 55, 22, 10),
    row("rival", "max", 57, 60, 10, terminalbench=60),
]}


def cand(provider, slug, variant, family):
    return {"provider": provider, "model": slug, "effort": variant, "slug": slug, "variant": variant, "family": family}


CANDS = [cand("a", "big", "max", "A"), cand("a", "big", "high", "A"), cand("a", "small", "xhigh", "A"),
         cand("a", "small", "max", "A"), cand("o", "rival", "high", "O"), cand("o", "rival", "max", "O")]
CLASSES = {
    "hard": {"specialty": [], "specialty_weight": 0, "min_quality_ratio": 0.95},
    "simple": {"specialty": [], "specialty_weight": 0, "min_quality_ratio": 0.6},
    "review": {"specialty": [], "specialty_weight": 0, "min_quality_ratio": 0.9, "cross_family": True},
}


class RouteTest(unittest.TestCase):
    def run_route(self, policy):
        rows, _, _ = route.merge_snapshots([SNAP])
        return route.route(rows, CANDS, policy, CLASSES)

    def test_cheapest_above_threshold(self):
        res, _ = self.run_route({})
        # próg hard = 0.95 × 60 = 57 → big max (koszt 4000) i rival max (600): wygrywa tańszy
        self.assertEqual(res["hard"]["primary"]["model"], "rival")
        self.assertEqual(res["hard"]["primary"]["variant"], "max")
        # simple: próg 36 → small xhigh (35) odpada, small max (37, koszt 150) tańszy od rival high (220)
        self.assertEqual((res["simple"]["primary"]["model"], res["simple"]["primary"]["variant"]), ("small", "max"))

    def test_primary_family_and_fallback(self):
        res, _ = self.run_route({"primary_family": "A"})
        self.assertEqual(res["hard"]["primary"]["model"], "big")
        self.assertEqual(res["hard"]["fallback"]["family"], "O")
        self.assertEqual(res["hard"]["unconstrained"]["model"], "rival")

    def test_fallback_below_threshold_is_flagged(self):
        res, _ = self.run_route({})
        # hard: pierwszy wybór rival (O); w rodzinie A big max (60) spełnia próg, więc zapas bez uwagi
        self.assertEqual(res["hard"]["fallback"]["model"], "big")
        res, _ = self.run_route({"banned_efforts": ["max"]})
        # bez max: A ma tylko big high (52) < próg 0.95 × 55 → zapas poniżej progu z uwagą
        self.assertEqual(res["hard"]["fallback"]["model"], "big")
        self.assertTrue(any("poniżej progu" in n for n in res["hard"]["notes"]))

    def test_pins_override_and_explain(self):
        pins = {"hard": {"primary": {"provider": "a", "model": "big", "effort": "high"}},
                "review": {"A": {"provider": "o", "model": "rival", "effort": "high"}}}
        res, _ = self.run_route({"pins": pins})
        self.assertEqual((res["hard"]["primary"]["model"], res["hard"]["primary"]["effort"]), ("big", "high"))
        self.assertTrue(res["hard"]["primary"]["pinned"])
        self.assertEqual(res["hard"]["unconstrained"]["model"], "rival")
        self.assertTrue(any("benchmark wskazuje" in n for n in res["hard"]["notes"]))
        self.assertTrue(res["review"]["by_author_family"]["A"]["pinned"])

    def test_pin_on_banned_candidate_is_reported(self):
        res, _ = self.run_route({"banned_efforts": ["max"], "pins": {"hard": {"primary": {"provider": "a", "model": "big", "effort": "max"}}}})
        self.assertIsNone(res["hard"]["primary"]["quality"])
        self.assertTrue(any("zakazany" in n for n in res["hard"]["notes"]))

    def test_subscription_cost_changes_pick(self):
        # bez subskrypcji hard → rival max (600 < 4000); gdy plan A jest 10× większy: big max 4000/100=40 < rival 600/10=60
        res, _ = self.run_route({"subscriptions": {"a": {"usd_month": 100}, "o": {"usd_month": 10}}})
        self.assertEqual(res["hard"]["primary"]["model"], "big")
        self.assertEqual(res["hard"]["primary"]["cost"], 40.0)
        self.assertEqual(res["hard"]["primary"]["cost_usd"], 4000.0)

    def test_review_is_cross_family(self):
        res, _ = self.run_route({})
        by = res["review"]["by_author_family"]
        self.assertEqual(by["A"]["family"], "O")
        self.assertEqual(by["O"]["family"], "A")

    def test_policy_bans(self):
        res, skipped = self.run_route({"banned_efforts": ["max"], "primary_family": "A"})
        self.assertNotEqual(res["hard"]["primary"]["variant"], "max")
        self.assertTrue(any(s["reason"] == "wysiłek zakazany polityką" for s in skipped))

    def test_specialty_transfers_to_variants(self):
        rows, _, _ = route.merge_snapshots([SNAP])
        mult = route.specialty_multipliers(rows, {"big", "small", "rival"}, ["terminalbench"])
        self.assertGreater(mult["big"], mult["small"])
        self.assertAlmostEqual(sum(mult.values()) / len(mult), 1.0)

    def test_later_snapshot_wins_non_null(self):
        later = {"rows": [{"slug": "big", "variant": "high", "source": "b", "metrics": {"intelligence": 53, "price_out": None}}]}
        rows, _, _ = route.merge_snapshots([SNAP, later])
        m = rows[("big", "high")]["metrics"]
        self.assertEqual(m["intelligence"], 53)
        self.assertEqual(m["price_out"], 20)

    def test_cli_writes_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            p = lambda n: os.path.join(d, n)
            json.dump(SNAP, open(p("s.json"), "w"))
            json.dump({"candidates": CANDS}, open(p("c.json"), "w"))
            json.dump({"primary_family": "A"}, open(p("pol.json"), "w"))
            json.dump(CLASSES, open(p("cls.json"), "w"))
            subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "route.py"), "--snapshot", p("s.json"),
                            "--candidates", p("c.json"), "--policy", p("pol.json"), "--classes", p("cls.json"),
                            "--out-json", p("r.json"), "--out-md", p("r.md")], check=True, capture_output=True)
            doc = json.load(open(p("r.json")))
            self.assertIn("hard:", doc["summary"])
            self.assertIn("Artificial Analysis", open(p("r.md")).read())


class CandidatesTest(unittest.TestCase):
    def test_expands_efforts_and_guesses(self):
        caps = {"providers": [
            {"providerInstanceId": "codex", "canRunChildTask": True, "models": [
                {"id": "gpt-6.2-sol", "options": [{"id": "reasoningEffort", "values": ["low", "high", "ultra"]}]}]},
            {"providerInstanceId": "cursor", "canRunChildTask": False, "models": [{"id": "x"}]},
            {"providerInstanceId": "opencode", "canRunChildTask": True, "models": [{"id": "ollama/gpt-oss:20b"}]},
        ]}
        with tempfile.TemporaryDirectory() as d:
            cp, op = os.path.join(d, "caps.json"), os.path.join(d, "out.json")
            json.dump(caps, open(cp, "w"))
            candidates.main(["--capabilities", cp, "--out", op])
            out = json.load(open(op))["candidates"]
        sol = [c for c in out if c["model"] == "gpt-6.2-sol"]
        self.assertEqual([c["effort"] for c in sol], ["low", "high"])
        self.assertEqual(sol[0]["slug"], "gpt-6-2-sol")
        self.assertEqual(sol[0]["family"], "openai")
        oss = [c for c in out if c["provider"] == "opencode"][0]
        self.assertEqual((oss["slug"], oss["variant"], oss["family"]), ("gpt-oss", "default", "openai"))
        self.assertFalse(any(c["provider"] == "cursor" for c in out))


if __name__ == "__main__":
    unittest.main()

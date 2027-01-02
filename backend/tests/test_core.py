import json, os, pathlib, sys, unittest
from unittest import mock
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import pipeline, metrics, providers
from core.dosing import parse_frequency as f, parse_duration_days as days

DEMO = json.loads((ROOT / "sample" / "demo.json").read_text("utf-8"))


class Dosing(unittest.TestCase):
    def test_counts(self):
        for raw, q, times, units in [("1-0-1", None, 2, 2), ("1+0+1", None, 2, 2), ("½-0-½", None, 2, 1),
                ("১+০+১", None, 2, 2), ("1-1-1-1", None, 4, 4), ("BD", "2 tabs", 2, 4), ("b.i.d.", "1", 2, 2),
                ("TDS", "", 3, None), ("q8h", "1 tab", 3, 3), ("HS", "1 tab", 1, 1), ("once daily", "1", 1, 1)]:
            with self.subTest(raw=raw):
                d = f(raw, q)
                self.assertEqual((d["times_per_day"], d["units_per_day"]), (times, units))

    def test_not_daily_or_unknown(self):
        for raw in ("once a week", "alternate days", "SOS"):
            self.assertIsNone(f(raw)["times_per_day"], raw)
        for raw in ("", "OD BD", "q5h", "2 BD then OD", "as directed", "twice a week", "once a month", "1-0-1 weekly",
                    "OD on Sundays", "once in 15 days"):
            self.assertEqual(f(raw)["status"], "unparsed", raw)

    def test_duration(self):
        self.assertEqual([days("x 5 days"), days("2/52"), days("1 month"), days("")], [5, 14, 30, None])


class Safety(unittest.TestCase):
    def run_meds(self, text, *meds, age="30"):
        return pipeline.build({"patient": {"age": age}, "medications": list(meds)}, text, "domain")

    def test_demo(self):
        r = pipeline.build(DEMO["model_output"], DEMO["transcript"], "domain")
        self.assertEqual(r["pills_per_day"], 7)
        self.assertTrue(any("paracetamol appears" in x["text"] for x in r["flags"]))

    def test_invented_medicine_is_withheld(self):
        r = self.run_meds("Tab Dolo 650 1-0-1", {"name": "Warfarin", "frequency_raw": "1-0-1"})
        self.assertTrue(r["medications"][0]["withheld"])
        self.assertEqual(r["pills_per_day"], 0)

    def test_invented_frequency_removed(self):
        r = self.run_meds("Tab Dolo 650", {"name": "Tab Dolo 650", "frequency_raw": "1-1-1"})
        self.assertIsNone(r["medications"][0]["dose"]["times_per_day"])

    def test_over_limit_and_child(self):
        r = self.run_meds("Tab Dolo 650 3-3-3", {"name": "Tab Dolo 650", "form": "tablet", "frequency_raw": "3-3-3"}, age="6 months")
        self.assertEqual([x["level"] for x in r["flags"]], ["danger", "warn"])


class Timing(unittest.TestCase):
    def test_slots_and_two_sedatives(self):
        text = "Cap. Rozad 1 OD AC 7 AM\nT. Ambulox 1 BD\nT. Petril Plus 1 OD HS\nT. Ezopet. 40 1 OD 6 PM"
        m = lambda n, f, i="": {"name": n, "form": "tablet", "dose_qty": "1", "frequency_raw": f, "instructions_raw": i}
        r = pipeline.build({"patient": {"age": "38"}, "medications": [m("Rozad", "OD", "AC 7 AM"), m("T. Ambulox", "BD"),
                            m("T. Petril Plus", "OD", "HS"), m("T. Ezopet. 40", "OD", "6 PM")]}, text, "domain")
        self.assertEqual([list(x["dose"]["schedule"]) for x in r["medications"]],
                         [["morning"], ["morning", "night"], ["night"], ["evening"]])
        self.assertTrue(any("benzodiazepine" in f["text"] for f in r["flags"]))


class Metrics(unittest.TestCase):
    def test_perfect_and_extra(self):
        gold = {"medications": [{"name": "Dolo", "frequency_raw": "BD"}]}
        self.assertEqual(metrics.summarise([metrics.score_case({"medications": [{"name": "Tab Dolo 650", "frequency_raw": "b.i.d"}]}, gold)])["f1"], 1)
        s = metrics.summarise([metrics.score_case({"medications": gold["medications"] + [{"name": "Warfarin"}]}, gold)])
        self.assertEqual((s["hallucinated_medicines"], s["exact_match"], s["recall"]), (0.5, 0, 1))


class Differences(unittest.TestCase):
    def test_lists_wrong_missed_and_extra(self):
        gold = {"medications": [{"name": "Dolo", "frequency_raw": "BD"}, {"name": "Pan"}]}
        pred = {"medications": [{"name": "Dolo", "frequency_raw": "TDS"}, {"name": "Warfarin"}]}
        self.assertEqual([d[1:] for d in metrics.differences(pred, gold)],
                         [["frequency", "BD", "TDS"], ["whole medicine", "(not in your answers)", "Warfarin"], ["whole medicine", "Pan", "(missed)"]])


class Pooling(unittest.TestCase):
    def test_merges_equal_values(self):
        a = {"medications": [{"name": "Tab Dolo", "frequency_raw": "BD"}]}
        b = {"medications": [{"name": "Dolo", "frequency_raw": "b.i.d"}, {"name": "Warfarin"}]}
        out = metrics.pool([a, b])
        self.assertEqual([len(out), out[0]["frequency"]], [2, ["BD"]])


class Fallback(unittest.TestCase):
    def test_next_model_on_quota_and_pin_is_respected(self):
        def fake(settings, prompt, image=None):
            if settings["model"] == "a":
                raise providers.ProviderError("limit per day", 429, True)
            return "ok " + settings["model"]
        providers._cooling.clear()
        with mock.patch.object(providers, "_call", fake), mock.patch.dict(os.environ, {"GEMINI_MODELS": "a,b"}):
            s = {"provider": "gemini", "model": ""}
            self.assertEqual((providers.complete(s, "x"), s["used"]), ("ok b", ["b"]))
            with self.assertRaises(providers.ProviderError):
                providers.complete({"provider": "gemini", "model": "a"}, "x")
        providers._cooling.clear()


if __name__ == "__main__":
    unittest.main()

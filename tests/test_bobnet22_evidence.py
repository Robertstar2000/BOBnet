"""Public wiki and scan APIs, with exact SQLite provenance assertions."""
import sqlite3

from utils import cognition as loop, memory_store as store, wiki
if __package__:
    from .bobnet22_case import ACTOR, Journal, OTHER, PROJECT
else:
    from bobnet22_case import ACTOR, Journal, OTHER, PROJECT


class Evidence(Journal):
    def test_equivalent_quantities_create_no_objective(self):
        self.page("Nominal", """Claim: Probe   mass = 2.00 kg
Claim: probe length = 0.298 m
Claim: chamber pressure = 0.000610 MPa""")
        self.page("Drawing", """CLAIM: probe mass = 2,000 g
Claim: probe length = 29.8 cm
Claim: chamber pressure = 0.61 kPa""")
        self.page("Instrument", """Claim: probe mass = 2000000 mg
Claim: probe length = 298 mm
Claim: chamber pressure = 610 Pa""")
        self.assertEqual(self.scan(), [])
        self.assertEqual(self.sql("SELECT count(*) FROM objectives"), [(0,)])

    def test_real_difference_keeps_original_values_and_sources(self):
        p = self.page("Drawing", "Claim: A probe MASS = 2 kg")
        q = self.page("Scale", "claim: A  probe mass = 2,001 g")
        item = self.one("Conflict")
        self.assertEqual(item["goal"], "Reconcile a probe mass")
        self.assertCountEqual(item["evidence"], [
            dict(ref=f"P{p}", value="2 kg", source="Spec Drawing"),
            dict(ref=f"P{q}", value="2,001 g", source="Spec Scale")])
        self.assertIsNone(item["action"])
        again = self.one("Conflict")
        self.assertEqual((again["id"], again["first_cycle"]), (item["id"], item["first_cycle"]))
        self.assertGreater(again["last_cycle"], item["last_cycle"])

    def test_incompatible_dimensions_do_not_collapse(self):
        self.page("Mass", "Claim: reading = 1 kg")
        self.page("Length", "Claim: reading = 1 m")
        self.one("Conflict")

    def test_explicit_variant_keys_separate_and_detect_within_variant(self):
        a = self.page("Precursor", "Claim: A probe count = 3")
        self.page("Main", "Claim: B probe count = 7")
        self.assertEqual(self.scan(), [])
        b = self.page("Precursor update", "Claim: A probe count = 4")
        self.assertEqual({r["ref"] for r in self.one("Conflict")["evidence"]},
                         {f"P{a}", f"P{b}"})

    def test_project_isolation_in_scan_and_history(self):
        self.page("Carrier", "Claim: probes = 3")
        self.page("Carrier", "Claim: probes = 7\nClaim: battery = ?", project=OTHER)
        self.assertEqual(self.scan(), [])
        self.assertEqual([q["kind"] for q in self.scan(OTHER)], ["Gap"])
        self.assertFalse(loop.queue(self.db, PROJECT))
        self.assertFalse(store.history(self.db, PROJECT))

    def test_revision_archive_and_historical_citations(self):
        self.page("Design", "Claim: length = 298 mm")
        old = self.page("Sheet", "Claim: length = 200 mm")
        conflict = self.one("Conflict")
        new = self.page("Sheet", "Claim: length = 29.8 cm", previous=old)
        self.assertFalse(loop.queue(self.db, PROJECT, fresh=True))
        self.assertEqual(self.scan(), [])
        self.assertEqual(self.sql("SELECT active FROM objectives WHERE id=?", conflict["id"]), [(0,)])
        self.page("Sheet", "Claim: length = ?", previous=new, archive=True)
        self.assertEqual(self.scan(), [])
        self.assertEqual([p["title"] for p in wiki.search(self.db, PROJECT)], ["Design"])
        self.assertEqual(self.sql("SELECT body FROM pages WHERE id=?", old), [("Claim: length = 200 mm",)])
        edges = wiki.neighborhood(self.db, PROJECT, f"P{old}")
        self.assertIn((f"P{new}", "revises", f"P{old}"),
                      [(e["src"], e["relation"], e["dst"]) for e in edges])

    def test_linked_stale_evidence_drops_and_cited_run_needs_retest(self):
        source = self.page("Calibration", "Scale certificate 1")
        self.page("Measurement", "Claim: count = 4", targets=[source])
        self.page("Baseline", "Claim: count = 3")
        page = next(p for p in wiki.search(self.db, PROJECT) if p["id"] == source)
        run = store.save(self.db, PROJECT, None, self.draft(page=page))
        self.adopt(run)
        self.one("Conflict")
        self.page("Calibration", "Scale certificate 2", previous=source)
        self.assertEqual([e["ref"] for e in self.one("Retest")["evidence"]], [f"R{run}"])
        self.assertFalse(store.recall(self.db, PROJECT, "Carrier"))
        with self.assertRaises(ValueError):
            self.adopt(run)

    def test_blank_and_question_mark_are_explicit_gaps(self):
        p = self.page("Unknowns", "Claim: power = ?\nClaim: margin =   \nTemperature unknown.")
        items = self.scan()
        self.assertCountEqual([(q["kind"], q["goal"], q["evidence"][0]["value"]) for q in items],
                              [("Gap", "Establish power", "?"), ("Gap", "Establish margin", "")])
        self.assertTrue(all(q["evidence"][0]["ref"] == f"P{p}" and q["test"] for q in items))
        self.page("Unknowns", "Claim: power = 5 W\nClaim: margin = 0.2", previous=p)
        self.assertEqual(self.scan(), [])

    def test_no_inference_from_free_prose(self):
        self.page("Notes", "We do not know the battery mass. Probe mass 2 kg.")
        self.page("Meeting", "Probe mass 3 kg.\nClaim: no delimiter\nClaim: = ?")
        self.assertEqual(self.scan(), [])

    def test_conflict_takes_precedence_and_preserves_unknown(self):
        for name, value in (("A", "?"), ("B", "3"), ("C", "4")):
            self.page(name, "Claim: probe count = " + value)
        self.assertCountEqual([e["value"] for e in self.one("Conflict")["evidence"]], ["?", "3", "4"])

    def test_resolution_retires_on_new_source_without_erasing_history(self):
        a = self.page("Baseline", "Claim: probes = 3")
        b = self.page("Review", "Claim: probes = 4")
        q = self.decide(self.one("Conflict"), "Resolve", "Baseline controls")
        self.assertCountEqual(self.sql("SELECT dst FROM links WHERE src=?", q["page"]), [(a,), (b,)])
        self.assertEqual(self.one("Conflict")["action"], "Resolve")
        self.page("Review", "Claim: probes = 3", previous=b)
        self.assertNotIn(q["page"], [p["id"] for p in wiki.search(self.db, PROJECT)])
        self.assertEqual(self.scan(), [])
        self.assertEqual(self.sql("SELECT archived FROM pages WHERE previous=?", q["page"]), [(1,)])
        self.assertEqual(self.sql("SELECT action,page FROM rulings"), [("Resolve", q["page"])])

    def test_failed_check_retest_replaced_by_corrected_child(self):
        r = store.save(self.db, PROJECT, None, self.draft(items="6", limit="5"))
        self.assertEqual(self.one("Retest")["evidence"][0]["failed"], ["Budget within limit"])
        with self.assertRaises(ValueError):
            self.adopt(r)
        child = store.save(self.db, PROJECT, r, self.draft(items="4", limit="5"))
        self.adopt(child)
        self.assertEqual(self.scan(), [])
        store.review(self.db, PROJECT, child, "Withdraw", "Rejected revision", ACTOR)
        self.assertEqual(self.one("Retest")["evidence"][0]["ref"], f"R{r}")

    def test_same_page_conflict_resolves_with_one_link(self):
        p = self.page("Combined", "Claim: mass = 2 kg\nClaim: mass = 2100 g")
        q = self.one("Conflict")
        self.assertCountEqual([r["value"] for r in q["evidence"]], ["2 kg", "2100 g"])
        try:
            decided = self.decide(q, "Resolve", "Use 2 kg per accepted row")
        except sqlite3.IntegrityError as exc:
            self.assertEqual(self.sql("SELECT count(*) FROM pages"), [(1,)])
            self.assertEqual(self.sql("SELECT count(*) FROM rulings"), [(0,)])
            self.assertEqual(self.sql("SELECT count(*) FROM links"), [(0,)])
            self.fail(f"Resolve rolled back all writes for two claims on P{p}: {exc}")
        self.assertEqual(self.sql("SELECT dst FROM links WHERE src=?", decided["page"]), [(p,)])

    def test_decimal_pressure_difference_is_not_rounded_away(self):
        self.page("One", "Claim: pressure = 610 Pa")
        self.page("Two", "Claim: pressure = 0.610000000001 kPa")
        self.one("Conflict")

    def test_mixed_review_feedback_retires_on_withdrawal(self):
        origin = store.save(self.db, PROJECT, None, self.draft())
        self.adopt(origin)
        lesson = store.history(self.db, PROJECT)[0]["seq"]
        for vote in (1, -1):
            run = store.save(self.db, PROJECT, None, self.draft())
            store.review(self.db, PROJECT, run, "Revise", "Recheck fixture", ACTOR, {lesson: vote})
        mixed = [q for q in self.scan() if q["kind"] == "Mixed feedback"]
        self.assertEqual(len(mixed), 1)
        self.assertEqual(len(mixed[0]["evidence"]), 2)
        store.review(self.db, PROJECT, run, "Withdraw", "Remove example", ACTOR)
        self.assertNotIn("Mixed feedback", [q["kind"] for q in self.scan()])
        self.assertEqual(self.sql("SELECT count(*) FROM lesson_feedback"), [(2,)])

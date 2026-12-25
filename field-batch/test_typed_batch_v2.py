"""Explicit version-2 transport, compatibility and fixed-source regressions; invented text only."""
import copy
from collections import Counter
from datetime import date
import hashlib
import itertools
import json
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

import typed_batch as v1
import typed_batch_v2 as v2

ROOT = Path(__file__).absolute().parents[1]
NUM = "The booking fee is INR 42.01."
WORD = "The booking fee is forty-two Indian rupees and one paisa."
CLOCK = "कार्यशाला का आरंभ समय [h23]: १०:१५।"
CLOCK_ALT = "कार्यशाला का आरंभ समय [h12]: 10:15 am।"
DATE = "Workshop enrollment date [DMY]: 03/04/2027."
DATE_ALT = "Workshop enrollment date [MDY]: 04-03-2027."
DATE_VALUE = [2027, 4, 3]
PINS = {
    "numeric": ("currency-lab/inr_comparator.py", "270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733"),
    "words": ("currency-words/inr_words.py", "6466f7608b2d525183c965fbf6db21d764e09932a19919ceaa3a3dc49fceab5b"),
    "clock": ("hindi-clock/hindi_clock.py", "6a9929b113dd454665782cb62dcbf7a60e878f572aeec04c991c1752fbe2fd10"),
    "bridge": ("currency-words/reference/inr_comparator.py", "270385a1a870a0bc56d2018a4baee4fe14e8633bf8a38c852ba4c42a9884b733"),
    "date": ("civil-date/civil_date.py", "27a8ba42eb58053b72b23d553f8bf9b6da72757d60a655a8ea4a24ea25a90336"),
}
ROUTES = ("inr_numeric", "inr_words", "inr_numeric_to_words", "hindi_tagged_clock", "civil_date")
DECISIONS = ("ACCEPT", "REJECT", "ABSTAIN")


def row(rid="opaque", route="inr_numeric", reference=NUM, candidate=NUM, **extra):
    return dict(id=rid, route=route, reference=reference, candidate=candidate, **extra)


def date_row(rid="date", reference=DATE, candidate=DATE_ALT, stipulated_date=None):
    return row(rid, "civil_date", reference, candidate,
               stipulated_date=DATE_VALUE.copy() if stipulated_date is None else stipulated_date)


def envelope(*rows, version=2):
    return {"schema": "cue-lab-typed-batch-input/" + str(version), "rows": list(rows)}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def direct_modules():
    # Independent direct invocation of the unchanged exact published sources.
    modules = {}
    for key, (relative, expected) in PINS.items():
        path = ROOT / relative
        assert digest(path.read_bytes()) == expected
        if key != "bridge":
            modules[key] = runpy.run_path(str(path))["compare"]
    return modules


def direct_trace(r, modules):
    route = r["route"]
    a, b = r["reference"], r["candidate"]
    if route == "inr_numeric":
        return modules["numeric"](a, b)
    if route == "inr_words":
        return modules["words"](a, b, mode="words")
    if route == "inr_numeric_to_words":
        return modules["words"](a, b, mode="numeric_reference_to_words")
    if route == "hindi_tagged_clock":
        return modules["clock"](a, b, stipulated_minute=r["stipulated_minute"])
    if route == "civil_date":
        return modules["date"](a, b, stipulated_date=r["stipulated_date"])
    raise AssertionError("unexpected fixture route")


def expected_report(rows, modules):
    counts = {route: dict.fromkeys(DECISIONS, 0) for route in ROUTES}
    traces = []
    for r in rows:
        trace = direct_trace(r, modules)
        counts[r["route"]][trace["decision"]] += 1
        traces.append({"id": r["id"], "route": r["route"], "comparison": trace})
    return {"schema": "cue-lab-typed-batch-result/2", "rows": traces, "route_counts": counts}


def five_rows():
    return [
        row("price-01", "inr_numeric", "The ticket price is ₹2,34,567.80.", "The ticket price is INR 234567.8."),
        row("fee-02", "inr_words", WORD, "The booking fee is forty-three Indian rupees and one paisa."),
        row("fee-03", "inr_numeric_to_words", NUM, WORD),
        row("clock-04", "hindi_tagged_clock", CLOCK, "कार्यशाला का आरंभ समय [h12]: 10:15।", stipulated_minute=615),
        date_row("date-05", candidate="Workshop enrollment date [MDY]: 03/04/2027."),
    ]


def valid_date_metadata(value):
    # Independent standard-library oracle, not v2's metadata guard or parser.
    if type(value) is not list or len(value) != 3 or any(type(n) is not int for n in value):
        return False
    try:
        date(*value)
    except (ValueError, OverflowError):
        return False
    return True


def eligible_visible_groups():
    old_groups = []
    old_excluded = Counter()
    old_total = 0
    for folder, rows_key in (("currency-lab", "cases"), ("currency-words", "controls"), ("hindi-clock", "controls")):
        for name in ("development-controls.json", "reviewer-controls.json"):
            found = []
            for item in json.loads((ROOT/folder/name).read_text(encoding="utf-8"))[rows_key]:
                old_total += 1
                if type(item["reference"]) is not str or type(item["candidate"]) is not str:
                    old_excluded["non_string"] += 1
                    continue
                extra = {}
                if folder == "hindi-clock":
                    s = item["stipulated_minute"]
                    if type(s) is not int or not 0 <= s <= 1439:
                        old_excluded["invalid_stipulation"] += 1
                        continue
                    route = "hindi_tagged_clock"
                    extra["stipulated_minute"] = s
                elif folder == "currency-words":
                    route = "inr_words" if item["mode"] == "words" else "inr_numeric_to_words"
                else:
                    route = "inr_numeric"
                found.append(row(f"old-{old_total}", route, item["reference"], item["candidate"], **extra))
            old_groups.append(found)
    old_rows = [r for group in itertools.zip_longest(*old_groups) for r in group if r is not None]
    date_groups = []
    date_excluded = Counter()
    date_total = 0
    for name in ("development-controls.json", "reviewer-controls.json"):
        found = []
        for item in json.loads((ROOT/"civil-date"/name).read_text(encoding="utf-8"))["rows"]:
            date_total += 1
            inputs = item["input"] if "input" in item else item
            if type(inputs["reference"]) is not str or type(inputs["candidate"]) is not str:
                date_excluded["non_string"] += 1
                continue
            if not valid_date_metadata(inputs["stipulated_date"]):
                date_excluded["invalid_stipulation"] += 1
                continue
            found.append(date_row(f"date-{date_total}", inputs["reference"], inputs["candidate"], inputs["stipulated_date"]))
        date_groups.append(found)
    date_rows = [r for group in itertools.zip_longest(*date_groups) for r in group if r is not None]
    return old_rows, old_total, dict(old_excluded), date_rows, date_total, dict(date_excluded)


def compare_exact(rows, modules):
    payload = envelope(*rows)
    before = copy.deepcopy(payload)
    observed = v2.compare_batch_v2(payload)
    assert observed == expected_report(rows, modules)
    assert tuple(observed["route_counts"]) == ROUTES
    assert all(tuple(d) == DECISIONS for d in observed["route_counts"].values())
    assert payload == before
    return observed


def visible_trace_receipt(modules):
    old_rows, old_total, old_excluded, date_rows, date_total, date_excluded = eligible_visible_groups()
    receipt = {}
    for name, rows, total, excluded in (("old_routes", old_rows, old_total, old_excluded),
                                        ("civil_date", date_rows, date_total, date_excluded)):
        observed_rows = []
        batches = 0
        for i in range(0, len(rows), 128):
            batch = rows[i:i+128]
            observed = compare_exact(batch, modules)
            batches += 1
            if name == "old_routes":
                old = v1.compare_batch(envelope(*batch, version=1))
                assert old["schema"] == "cue-lab-typed-batch-result/1"
                assert old["rows"] == observed["rows"]
                assert old["route_counts"] == {k: observed["route_counts"][k] for k in ROUTES[:-1]}
                assert observed["route_counts"]["civil_date"] == dict.fromkeys(DECISIONS, 0)
            observed_rows.extend(observed["rows"])
        by_route = Counter(r["route"] for r in observed_rows)
        receipt[name] = {"available_visible_reference_rows": total, "transport_eligible": len(rows),
                         "transport_excluded": excluded, "direct_full_trace_matches": len(observed_rows),
                         "batches": batches, "route_rows": dict(by_route),
                         "v1_full_trace_parity": len(observed_rows) if name == "old_routes" else None,
                         "full_trace_sha256": digest(json.dumps(observed_rows, ensure_ascii=True, sort_keys=True,
                                                                separators=(",", ":")).encode())}
    return receipt


class BatchV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = direct_modules()

    def exact(self, rows):
        return compare_exact(rows, self.modules)

    def refuse(self, payload, reason, before_load=True):
        if before_load:
            with patch.object(v2, "_load_routes", side_effect=AssertionError("must not load")) as load:
                with self.assertRaises(v2.BatchError) as cm:
                    v2.compare_batch_v2(payload)
                load.assert_not_called()
        else:
            with self.assertRaises(v2.BatchError) as cm:
                v2.compare_batch_v2(payload)
        self.assertEqual(str(cm.exception), reason)
        self.assertIsInstance(cm.exception, ValueError)

    def temp_sources(self, keys):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)/"reviewed"
        root.mkdir()
        (root/"field-batch").mkdir()
        for key in keys:
            relative, _ = PINS[key]
            dest = root/relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/relative, dest)
        return root

    def local_copy(self, root):
        return patch.object(v2, "_SOURCE_ROOT", root)

    def test_explicit_cross_version_boundary_and_v1_byte_identity(self):
        self.assertEqual(digest((ROOT/"field-batch/typed_batch.py").read_bytes()),
                         "4ef9b882ee75055491ce966fcae9f6e79ceadaf40b87dcb930e6021fe339b168")
        self.assertEqual(v1.ROUTES, ROUTES[:-1])
        self.assertEqual(v1.INPUT_SCHEMA, "cue-lab-typed-batch-input/1")
        self.assertEqual(v1.RESULT_SCHEMA, "cue-lab-typed-batch-result/1")
        self.assertEqual(v2.ROUTES, ROUTES)
        self.assertFalse(hasattr(v2, "compare_batch"))
        self.assertFalse(hasattr(v1, "compare_batch_v2"))
        self.refuse(envelope(row(), version=1), "invalid_schema")
        with patch.object(v1, "_load_routes", side_effect=AssertionError("must not load")) as load:
            with self.assertRaisesRegex(v1.BatchError, "^invalid_schema$"):
                v1.compare_batch(envelope(row(), version=2))
            with self.assertRaisesRegex(v1.BatchError, "^invalid_row_fields$"):
                v1.compare_batch(envelope(date_row(), version=1))
            load.assert_not_called()

    def test_mixed_five_route_example_exact_order_counts_and_zero_maps(self):
        result = self.exact(five_rows())
        self.assertEqual([r["comparison"]["decision"] for r in result["rows"]],
                         ["ACCEPT", "REJECT", "ACCEPT", "ABSTAIN", "REJECT"])
        self.assertEqual([r["id"] for r in result["rows"]], ["price-01", "fee-02", "fee-03", "clock-04", "date-05"])
        subset = self.exact([date_row()])
        self.assertEqual(subset["route_counts"]["civil_date"], {"ACCEPT":1,"REJECT":0,"ABSTAIN":0})
        self.assertTrue(all(subset["route_counts"][r] == dict.fromkeys(DECISIONS, 0) for r in ROUTES[:-1]))
        self.assertNotIn(DATE, json.dumps(subset))
        self.assertNotIn(DATE_ALT, json.dumps(subset))

    def test_visible_old_and_date_eligible_direct_traces_separate(self):
        report = visible_trace_receipt(self.modules)
        self.assertEqual(report["old_routes"]["available_visible_reference_rows"], 554)
        self.assertEqual(report["old_routes"]["transport_eligible"], 538)
        self.assertEqual(report["old_routes"]["transport_excluded"], {"non_string":7,"invalid_stipulation":9})
        self.assertEqual(report["old_routes"]["v1_full_trace_parity"], 538)
        self.assertEqual(report["civil_date"]["available_visible_reference_rows"], 288)
        self.assertEqual(report["civil_date"]["direct_full_trace_matches"], report["civil_date"]["transport_eligible"])
        self.assertEqual(report["civil_date"]["available_visible_reference_rows"],
                         report["civil_date"]["transport_eligible"]+sum(report["civil_date"]["transport_excluded"].values()))

    def test_row_shape_fields_and_exact_error_precedence_before_source(self):
        good = row("first")
        date_missing = row("date", "civil_date", DATE, DATE_ALT)
        clock_missing = row("clock", "hindi_tagged_clock", CLOCK, CLOCK_ALT)
        examples = [
            (None, "invalid_batch"), ([], "invalid_batch"), ({"schema":v2.INPUT_SCHEMA}, "invalid_batch"),
            (dict(envelope(good), extra="fictional"), "invalid_batch"),
            ({"schema":False,"rows":[good]}, "invalid_schema"),
            ({"schema":v2.INPUT_SCHEMA,"rows":()}, "invalid_batch"), (envelope(), "invalid_batch"),
            (envelope(good, None), "invalid_row_fields"), (envelope(good, {"id":"late"}), "invalid_row_fields"),
            (envelope(good, row("bad", "unknown", expected="ACCEPT")), "invalid_row_fields"),
            (envelope(good, row("bad", "unknown", stipulated_date=DATE_VALUE)), "invalid_route"),
            (envelope(good, row("bad", "CIVIL_DATE")), "invalid_route"),
            (envelope(good, row("bad", None)), "invalid_route"),
            (envelope(good, date_missing), "invalid_row_fields"), (envelope(good, clock_missing), "invalid_row_fields"),
            (envelope(good, row("bad", "civil_date", DATE, DATE_ALT, stipulated_minute=615)), "invalid_row_fields"),
            (envelope(good, row("bad", "hindi_tagged_clock", CLOCK, CLOCK_ALT, stipulated_date=DATE_VALUE)), "invalid_row_fields"),
            (envelope(good, row("bad", stipulated_date=DATE_VALUE)), "invalid_row_fields"),
            (envelope(good, row("bad", stipulated_minute=615)), "invalid_row_fields"),
            (envelope(good, row("bad", "civil_date", DATE, DATE_ALT, stipulated_date=DATE_VALUE, stipulated_minute=615)), "invalid_row_fields"),
            (envelope(good, row("bad", "unknown", stipulated_date=DATE_VALUE, stipulated_minute=615)), "invalid_row_fields"),
            (envelope(good, row("first", "civil_date", 5, DATE_ALT, stipulated_date=[2027,2,29])), "duplicate_id"),
            (envelope(good, row("_bad", "civil_date", 5, DATE_ALT, stipulated_date=[2027,2,29])), "invalid_id"),
            (envelope(good, row("bad", "civil_date", 5, DATE_ALT, stipulated_date=[2027,2,29])), "invalid_stipulation"),
            (envelope(good, row("bad", "civil_date", 5, DATE_ALT, stipulated_date=DATE_VALUE)), "invalid_text"),
        ]
        for payload,reason in examples:
            with self.subTest(reason=reason):
                self.refuse(payload,reason)

    def test_exact_types_reject_subclasses_before_dynamic_methods(self):
        class HostileDict(dict):
            def __len__(self): raise AssertionError("subclass len")
        class HostileList(list):
            def __len__(self): raise AssertionError("subclass len")
            def __iter__(self): raise AssertionError("subclass iteration")
        class HostileStr(str):
            __hash__=str.__hash__
            def __len__(self): raise AssertionError("subclass len")
            def __eq__(self,other): raise AssertionError("subclass equality")
        class HostileInt(int):
            def __eq__(self,other): raise AssertionError("subclass equality")
        self.refuse(HostileDict(envelope(row())),"invalid_batch")
        self.refuse({"schema":v2.INPUT_SCHEMA,"rows":HostileList([row()])},"invalid_batch")
        self.refuse({"schema":HostileStr(v2.INPUT_SCHEMA),"rows":[row()]},"invalid_schema")
        self.refuse(envelope(HostileDict(row())),"invalid_row_fields")
        customkey={HostileStr("id"):"x","route":"inr_numeric","reference":NUM,"candidate":NUM}
        self.refuse(envelope(customkey),"invalid_row_fields")
        self.refuse(envelope(row(route=HostileStr("civil_date"))),"invalid_route")
        self.refuse(envelope(row(rid=HostileStr("opaque"))),"invalid_id")
        self.refuse(envelope(row(candidate=HostileStr(NUM))),"invalid_text")
        self.refuse(envelope(date_row(stipulated_date=HostileList(DATE_VALUE))),"invalid_stipulation")
        self.refuse(envelope(date_row(stipulated_date=[HostileInt(2027),4,3])),"invalid_stipulation")
        self.refuse(envelope(row("clock","hindi_tagged_clock",CLOCK,CLOCK,stipulated_minute=HostileInt(615))),"invalid_stipulation")

    def test_ids_and_missing_or_invalid_stipulations_refuse_whole(self):
        for rid in ("","_bad","-bad","a.b","a/b","a b","a\n","é","a"*65,7):
            self.refuse(envelope(date_row(rid)),"invalid_id")
        self.exact([date_row("x"*64),date_row("X"+"x"*63),date_row("a_1-2")])
        self.refuse(envelope(row("FICTIONAL_OPAQUE"),date_row("FICTIONAL_OPAQUE")),"duplicate_id")
        for minute in (True,False,None,615.0,"615",-1,1440,10**40):
            self.refuse(envelope(row("clock","hindi_tagged_clock",CLOCK,CLOCK,stipulated_minute=minute)),"invalid_stipulation")
        bad = [None,(),(2027,4,3),{},True,[] ,[2027,4],[2027,4,3,4],[True,4,3],[2027,4.0,3],
               ["2027",4,3],[2027,4,"3"],[0,1,1],[10000,1,1],[2027,0,3],[2027,13,3],
               [2027,4,0],[2027,4,31],[1900,2,29],[2100,2,29],[2000,2,30]]
        for value in bad:
            # Explicitly supply null too: date_row's helper default is not used.
            self.refuse(envelope(row("date","civil_date",DATE,DATE_ALT,stipulated_date=value)),"invalid_stipulation")
        r=self.exact([date_row("first",stipulated_date=[1,1,1]),
                      date_row("last",stipulated_date=[9999,12,31]),
                      date_row("leap",stipulated_date=[2000,2,29]),
                      date_row("cycle",stipulated_date=[2400,2,29]),
                      date_row("historic",stipulated_date=[1582,10,10])])
        self.assertTrue(all(x["comparison"]["reason"]=="reference_stipulation_mismatch" for x in r["rows"]))

    def test_metadata_gregorian_boundaries_independent_of_any_source_load(self):
        # No comparator reads; the metadata guard is a pure transport check.
        for y,m,d in itertools.chain(((y,2,29) for y in range(1,10000)),
                                     itertools.product(range(2000,2400),range(1,13),(0,28,29,30,31,32))):
            triple=[y,m,d]
            if valid_date_metadata(triple):
                self.assertEqual(v2._capture_stipulated_date(triple),tuple(triple))
            else:
                with self.assertRaisesRegex(v2.BatchError, "^invalid_stipulation$"):
                    v2._capture_stipulated_date(triple)

    def test_unsupported_text_valid_metadata_is_exact_underlying_refusal_not_invalid_batch(self):
        rows=[date_row("untagged",candidate="Workshop enrollment date 03/04/2027."),
              date_row("wrong",candidate="Workshop enrollment date [MDY]: 03/04/2027."),
              date_row("mismatch",stipulated_date=[2027,4,4]),
              date_row("context",candidate="Archive release date [YMD]: 2027-04-03."),
              date_row("empty",reference="",candidate=""),
              row("wrong-route","civil_date",NUM,NUM,stipulated_date=DATE_VALUE.copy()),
              row("other-route","inr_numeric",DATE,DATE_ALT)]
        result=self.exact(rows)
        self.assertEqual([r["comparison"]["decision"] for r in result["rows"]],
                         ["ABSTAIN","REJECT","ABSTAIN","ABSTAIN","ABSTAIN","ABSTAIN","ABSTAIN"])

    def test_text_codepoint_and_aggregate_caps_exact_no_truncation(self):
        self.refuse(envelope(*[date_row(f"r{i}") for i in range(129)]),"invalid_batch")
        self.exact([date_row(f"r{i}",reference="",candidate="") for i in range(128)])
        self.refuse(envelope(row("first"),date_row("over",candidate="😀"*2049)),"invalid_text")
        full=[date_row(f"b{i}",reference="😀"*2048,candidate="x"*2048) for i in range(16)]
        report=self.exact(full)
        self.assertTrue(all(t["comparison"]["reference"]["reason"]=="length_cap" for t in report["rows"]))
        self.refuse(envelope(*full,date_row("over",reference="",candidate="z")),"text_budget")
        result=self.exact([date_row("near",candidate="x"*160),date_row("long",candidate="x"*161),
                           date_row("surrogate",candidate="\ud800"),date_row("control",candidate="\x00")])
        self.assertEqual(result["rows"][0]["comparison"]["candidate"]["reason"],"context_syntax")
        self.assertEqual(result["rows"][1]["comparison"]["candidate"]["reason"],"length_cap")

    def test_immutable_snapshot_date_list_fresh_and_order_even_after_mock_loader_mutation(self):
        supplied=DATE_VALUE.copy()
        first=date_row("one",stipulated_date=supplied)
        second=date_row("two",candidate=DATE,stipulated_date=supplied)
        payload=envelope(first,second)
        expected=expected_report(copy.deepcopy(payload["rows"]),self.modules)
        pristine=copy.deepcopy(payload)
        captured=v2._validate(payload)
        self.assertEqual(captured[0][4],tuple(DATE_VALUE))
        self.assertIs(type(captured),tuple)
        self.assertTrue(all(type(r) is tuple and type(r[4]) is tuple for r in captured))
        self.assertEqual(payload,pristine)
        passed=[]
        def fake_compare(ref,cand,*,stipulated_date):
            self.assertEqual(stipulated_date,DATE_VALUE)
            self.assertIsNot(stipulated_date,supplied)
            passed.append(stipulated_date)
            actual=self.modules["date"](ref,cand,stipulated_date=stipulated_date)
            stipulated_date.append(0)  # each call must receive a fresh isolated list
            return actual
        def mutate_during_load(routes):
            self.assertEqual(routes,frozenset({"civil_date"}))
            supplied[0]=1999
            first["candidate"]="changed after capture"
            second["route"]="unknown after capture"
            payload["rows"].reverse()
            payload["rows"].append(row("new"))
            return {"date":fake_compare}
        with patch.object(v2,"_load_routes",side_effect=mutate_during_load):
            result=v2.compare_batch_v2(payload)
        self.assertEqual(result,expected)
        self.assertEqual(len(passed),2)
        self.assertIsNot(passed[0],passed[1])

    def test_no_mutation_fresh_result_and_no_ambient_import_dispatch(self):
        payload=envelope(*five_rows())
        original=copy.deepcopy(payload)
        expected=expected_report(payload["rows"],self.modules)
        fake=types.ModuleType("fictional")
        fake.compare=Mock(side_effect=AssertionError("ambient comparator"))
        prior_sys_path=list(sys.path)
        names=("inr_comparator","inr_words","hindi_clock","civil_date")
        with patch.dict(sys.modules,{n:fake for n in names}):
            data=v2.compare_batch_v2(payload)
            self.assertEqual(data,expected)
            data["rows"][4]["comparison"]["candidate"]["ymd"][0]=1
            data["route_counts"]["civil_date"]["REJECT"]=77
            self.assertEqual(v2.compare_batch_v2(payload),expected)
            self.assertTrue(all(sys.modules[n] is fake for n in names))
            fake.compare.assert_not_called()
        self.assertEqual(sys.path,prior_sys_path)
        self.assertEqual(payload,original)

    def test_needed_sources_only_fixed_root_and_bridge_precheck(self):
        with self.assertRaises(TypeError):
            v2._SOURCES["date"]=(("fictional",),"0"*64)
        for k,(relative,pin) in PINS.items():
            parts,actual=v2._SOURCES[k]
            self.assertEqual(("/".join(parts),actual),(relative,pin))
        root=self.temp_sources(["date"])
        with self.local_copy(root):
            self.exact([date_row()])
        old=self.temp_sources(["numeric"])
        with self.local_copy(old):
            self.exact([row()])
            self.refuse(envelope(row(),date_row()),"module_integrity",False)
        words=self.temp_sources(["words"])
        with self.local_copy(words):
            self.exact([row("w","inr_words",WORD,WORD)])
            self.refuse(envelope(row("bridge","inr_numeric_to_words",NUM,WORD)),"module_integrity",False)
            bp=words/PINS["bridge"][0]
            bp.parent.mkdir()
            shutil.copyfile(ROOT/PINS["bridge"][0],bp)
            self.exact([row("bridge","inr_numeric_to_words",NUM,WORD)])
            bp.write_bytes(bp.read_bytes()+b"\n# invented tamper\n")
            self.refuse(envelope(row("bridge","inr_numeric_to_words",NUM,WORD)),"module_integrity",False)
        previous=Path.cwd()
        try:
            with tempfile.TemporaryDirectory() as other:
                os.chdir(other)
                self.exact([date_row()])
        finally:
            os.chdir(previous)

    def test_all_needed_sources_verified_before_any_compile(self):
        root=self.temp_sources(["numeric","date"])
        p=root/PINS["date"][0]
        p.write_bytes(p.read_bytes()+b"\n# invented substitution\n")
        with self.local_copy(root),patch.object(v2,"compile",create=True,side_effect=AssertionError("must not compile")) as trap:
            self.refuse(envelope(row(),date_row()),"module_integrity",False)
            trap.assert_not_called()

    def test_date_source_special_types_and_invalid_digest_refuse_before_read(self):
        for kind in ("symlink","hardlink","fifo","oversize","empty","digest","missing"):
            root=self.temp_sources(["date"])
            p=root/PINS["date"][0]
            other=root/"fictional-source"
            shutil.copyfile(p,other)
            p.unlink()
            if kind=="symlink":p.symlink_to(other)
            elif kind=="hardlink":os.link(other,p)
            elif kind=="fifo":os.mkfifo(p)
            elif kind=="oversize":p.write_bytes(b"x"*(v2.MAX_SOURCE_BYTES+1))
            elif kind=="empty":p.write_bytes(b"")
            elif kind=="digest":p.write_bytes(b"FICTIONAL_SOURCE_ONLY")
            with self.local_copy(root),patch.object(v2.os,"open",wraps=os.open) as opened:
                self.refuse(envelope(date_row()),"module_integrity",False)
                if kind!="digest":
                    self.assertFalse(any(c.args[0]=="civil_date.py" for c in opened.call_args_list))

    def test_date_source_directory_alias_and_observed_replacement_refuse(self):
        root=self.temp_sources(["date"])
        d=root/"civil-date"
        moved=root/"fictional-directory"
        d.rename(moved);d.symlink_to(moved,target_is_directory=True)
        with self.local_copy(root):
            self.refuse(envelope(date_row()),"module_integrity",False)
        root2=self.temp_sources(["date"])
        alias=root2.parent/"fictional-root"
        alias.symlink_to(root2,target_is_directory=True)
        with self.local_copy(alias):
            self.refuse(envelope(date_row()),"module_integrity",False)
        root3=self.temp_sources(["date"])
        p=root3/PINS["date"][0]
        read=os.read
        changed=False
        def replaced(fd,n):
            nonlocal changed
            data=read(fd,n)
            if not changed:
                saved=p.with_suffix(".saved")
                p.rename(saved)
                shutil.copyfile(saved,p)
                changed=True
            return data
        with self.local_copy(root3),patch.object(v2.os,"read",side_effect=replaced):
            self.refuse(envelope(date_row()),"module_integrity",False)
        self.assertTrue(changed)

    def test_comparison_failure_bad_trace_no_partial_result_or_raw_error(self):
        good=self.modules["date"](DATE,DATE_ALT,stipulated_date=DATE_VALUE)
        compare=Mock(side_effect=[good,ValueError("FICTIONAL_ERROR_SENTINEL")])
        with patch.object(v2,"_load_routes",return_value={"date":compare}):
            self.refuse(envelope(date_row("first"),date_row("second")),"comparison_failed",False)
        self.assertEqual(compare.call_count,2)
        for bad in (None,{},{"decision":"UNSUPPORTED"},{"decision":5}):
            with patch.object(v2,"_load_routes",return_value={"date":Mock(return_value=bad)}):
                self.refuse(envelope(date_row()),"unexpected_comparison",False)


if __name__=="__main__":
    unittest.main()

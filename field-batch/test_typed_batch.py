"""Dispatcher/transport and exact direct trace regressions; invented written controls only."""
import copy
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

import typed_batch as b

ROOT = Path(__file__).absolute().parents[1]
NUM = "The booking fee is INR 42.01."
WORD = "The booking fee is forty-two Indian rupees and one paisa."
CLOCK = "कार्यशाला का आरंभ समय [h23]: 10:15।"
CLOCK_ALT = "कार्यशाला का आरंभ समय [h12]: १०:१५ am।"
OPAQUE = "opaque-case"


def row(rid=OPAQUE, route="inr_numeric", reference=NUM, candidate=NUM, **extra):
    return dict(id=rid, route=route, reference=reference, candidate=candidate, **extra)


def envelope(*rows):
    return {"schema": b.INPUT_SCHEMA, "rows": list(rows)}


def direct(path, pin):
    # Independent direct invocation of the exact published comparator.
    assert hashlib.sha256(path.read_bytes()).hexdigest() == pin
    return runpy.run_path(str(path))["compare"]


class BatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_numeric = staticmethod(direct(ROOT/"currency-lab/inr_comparator.py", b._SOURCES["numeric"][1]))
        cls.original_words = staticmethod(direct(ROOT/"currency-words/inr_words.py", b._SOURCES["words"][1]))
        cls.original_clock = staticmethod(direct(ROOT/"hindi-clock/hindi_clock.py", b._SOURCES["clock"][1]))

    def direct_trace(self, r):
        route = r["route"]
        if route == "inr_numeric":
            return self.original_numeric(r["reference"], r["candidate"])
        if route == "inr_words":
            return self.original_words(r["reference"], r["candidate"], mode="words")
        if route == "inr_numeric_to_words":
            return self.original_words(r["reference"], r["candidate"], mode="numeric_reference_to_words")
        if route == "hindi_tagged_clock":
            return self.original_clock(r["reference"], r["candidate"], stipulated_minute=r["stipulated_minute"])
        self.fail("unexpected fixture route")

    def exact(self, rows):
        inp = envelope(*rows)
        old = copy.deepcopy(inp)
        report = b.compare_batch(inp)
        counts = {route: {decision: 0 for decision in b.DECISIONS} for route in b.ROUTES}
        expected = []
        for r in rows:
            trace = self.direct_trace(r)
            expected.append({"id": r["id"], "route": r["route"], "comparison": trace})
            counts[r["route"]][trace["decision"]] += 1
        self.assertEqual(report, {"schema": b.RESULT_SCHEMA, "rows": expected, "route_counts": counts})
        self.assertEqual(inp, old)
        return report

    def refuse(self, obj, reason, before_load=True):
        if before_load:
            with patch.object(b, "_load_routes", side_effect=AssertionError("must not load")) as load:
                with self.assertRaises(b.BatchError) as ctx:
                    b.compare_batch(obj)
                load.assert_not_called()
        else:
            with self.assertRaises(b.BatchError) as ctx:
                b.compare_batch(obj)
        self.assertEqual(str(ctx.exception), reason)
        self.assertIsInstance(ctx.exception, ValueError)

    def test_mixed_routes_exact_traces_order_counts(self):
        rows = [row("a"), row("b","inr_words",WORD,WORD), row("A","inr_numeric_to_words",NUM,WORD),
                row("clock","hindi_tagged_clock",CLOCK,CLOCK_ALT,stipulated_minute=615),
                row("different","inr_numeric",NUM,"The booking fee is INR 42.02."),
                row("missing","inr_numeric_to_words",NUM,NUM)]
        report = self.exact(rows)
        self.assertEqual([r["comparison"]["decision"] for r in report["rows"]],
                         ["ACCEPT","ACCEPT","ACCEPT","ACCEPT","REJECT","ABSTAIN"])
        self.assertNotIn(NUM, json.dumps(report))
        self.assertNotIn(WORD, json.dumps(report))
        self.assertNotIn(CLOCK, json.dumps(report, ensure_ascii=False))

    def test_eligible_visible_controls_full_direct_trace_parity(self):
        groups = []
        excluded = {"non_string": 0, "invalid_stipulation": 0}
        n = 0
        for folder,rows_key in [("currency-lab","cases"),("currency-words","controls"),("hindi-clock","controls")]:
            for name in ("development-controls.json","reviewer-controls.json"):
                found = []
                for old in json.loads((ROOT/folder/name).read_text(encoding="utf-8"))[rows_key]:
                    n += 1
                    if type(old["reference"]) is not str or type(old["candidate"]) is not str:
                        excluded["non_string"] += 1
                        continue
                    extra = {}
                    if folder == "hindi-clock":
                        s = old["stipulated_minute"]
                        if type(s) is not int or not 0 <= s <= 1439:
                            excluded["invalid_stipulation"] += 1
                            continue
                        route = "hindi_tagged_clock"
                        extra["stipulated_minute"] = s
                    elif folder == "currency-words":
                        route = "inr_words" if old["mode"] == "words" else "inr_numeric_to_words"
                    else:
                        route = "inr_numeric"
                    found.append(row(f"opaque-{n}",route,old["reference"],old["candidate"],**extra))
                groups.append(found)
        # Interleave cohorts/routes. These are visible regression inputs, not
        # expected labels or a new accuracy denominator.
        rows = [r for batch in itertools.zip_longest(*groups) for r in batch if r is not None]
        self.assertEqual(n,554)
        self.assertEqual(excluded,{"non_string":7,"invalid_stipulation":9})
        self.assertEqual(len(rows),538)
        for i in range(0,len(rows),128):
            self.exact(rows[i:i+128])

    def test_closed_envelope_and_row_fields_before_load(self):
        good = row("first")
        for obj,reason in [
            (None,"invalid_batch"),([],"invalid_batch"),({"schema":b.INPUT_SCHEMA},"invalid_batch"),
            (dict(envelope(good),output="fictional-path"),"invalid_batch"),
            ({"schema":"wrong","rows":[good]},"invalid_schema"),
            ({"schema":b.INPUT_SCHEMA,"rows":()},"invalid_batch"),(envelope(),"invalid_batch"),
            (envelope(good,None),"invalid_row_fields"),(envelope(good,{"id":"later"}),"invalid_row_fields"),
            (envelope(good,row("later",expected="ACCEPT")),"invalid_row_fields"),
            (envelope(good,row("later",mode="words")),"invalid_row_fields"),
            (envelope(good,row("later",stipulated_minute=0)),"invalid_row_fields"),
            (envelope(good,row("later","hindi_tagged_clock",CLOCK,CLOCK)),"invalid_row_fields"),
            (envelope(good,row("later","unspecified")),"invalid_route"),
            (envelope(good,row("later","INR_NUMERIC")),"invalid_route"),
            (envelope(good,row("later",None)),"invalid_route"),
        ]:
            with self.subTest(reason=reason):
                self.refuse(obj,reason)

    def test_exact_types_subclasses_no_dynamic_methods(self):
        class HostileDict(dict):
            def __len__(self): raise AssertionError("subclass len")
        class HostileList(list):
            def __iter__(self): raise AssertionError("subclass iteration")
        class HostileStr(str):
            __hash__ = str.__hash__
            def __len__(self): raise AssertionError("subclass len")
            def __eq__(self, other): raise AssertionError("subclass equality")
        class SubInt(int): pass
        self.refuse(HostileDict(envelope(row())), "invalid_batch")
        self.refuse({"schema":b.INPUT_SCHEMA,"rows":HostileList([row()])},"invalid_batch")
        self.refuse({"schema":HostileStr(b.INPUT_SCHEMA),"rows":[row()]},"invalid_schema")
        self.refuse(envelope(HostileDict(row())),"invalid_row_fields")
        customkey = {HostileStr("id"): "x", "route":"inr_numeric","reference":NUM,"candidate":NUM}
        self.refuse(envelope(customkey),"invalid_row_fields")
        for name,value,reason in [
            ("route",HostileStr("inr_numeric"),"invalid_route"),
            ("id",HostileStr("opaque"),"invalid_id"),
            ("candidate",HostileStr(NUM),"invalid_text"),
            ("reference",5,"invalid_text"),
            ("candidate",["x"],"invalid_text"),
        ]:
            r = row();r[name]=value
            self.refuse(envelope(row("first"),r),reason)
        self.refuse(envelope(row(route="hindi_tagged_clock",reference=CLOCK,candidate=CLOCK,stipulated_minute=SubInt(615))),
                    "invalid_stipulation")

    def test_opaque_ids_and_no_raw_error(self):
        for rid in ("","_start","-start","x.y","a/b","x y","x\n","é","x"*65,12):
            with self.subTest(rid=rid):
                self.refuse(envelope(row(rid=rid)),"invalid_id")
        secret="FICTIONAL_SECRET_IDENTIFIER"
        self.refuse(envelope(row(secret), row(secret)),"duplicate_id")
        self.exact([row("x"*64), row("X"+"x"*63), row("x_1-2")])

    def test_exact_stipulation_range_and_placement(self):
        for value in (True,False,None,0.0,615.0,"615",-1,1440,10**40):
            with self.subTest(value=value):
                self.refuse(envelope(row("clock","hindi_tagged_clock",CLOCK,CLOCK,stipulated_minute=value)),"invalid_stipulation")
        # Valid but inconsistent stipulation is parser evidence, not batch metadata error.
        self.exact([row("early","hindi_tagged_clock",CLOCK,CLOCK,stipulated_minute=0),
                    row("late","hindi_tagged_clock",CLOCK,CLOCK,stipulated_minute=1439)])

    def test_row_text_and_total_caps_exact_no_truncation(self):
        self.refuse(envelope(*[row(f"r{i}") for i in range(129)]),"invalid_batch")
        self.exact([row(f"r{i}",reference="",candidate="") for i in range(128)])
        self.refuse(envelope(row("first"),row("later",candidate="a"*2049)),"invalid_text")
        full=[row(f"b{i}",reference="a"*2048,candidate="b"*2048) for i in range(16)]
        report = self.exact(full)
        self.assertTrue(all(x["comparison"]["reference"]["reason"]=="length_cap" for x in report["rows"]))
        self.refuse(envelope(*full,row("over",reference="",candidate="x")),"text_budget")
        self.exact([row("near",candidate="a"*161),row("scalar",candidate="\U0001f600"*2048),
                    row("surrogate",candidate="\ud800"),row("nul",candidate="\x00")])

    def test_explicit_routes_no_fallback_and_zero_counts(self):
        report = self.exact([row("n","inr_numeric",WORD,WORD),
                             row("w","inr_words",NUM,NUM),
                             row("b","inr_numeric_to_words",NUM,NUM),
                             row("cross","inr_numeric",CLOCK,CLOCK)])
        self.assertTrue(all(x["comparison"]["decision"]=="ABSTAIN" for x in report["rows"]))
        self.assertEqual(report["route_counts"]["hindi_tagged_clock"],dict.fromkeys(b.DECISIONS,0))

    def test_fresh_results_no_mutation_or_ambient_comparator_resolution(self):
        payload = envelope(row("n"),row("w","inr_words",WORD,WORD),
                           row("b","inr_numeric_to_words",NUM,WORD),
                           row("c","hindi_tagged_clock",CLOCK,CLOCK_ALT,stipulated_minute=615))
        original=copy.deepcopy(payload)
        fake = types.ModuleType("fictional")
        fake.compare = Mock(side_effect=AssertionError("ambient comparator"))
        previous_sys_path = list(sys.path)
        with patch.dict(sys.modules,{n:fake for n in ("inr_comparator","inr_words","hindi_clock")}):
            first = b.compare_batch(payload)
            expected = copy.deepcopy(first)
            first["rows"][0]["comparison"]["reference"]["minor_units"] = "fictional edit"
            first["route_counts"]["inr_numeric"]["ACCEPT"] = 999
            self.assertEqual(b.compare_batch(payload),expected)
            fake.compare.assert_not_called()
            self.assertTrue(all(sys.modules[n] is fake for n in ("inr_comparator","inr_words","hindi_clock")))
        self.assertEqual(sys.path,previous_sys_path)
        self.assertEqual(payload, original)

    def temp_sources(self, keys):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name)/"reviewed"
        root.mkdir()
        (root/"field-batch").mkdir()
        for key in keys:
            parts,_ = b._SOURCES[key]
            dest = root.joinpath(*parts)
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT.joinpath(*parts),dest)
        return root

    def local_copy(self, root):
        return patch.object(b,"_SOURCE_ROOT",root)

    def test_modules_fixed_relative_to_import_not_later_cwd(self):
        root=b._SOURCE_ROOT
        with self.assertRaises(TypeError):
            b._SOURCES["numeric"] = (("fictional",), "0"*64)
        previous=Path.cwd()
        try:
            with tempfile.TemporaryDirectory() as other:
                os.chdir(other)
                self.assertEqual(b._SOURCE_ROOT,root)
                self.exact([row(),row("bridge","inr_numeric_to_words",NUM,WORD)])
        finally:
            os.chdir(previous)

    def test_only_needed_sources_and_bridge_precheck(self):
        numeric=self.temp_sources(["numeric"])
        with self.local_copy(numeric):
            self.exact([row()])
        words=self.temp_sources(["words"])
        with self.local_copy(words):
            self.exact([row("w","inr_words",WORD,WORD)])
            self.refuse(envelope(row("b","inr_numeric_to_words",NUM,WORD)),"module_integrity",False)
            parts,_=b._SOURCES["bridge"];dest=words.joinpath(*parts);dest.parent.mkdir()
            shutil.copyfile(ROOT.joinpath(*parts),dest)
            self.exact([row("b","inr_numeric_to_words",NUM,WORD)])
            dest.write_bytes(dest.read_bytes()+b"\n# fictional tamper\n")
            self.refuse(envelope(row("b","inr_numeric_to_words",NUM,WORD)),"module_integrity",False)
            self.exact([row("w","inr_words",WORD,WORD)])
        clock=self.temp_sources(["clock"])
        with self.local_copy(clock):
            self.exact([row("c","hindi_tagged_clock",CLOCK,CLOCK,stipulated_minute=615)])

    def test_all_required_sources_verified_before_any_compile(self):
        root=self.temp_sources(["numeric","clock"])
        p=root/"hindi-clock"/"hindi_clock.py"
        p.write_bytes(p.read_bytes()+b"\n# fictional substitution\n")
        with self.local_copy(root),patch.object(b,"compile",create=True,side_effect=AssertionError("must not compile")) as trap:
            self.refuse(envelope(row("n"),row("c","hindi_tagged_clock",CLOCK,CLOCK,stipulated_minute=615)),
                        "module_integrity",False)
            trap.assert_not_called()

    def test_fixed_source_nonregular_links_oversize_and_digest_refuse(self):
        for kind in ("symlink","hardlink","fifo","oversize","empty","digest"):
            with self.subTest(kind=kind):
                root=self.temp_sources(["numeric"]);p=root/"currency-lab"/"inr_comparator.py"
                copy_path=root/"fictional-file";shutil.copyfile(p,copy_path);p.unlink()
                if kind=="symlink":p.symlink_to(copy_path)
                elif kind=="hardlink":os.link(copy_path,p)
                elif kind=="fifo":os.mkfifo(p)
                elif kind=="oversize":p.write_bytes(b"x"*(b.MAX_SOURCE_BYTES+1))
                elif kind=="empty":p.write_bytes(b"")
                else:p.write_bytes(b"FICTIONAL_PATH_DATA")
                with self.local_copy(root),patch.object(b.os,"open",wraps=os.open) as opens:
                    self.refuse(envelope(row()),"module_integrity",False)
                    if kind!="digest":
                        self.assertFalse(any(c.args[0]=="inr_comparator.py" for c in opens.call_args_list))

    def test_directory_symlink_and_opened_file_replacement_refuse(self):
        root=self.temp_sources(["numeric"])
        directory=root/"currency-lab";moved=root/"fictional-directory";directory.rename(moved);directory.symlink_to(moved,target_is_directory=True)
        with self.local_copy(root):
            self.refuse(envelope(row()),"module_integrity",False)
        root2=self.temp_sources(["numeric"]);alias=root2.parent/"fictional-root";alias.symlink_to(root2,target_is_directory=True)
        with self.local_copy(alias):
            self.refuse(envelope(row()),"module_integrity",False)
        root3=self.temp_sources(["numeric"]);p=root3/"currency-lab"/"inr_comparator.py"
        read=os.read;changed=False
        def replaced(fd,n):
            nonlocal changed
            data=read(fd,n)
            if not changed:
                saved=p.with_suffix(".saved");p.rename(saved);shutil.copyfile(saved,p);changed=True
            return data
        with self.local_copy(root3),patch.object(b.os,"read",side_effect=replaced):
            self.refuse(envelope(row()),"module_integrity",False)
        self.assertTrue(changed)

    def test_unexpected_trace_or_comparison_failure_no_partial_output(self):
        good=self.original_numeric(NUM,NUM)
        compare=Mock(side_effect=[good,ValueError("FICTIONAL_PATH_SECRET")])
        with patch.object(b,"_load_routes",return_value={"numeric":compare}):
            self.refuse(envelope(row("first"),row("second")),"comparison_failed",False)
        self.assertEqual(compare.call_count,2)
        for bad in (None,{},{"decision":"UNSUPPORTED"},{"decision":5}):
            with patch.object(b,"_load_routes",return_value={"numeric":Mock(return_value=bad)}):
                self.refuse(envelope(row()),"unexpected_comparison",False)


if __name__=="__main__":
    unittest.main()

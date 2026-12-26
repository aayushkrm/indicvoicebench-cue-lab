"""Constructed script-change gate regression controls; no provider or human data."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

import script_change_gate as gate

HERE = Path(__file__).absolute().parent
ROOT = HERE.parent
DEV = json.loads((HERE / "script-change-development.json").read_bytes())["cases"]
BOUNDARIES = json.loads((HERE / "script-change-boundaries.json").read_bytes())
SCHEMA = "cue-lab-script-change-gate-input/1"
ROUTES = ("inr_numeric", "inr_words", "inr_numeric_to_words", "hindi_tagged_clock", "civil_date")
DECISIONS = ("ACCEPT", "REJECT", "ABSTAIN")
NUM = "The booking fee is INR 73.04."
DATE = "Workshop enrollment date [DMY]: 19/05/2031."
CLOCK = "कार्यशाला का आरंभ समय [h23]: १८:३७।"
V2_SHA = "37567bffe241f3b9b1f1b89ec98d365f138a0e695e10c19129d87331288f1872"
V1_SHA = "4ef9b882ee75055491ce966fcae9f6e79ceadaf40b87dcb930e6021fe339b168"


def row(rid="one", route="inr_numeric", reference=NUM, baseline=NUM, proposed=NUM, **metadata):
    return dict(id=rid, route=route, reference=reference, baseline=baseline, proposed=proposed, **metadata)


def envelope(*rows):
    return {"schema": SCHEMA, "rows": list(rows)}


def encoded(value):
    # Compare exact JSON-compatible shapes and insertion order, not only dict equality.
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


class ScriptChangeGateTests(unittest.TestCase):
    def assert_refused_before_source(self, value, code):
        with patch.object(gate, "_load_v2", side_effect=AssertionError("source access")) as load:
            with patch.object(gate.os, "open", side_effect=AssertionError("file access")) as op:
                with self.assertRaises(gate.GateError) as error:
                    gate.compare_script_change_gate(value)
                self.assertEqual(error.exception.args, (code,))
                load.assert_not_called()
                op.assert_not_called()

    def test_predeclared_full_results_all_transitions(self):
        self.assertEqual(len(DEV), 7)
        self.assertEqual(sum(len(case["input"]["rows"]) for case in DEV), 64)
        for case in DEV:
            with self.subTest(case=case["case_id"]):
                value = deepcopy(case["input"])
                original = deepcopy(value)
                report = gate.compare_script_change_gate(value)
                self.assertEqual(encoded(report), encoded(case["expected_result"]))
                self.assertEqual(value, original)
                self.assertEqual(list(report["route_transitions"]), list(ROUTES))
                self.assertEqual([r["id"] for r in report["rows"]], [r["id"] for r in value["rows"]])
                for item in report["rows"]:
                    self.assertFalse({"reference", "baseline", "proposed"} & set(item))
        full = DEV[0]["expected_result"]["route_transitions"]
        for route in ROUTES:
            self.assertEqual(list(full[route]["transition_counts"]), list(DECISIONS))
            self.assertTrue(all(n == 1 for cells in full[route]["transition_counts"].values() for n in cells.values()))
            self.assertEqual(full[route]["flag_counts"], {k: 2 for k in gate.FLAGS})

    def test_one_actual_pinned_v2_dispatch_exact_pair_and_trace(self):
        for case in DEV:
            with self.subTest(case=case["case_id"]):
                compare, refusal = gate._load_v2()
                captured = []
                actual_result = []
                def invoke(argument):
                    captured.append(deepcopy(argument))
                    for a, b in zip(argument["rows"][::2], argument["rows"][1::2]):
                        if "stipulated_date" in a:
                            self.assertIsNot(a["stipulated_date"], b["stipulated_date"])
                    result = compare(argument)
                    actual_result.append(result)
                    return result
                calls = Mock(side_effect=invoke)
                with patch.object(gate, "_load_v2", return_value=(calls, refusal)) as load:
                    report = gate.compare_script_change_gate(deepcopy(case["input"]))
                load.assert_called_once_with()
                calls.assert_called_once()
                self.assertEqual(encoded(captured[0]), encoded(case["exact_v2_dispatched_input"]))
                self.assertEqual(encoded(actual_result[0]), encoded(case["exact_v2_result"]))
                self.assertEqual(encoded(report), encoded(case["expected_result"]))
                for n, output in enumerate(report["rows"]):
                    # Preserve exact original traces, not a reconstructed/normalized version.
                    self.assertIs(output["baseline_comparison"], actual_result[0]["rows"][2*n]["comparison"])
                    self.assertIs(output["proposed_comparison"], actual_result[0]["rows"][2*n+1]["comparison"])

    def test_predeclared_79_json_refusals_before_any_source(self):
        self.assertEqual(len(BOUNDARIES["json_refusals"]), 79)
        for c in BOUNDARIES["json_refusals"]:
            with self.subTest(case=c["id"]):
                self.assert_refused_before_source(deepcopy(c["input"]), c["expected_error"])

    def test_row_count_boundary_64_and_65(self):
        inputs = [row(f"r{i:02d}", reference="", baseline="", proposed="") for i in range(1, 65)]
        compare, refusal = gate._load_v2()
        call = Mock(wraps=compare)
        with patch.object(gate, "_load_v2", return_value=(call, refusal)):
            report = gate.compare_script_change_gate(envelope(*inputs))
        call.assert_called_once()
        self.assertEqual(len(call.call_args.args[0]["rows"]), 128)
        self.assertEqual(report["proposal_status"], "REVIEW_PROPOSED_ABSTAIN")
        self.assertEqual(report["route_transitions"]["inr_numeric"]["transition_counts"]["ABSTAIN"]["ABSTAIN"], 64)
        self.assertEqual(report["route_transitions"]["inr_numeric"]["flag_counts"], {k: 0 for k in gate.FLAGS})
        self.assert_refused_before_source(envelope(*inputs, row("r65", reference="", baseline="", proposed="")), "invalid_gate")

    def test_doubled_reference_budget_exact_and_exceeded(self):
        value = "x" * 2048
        inputs = [row(f"r{i}", reference=value, baseline=value, proposed=value) for i in range(8)]
        compare, refusal = gate._load_v2()
        call = Mock(wraps=compare)
        with patch.object(gate, "_load_v2", return_value=(call, refusal)):
            report = gate.compare_script_change_gate(envelope(*inputs))
        call.assert_called_once()
        sent = call.call_args.args[0]["rows"]
        self.assertEqual(sum(len(r["reference"])+len(r["candidate"]) for r in sent), 65536)
        self.assertEqual(report["proposal_status"], "REVIEW_PROPOSED_ABSTAIN")
        self.assertEqual(report["route_transitions"]["inr_numeric"]["transition_counts"]["ABSTAIN"]["ABSTAIN"], 8)
        self.assert_refused_before_source(envelope(*inputs, row("extra", reference="", baseline="x", proposed="")), "text_budget")
        nine = inputs + [row("r8", reference=value, baseline=value, proposed=value)]
        self.assertEqual(sum(len(r[k]) for r in nine for k in ("reference", "baseline", "proposed")), 55296)
        self.assert_refused_before_source(envelope(*nine), "text_budget")

    def test_per_side_codepoint_limit_no_truncation(self):
        for field in ("reference", "baseline", "proposed"):
            with self.subTest(field=field):
                text = "\U0001f642" * 2048
                value = envelope(row(**{field: text}))
                compare, refusal = gate._load_v2()
                call = Mock(wraps=compare)
                with patch.object(gate, "_load_v2", return_value=(call, refusal)):
                    report = gate.compare_script_change_gate(value)
                sent = call.call_args.args[0]["rows"]
                expected_pair = {"reference": ("ABSTAIN", "ABSTAIN"), "baseline": ("ABSTAIN", "ACCEPT"), "proposed": ("ACCEPT", "ABSTAIN")}[field]
                self.assertEqual(tuple(report["rows"][0]["transition"].values()), expected_pair)
                if field == "reference":
                    self.assertTrue(all(r["reference"] == text for r in sent))
                else:
                    self.assertEqual(sent[0 if field == "baseline" else 1]["candidate"], text)
                self.assert_refused_before_source(envelope(row(**{field: text+"\U0001f642"})), "invalid_text")

    def test_empty_all_routes_and_zero_matrices(self):
        rows = [row(f"r{i}", route=r, reference="", baseline="", proposed="", **({"stipulated_minute": 0} if r == "hindi_tagged_clock" else {"stipulated_date": [1, 1, 1]} if r == "civil_date" else {})) for i, r in enumerate(ROUTES)]
        result = gate.compare_script_change_gate(envelope(*rows))
        self.assertEqual(result["proposal_status"], "REVIEW_PROPOSED_ABSTAIN")
        for route in ROUTES:
            self.assertEqual(result["route_transitions"][route]["transition_counts"], {x:{y:int(x==y=="ABSTAIN") for y in DECISIONS} for x in DECISIONS})
        single = gate.compare_script_change_gate(envelope(row()))
        for route in ROUTES[1:]:
            self.assertEqual(single["route_transitions"][route], {"transition_counts":{x:{y:0 for y in DECISIONS} for x in DECISIONS}, "flag_counts":{k:0 for k in gate.FLAGS}})

    def test_date_snapshot_mutation_after_capture_and_separate_lists(self):
        value = envelope(row("date-one", "civil_date", DATE, DATE, DATE, stipulated_date=[2031,5,19]))
        expected = gate.compare_script_change_gate(deepcopy(value))
        original_loader = gate._load_v2
        call_box = []
        def load_then_mutate():
            value["rows"][0]["stipulated_date"][0] = 1999
            value["rows"][0]["baseline"] = "changed by test caller"
            value["rows"][0]["proposed"] = "changed by test caller"
            compare, refusal = original_loader()
            def invoke(arg):
                a,b=arg["rows"]
                self.assertEqual(a["stipulated_date"], [2031,5,19])
                self.assertEqual(b["stipulated_date"], [2031,5,19])
                self.assertIsNot(a["stipulated_date"], b["stipulated_date"])
                self.assertIsNot(a["stipulated_date"], value["rows"][0]["stipulated_date"])
                self.assertEqual((a["candidate"],b["candidate"]),(DATE,DATE))
                call_box.append(1)
                return compare(arg)
            return invoke, refusal
        with patch.object(gate, "_load_v2", side_effect=load_then_mutate) as load:
            actual = gate.compare_script_change_gate(value)
        load.assert_called_once_with()
        self.assertEqual(call_box, [1])
        self.assertEqual(encoded(actual), encoded(expected))
        self.assertEqual(value["rows"][0]["stipulated_date"], [1999,5,19])

    def test_shared_date_list_and_fresh_output_objects(self):
        shared = [2031,5,19]
        value = envelope(row("date-a","civil_date", DATE, DATE, DATE, stipulated_date=shared), row("date-b","civil_date", DATE, DATE, DATE, stipulated_date=shared))
        compare, refusal = gate._load_v2()
        def invoke(arg):
            lists=[r["stipulated_date"] for r in arg["rows"]]
            self.assertTrue(all(x==shared and x is not shared for x in lists))
            self.assertEqual(len({id(x) for x in lists}), 4)
            return compare(arg)
        call=Mock(side_effect=invoke)
        with patch.object(gate,"_load_v2", return_value=(call,refusal)):
            first=gate.compare_script_change_gate(value)
        call.assert_called_once()
        second=gate.compare_script_change_gate(value)
        self.assertEqual(encoded(first), encoded(second))
        self.assertIs(value["rows"][0]["stipulated_date"], shared)
        self.assertIs(value["rows"][1]["stipulated_date"], shared)
        self.assertEqual(shared, [2031,5,19])
        first["rows"][0]["baseline_comparison"]["decision"]="REJECT"
        first["rows"][0]["flags"]["lost_accept"]=True
        first["route_transitions"]["civil_date"]["flag_counts"]["lost_accept"]=99
        self.assertEqual(second["rows"][0]["baseline_comparison"]["decision"],"ACCEPT")
        self.assertFalse(second["rows"][0]["flags"]["lost_accept"])
        self.assertEqual(second["route_transitions"]["civil_date"]["flag_counts"]["lost_accept"],0)

    def test_exact_builtin_and_non_json_boundary_refusals(self):
        class TrapDict(dict):
            def __len__(self): raise AssertionError("custom len")
            def __iter__(self): raise AssertionError("custom iterator")
        class TrapList(list):
            def __len__(self): raise AssertionError("custom len")
            def __iter__(self): raise AssertionError("custom iterator")
        class TrapStr(str):
            def __len__(self): raise AssertionError("custom len")
            def __eq__(self, other): raise AssertionError("custom equality")
            __hash__=str.__hash__
        class TrapInt(int):
            def __le__(self, other): raise AssertionError("custom compare")
        tests=[(TrapDict(envelope(row())),"invalid_gate"),(dict(schema=SCHEMA,rows=TrapList([row()])),"invalid_gate"),({"schema":SCHEMA,"rows":(row(),)},"invalid_gate"),({1:SCHEMA,"rows":[row()]},"invalid_gate"),({"schema":TrapStr(SCHEMA),"rows":[row()]},"invalid_schema"),(envelope(TrapDict(row())),"invalid_row_fields"),(envelope({1:"one","route":"inr_numeric","reference":NUM,"baseline":NUM,"proposed":NUM}),"invalid_row_fields"),(envelope(row(route=TrapStr("inr_numeric"))),"invalid_route"),(envelope(row(rid=TrapStr("one"))),"invalid_id")]
        for name in ("reference","baseline","proposed"):
            tests.append((envelope(row(**{name:TrapStr(NUM)})),"invalid_text"))
        for minute in (TrapInt(1117),True):
            tests.append((envelope(row("clock","hindi_tagged_clock",CLOCK,CLOCK,CLOCK,stipulated_minute=minute)),"invalid_stipulation"))
        for date in (TrapList([2031,5,19]),(2031,5,19),[TrapInt(2031),5,19],[2031,True,19]):
            tests.append((envelope(row("date","civil_date",DATE,DATE,DATE,stipulated_date=date)),"invalid_stipulation"))
        for n,(value,code) in enumerate(tests):
            with self.subTest(n=n): self.assert_refused_before_source(value,code)

    def test_no_ambient_v2_import_or_existing_source_changes(self):
        class Trap(types.ModuleType):
            def __getattribute__(self, name):
                if name in ("compare_batch_v2","BatchError"):
                    raise AssertionError("ambient adapter consulted")
                return super().__getattribute__(name)
        trap=Trap("typed_batch_v2")
        before_path=list(sys.path)
        with patch.dict(sys.modules,{"typed_batch_v2":trap}):
            result=gate.compare_script_change_gate(deepcopy(DEV[0]["input"]))
            self.assertIs(sys.modules["typed_batch_v2"],trap)
            self.assertNotIn("_cue_lab_pinned_script_change_v2",sys.modules)
        self.assertEqual(sys.path,before_path)
        self.assertEqual(encoded(result), encoded(DEV[0]["expected_result"]))
        self.assertEqual(sha256((HERE/"typed_batch.py").read_bytes()).hexdigest(),V1_SHA)
        self.assertEqual(sha256((HERE/"typed_batch_v2.py").read_bytes()).hexdigest(),V2_SHA)

    def test_fixed_v2_source_refusals_and_valid_copied_control(self):
        expected=gate.compare_script_change_gate(envelope(row()))
        for mode in ("changed","symlink","hardlink","fifo","oversize","missing","directory_symlink"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(prefix="cue-gate-source-") as location:
                root=Path(location)/"root";root.mkdir();directory=root/"field-batch";directory.mkdir()
                target=directory/"typed_batch_v2.py"
                if mode=="changed": target.write_bytes(b"# changed invented source\n")
                elif mode=="symlink":
                    other=root/"other.py";shutil.copyfile(HERE/"typed_batch_v2.py",other);target.symlink_to(other)
                elif mode=="hardlink":
                    other=root/"other.py";shutil.copyfile(HERE/"typed_batch_v2.py",other);os.link(other,target)
                elif mode=="fifo": os.mkfifo(target)
                elif mode=="oversize": target.write_bytes(b"x"*(gate.MAX_SOURCE_BYTES+1))
                elif mode=="directory_symlink":
                    directory.rmdir();other=root/"other";other.mkdir();shutil.copyfile(HERE/"typed_batch_v2.py",other/target.name);directory.symlink_to(other,target_is_directory=True)
                with patch.object(gate,"_SOURCE_ROOT",root),patch.object(gate,"compile",create=True,side_effect=AssertionError("must not compile")) as compile_trap:
                    with self.assertRaises(gate.GateError) as error:gate.compare_script_change_gate(envelope(row()))
                    self.assertEqual(error.exception.args,("module_integrity",));compile_trap.assert_not_called()
        with tempfile.TemporaryDirectory(prefix="cue-gate-valid-") as location:
            root=Path(location);(root/"field-batch").mkdir();(root/"currency-lab").mkdir()
            shutil.copyfile(HERE/"typed_batch_v2.py",root/"field-batch"/"typed_batch_v2.py")
            shutil.copyfile(ROOT/"currency-lab"/"inr_comparator.py",root/"currency-lab"/"inr_comparator.py")
            with patch.object(gate,"_SOURCE_ROOT",root):actual=gate.compare_script_change_gate(envelope(row()))
            self.assertEqual(encoded(actual),encoded(expected))
            (root/"currency-lab"/"inr_comparator.py").write_bytes(b"# changed local source\n")
            with patch.object(gate,"_SOURCE_ROOT",root):
                with self.assertRaises(gate.GateError) as error:gate.compare_script_change_gate(envelope(row()))
            self.assertEqual(error.exception.args,("module_integrity",))

    def test_defensive_malformed_v2_result_no_partial_report(self):
        class Refusal(ValueError): pass
        case=next(c for c in DEV if c["case_id"]=="already-unsafe")
        original=case["exact_v2_result"]
        bad=[None,[],{}, {**original,"schema":"wrong"}, {**original,"unexpected":True}]
        def mutate(function):
            copy=deepcopy(original);function(copy);bad.append(copy)
        mutate(lambda x:x["rows"].reverse())
        mutate(lambda x:x["rows"].pop())
        mutate(lambda x:x["rows"][0].update(id="not-the-generated-id"))
        mutate(lambda x:x["rows"][0].update(route="civil_date"))
        mutate(lambda x:x["rows"][0].update(extra=0))
        mutate(lambda x:x["rows"][0].update(comparison=[]))
        mutate(lambda x:x["rows"][0].update(comparison={}))
        mutate(lambda x:x["rows"][0]["comparison"].update(decision="UNKNOWN"))
        mutate(lambda x:x["rows"][0]["comparison"].update(decision=True))
        mutate(lambda x:x["route_counts"].pop("inr_numeric"))
        mutate(lambda x:x["route_counts"].update(unknown={"ACCEPT":0,"REJECT":0,"ABSTAIN":0}))
        mutate(lambda x:x["route_counts"]["inr_words"].pop("ABSTAIN"))
        mutate(lambda x:x["route_counts"]["inr_words"].update(unknown=0))
        # Equal-valued 2.0 still violates the exact integer count contract.
        self.assertIs(type(original["route_counts"]["inr_words"]["REJECT"]), int)
        self.assertEqual(original["route_counts"]["inr_words"]["REJECT"], 2)
        for value in (-1,True,1.0,2.0,999):mutate(lambda x,v=value:x["route_counts"]["inr_words"].update(REJECT=v))
        for i,result in enumerate(bad):
            with self.subTest(i=i):
                fake=Mock(return_value=result)
                with patch.object(gate,"_load_v2",return_value=(fake,Refusal)):
                    with self.assertRaises(gate.GateError) as error:gate.compare_script_change_gate(deepcopy(case["input"]))
                self.assertEqual(error.exception.args,("unexpected_batch_result",));fake.assert_called_once()

    def test_fixed_v2_error_mapping_without_message_echo(self):
        class Refusal(ValueError):pass
        class HostileMessage(Exception):
            def __str__(self):raise AssertionError("underlying exception formatted")
        sentinel="INVENTED_PRIVATE_SHAPED_SENTINEL"
        cases=[(Refusal("module_integrity"),"module_integrity"),(Refusal("comparison_failed"),"comparison_failed"),(Refusal("unexpected_comparison"),"unexpected_batch_result"),(Refusal("invalid_text"),"unexpected_batch_result"),(Refusal(sentinel),"unexpected_batch_result"),(Refusal("module_integrity",sentinel),"unexpected_batch_result"),(Exception(sentinel),"comparison_failed"),(HostileMessage(sentinel),"comparison_failed")]
        for err,code in cases:
            fake=Mock(side_effect=err)
            with patch.object(gate,"_load_v2",return_value=(fake,Refusal)):
                with self.assertRaises(gate.GateError) as error:gate.compare_script_change_gate(envelope(row()))
            self.assertEqual(error.exception.args,(code,));self.assertNotIn(sentinel,str(error.exception));fake.assert_called_once()


if __name__ == "__main__":
    unittest.main()

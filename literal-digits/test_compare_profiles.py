"""Opt-in fixed Indic decimal profile controls; no provider or language inference."""
import json
from pathlib import Path
import subprocess
import sys
import unicodedata
import unittest
from unittest.mock import patch

import compare_tokens as tool

CLI=Path(__file__).with_name("compare_tokens.py").resolve()
# Independent zero code points from Unicode 17.0 DerivedNumericType.txt;
# these test constants do not read the implementation's digit strings.
STARTS={"ascii":0x0030,"devanagari":0x0966,"bengali":0x09E6,
        "gurmukhi":0x0A66,"gujarati":0x0AE6,"odia":0x0B66,"tamil":0x0BE6,
        "telugu":0x0C66,"kannada":0x0CE6,"malayalam":0x0D66}
V1=("ascii","devanagari")
PROFILE=("--profile","indic-decimal-v2")


def token(name,seq):
    return "".join(chr(STARTS[name]+value) for value in seq)


def flags(left,right,profile=PROFILE):
    return (*profile,"--reference-digits",left,"--candidate-digits",right)


def frame(left,right):
    return (left+"\n"+right+"\n").encode("utf-8")


def run(raw,args):
    return subprocess.run([sys.executable,"-I","-S","-B",str(CLI),*args],input=raw,
                          capture_output=True,timeout=5,check=False)


def packed(state,reason,left,right,ls="resolved",rs="resolved",*,version=2):
    report=dict(schema=f"cue-lab-literal-digit-review/{version}",state=state,reason=reason,
                reference_status=ls,candidate_status=rs)
    if version==2:
        report.update(profile="indic-decimal-v2",declared_reference_digits=left if left in STARTS else None,
                      declared_candidate_digits=right if right in STARTS else None)
    return (json.dumps(report,separators=(",",":"))+"\n").encode("ascii")


class IndicProfile(unittest.TestCase):
    def exact(self,left,right,lc,rc,code,state,reason,ls="resolved",rs="resolved"):
        p=run(frame(left,right),flags(lc,rc))
        self.assertEqual((p.returncode,p.stdout,p.stderr),(code,packed(state,reason,lc,rc,ls,rs),b""))

    def test_exact_finite_alphabet_table(self):
        self.assertEqual(set(tool.INDIC_DECIMAL_V2),set(STARTS))
        self.assertEqual(set(tool.ALPHABETS),set(V1))
        seen=set()
        for name,zero in STARTS.items():
            digits=tool.INDIC_DECIMAL_V2[name]
            self.assertEqual(digits,"".join(chr(zero+i) for i in range(10)))
            self.assertEqual(len(set(digits)),10);self.assertFalse(set(digits)&seen)
            seen.update(digits)
            # Runtime UCD is used only as a control, never by the comparator.
            self.assertEqual([unicodedata.decimal(c) for c in digits],list(range(10)))
            self.assertEqual({unicodedata.category(c) for c in digits},{"Nd"})
        self.assertEqual(len(seen),100)

    def test_all_ordered_alphabet_pairs_all_single_positions(self):
        for left in STARTS:
            for right in STARTS:
                for i in range(10):
                    for j in range(10):
                        actual=tool.compare_indic_decimal_v2(token(left,[i]),token(right,[j]),left,right)
                        want="accept" if i==j else "reject"
                        reason="same-digit-sequence" if i==j else "different-digits"
                        self.assertEqual(actual,json.loads(packed(want,reason,left,right)))
                seq=[0,0,4,8,1,2,3,5,6,7,9]
                self.assertEqual(tool.compare_indic_decimal_v2(token(left,seq),token(right,seq),left,right)["state"],"accept")
                self.assertEqual(tool.compare_indic_decimal_v2(token(left,seq),token(right,seq[1:]),left,right)["reason"],"different-length")

    def test_actual_cli_all_alphabets_bidirectional_and_width(self):
        for name in STARTS:
            with self.subTest(alphabet=name):
                self.exact("0048",token(name,[0,0,4,8]),"ascii",name,0,"accept","same-digit-sequence")
                self.exact(token(name,[0,0,4,8]),"0048",name,"ascii",0,"accept","same-digit-sequence")
                self.exact("0048",token(name,[4,8]),"ascii",name,10,"reject","different-length")
                self.exact("0048",token(name,[0,0,8,4]),"ascii",name,10,"reject","different-digits")
        # A non-ASCII-to-non-ASCII pair is also an actual documented CLI.
        p=run(frame("૦૦૪૮","০০৪৮"),("--profile","indic-decimal-v2","--candidate-digits","bengali","--reference-digits","gujarati"))
        self.assertEqual((p.returncode,p.stdout,p.stderr),(0,packed("accept","same-digit-sequence","gujarati","bengali"),b""))

    def test_mixed_unsupported_and_confusable_positions_abstain(self):
        for name in STARTS:
            other="bengali" if name!="bengali" else "gujarati"
            mixed=token(name,[0])+token(other,[0])+token(name,[4,8])
            wrong=token(other,[0,0,4,8])
            self.exact("0048",mixed,"ascii",name,11,"abstain","unresolved-token",rs="outside-declared-alphabet")
            self.exact("0048",wrong,"ascii",name,11,"abstain","unresolved-token",rs="outside-declared-alphabet")
        # UCD decimal digits remain out of scope unless explicitly in this finite profile.
        for value in ("٠٠٤٨","۰۰۴۸","００４８","๐๐๔๘","෦෦෪෮","𑁦𑁦𑁪𑁮","᱐᱐᱔᱘"):
            self.exact("0048",value,"ascii","ascii",11,"abstain","unresolved-token",rs="outside-declared-alphabet")
        # Tamil confusable letters, traditional numerals and other historic numeric signs.
        for name,values in {
            "tamil":("க","உ","எ","அ","௰","௱","௲"),
            "telugu":("౸","౹"),
            "malayalam":("൰","൱","൲","൳"),
            "odia":("୲","୳"),
            "bengali":("৴","৵"),
        }.items():
            for value in values:
                candidate=token(name,[0,0,4])+value
                self.exact("0048",candidate,"ascii",name,11,"abstain","unresolved-token",rs="outside-declared-alphabet")

    def test_unknown_declaration_or_bad_syntax_has_no_fallback(self):
        for name in ("latn","deva","gujr","guru","orya","tamldec","hi-in","bn-in","unknown-alphabet"):
            self.exact("0048","0048","ascii",name,11,"abstain","unresolved-token",rs="unsupported-declaration")
        self.exact("","0","secret-declaration","ascii",11,"abstain","unresolved-token",ls="unsupported-declaration")
        for args in (("--profile","indic-decimal-v3","--reference-digits","ascii","--candidate-digits","tamil"),
                     ("--profile","indic-decimal-v2","--profile","indic-decimal-v2"),
                     ("--reference-digits","ascii","--candidate-digits","tamil","--profile","indic-decimal-v2"),
                     flags("ascii","Tamil"),flags("ascii","a"*33),flags("ascii","私密")):
            p=run(b"secret-token\nsecret-token\n",args)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",b"invalid_arguments\n"))
        p=run(b"unused",("--profile","indic-decimal-v2","--help"))
        self.assertEqual((p.returncode,p.stdout,p.stderr),(0,tool.PROFILE_USAGE,b""))


        # The new v2 Python function admits exact builtin strings only,
        # before token iteration, declaration hashing or equality.
        class CaseFolded(str):
            def __hash__(self):
                return hash(self.casefold())
            def __eq__(self,other):
                return isinstance(other,str) and self.casefold()==other.casefold()
        class Traps(str):
            def __len__(self):
                raise AssertionError("length entered")
            def __iter__(self):
                raise AssertionError("iteration entered")
            def __hash__(self):
                raise AssertionError("hash entered")
            def __eq__(self,other):
                raise AssertionError("equality entered")
        class StringSubclass(str):
            pass
        malformed = [
            (["01","2"],"02","ascii","ascii"),
            (("",),"0","ascii","ascii"),
            ("0",["0"],"ascii","ascii"),
            ("0",("",),"ascii","ascii"),
            ("0","0",CaseFolded("ASCII"),"ascii"),
            ("0","0","ascii",CaseFolded("ASCII")),
        ]
        for value in (None,True,0,b"0",[],{}):
            for slot in range(4):
                args=["0","0","ascii","ascii"]
                args[slot]=value
                malformed.append(tuple(args))
        for value in (StringSubclass("0"),Traps("ascii")):
            for slot in range(4):
                args=["0","0","ascii","ascii"]
                args[slot]=value
                malformed.append(tuple(args))
        for args in malformed:
            with self.assertRaisesRegex(TypeError,r"^Expected four ordinary string arguments\.$"):
                tool.compare_indic_decimal_v2(*args)
        # Ordinary unknown strings retain the unresolved v2 report, with
        # only known declaration names or null (no caller label echoed).
        self.assertEqual(tool.compare_indic_decimal_v2("0","0","ASCII","ascii"),
            json.loads(packed("abstain","unresolved-token","ASCII","ascii",
                              ls="unsupported-declaration")))

    def test_original_profile_exact_unchanged_response_and_unknown_rules(self):
        for name in STARTS:
            candidate=token(name,[0,0,4,8])
            old=run(frame("0048",candidate),flags("ascii",name,profile=()))
            if name in V1:
                wanted=(0,packed("accept","same-digit-sequence","ascii",name,version=1),b"")
            else:
                wanted=(11,packed("abstain","unresolved-token","ascii",name,rs="unsupported-declaration",version=1),b"")
            self.assertEqual((old.returncode,old.stdout,old.stderr),wanted)
        self.assertEqual(tool.compare("0048","০০৪৮","ascii","bengali"),json.loads(packed("abstain","unresolved-token","ascii","bengali",rs="unsupported-declaration",version=1)))
        p=run(b"unused",("--help",))
        self.assertEqual((p.returncode,p.stdout,p.stderr),(0,tool.USAGE,b""))

    def test_profile_token_and_raw_bounds_and_framing(self):
        for name in STARTS:
            self.exact("0"*32,token(name,[0]*32),"ascii",name,0,"accept","same-digit-sequence")
            self.exact("0",token(name,[0]*33),"ascii",name,11,"abstain","unresolved-token",rs="over-width")
        self.exact("","௦","ascii","tamil",11,"abstain","unresolved-token",ls="empty-token")
        for value in ("௦௦௪௮ "," ௦௦௪௮","௦௦-௪௮","+௦௦௪௮","௦௦.௪௮","௦௦\u200d௪௮","௦௦\u200c௪௮",
                      "\ufeff௦௦௪௮","௦௦௪௮\u2028","௦௦\x00௪௮","the code is ௦௦௪௮"):
            self.exact("0048",value,"ascii","tamil",11,"abstain","unresolved-token",rs="outside-declared-alphabet")
        for raw,error in [(b"",b"expected_two_lf_lines\n"),(b"0\r\n0\r\n",b"expected_two_lf_lines\n"),
                          (b"0\n0",b"expected_two_lf_lines\n"),(b"0\n0\nextra",b"expected_two_lf_lines\n"),
                          (b"0\n\xff\n",b"invalid_utf8\n"),(b"\xed\xa0\x80\n0\n",b"invalid_utf8\n"),
                          (b"0\n"+b"0"*1022+b"\n",b"input_limit\n")]:
            p=run(raw,flags("ascii","tamil"));self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b"",error))
        p=run(b"0\n"+b"0"*1021+b"\n",flags("ascii","tamil"))
        self.assertEqual((p.returncode,p.stdout,p.stderr),(11,packed("abstain","unresolved-token","ascii","tamil",rs="over-width"),b""))

    def test_v2_local_io_failures_are_not_abstentions(self):
        args=flags("ascii","tamil")
        with patch.object(tool.os,"isatty",return_value=True),patch.object(tool.os,"read",side_effect=AssertionError),patch.object(tool,"_emit",return_value=True) as emit:
            self.assertEqual(tool.main(args),2);emit.assert_called_once_with(2,b"stdin_tty\n")
        with patch.object(tool.os,"isatty",return_value=False),patch.object(tool.os,"read",side_effect=OSError),patch.object(tool,"_emit",return_value=True) as emit:
            self.assertEqual(tool.main(args),3);emit.assert_called_once_with(2,b"input_io\n")
        with patch.object(tool.os,"isatty",return_value=False),patch.object(tool.os,"read",side_effect=[frame("0","௦"),b""]),patch.object(tool.os,"write",side_effect=[1,10]) as write:
            self.assertEqual(tool.main(args),3);self.assertEqual(write.call_args.args,(2,b"output_io\n"))


if __name__=="__main__":
    unittest.main()

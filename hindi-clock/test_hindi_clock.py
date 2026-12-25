"""Local constructed grammar/arithmetic and visible reviewer regressions."""
import hashlib
import json
from pathlib import Path
import unittest

import hindi_clock as clock
from evaluate_clock import evaluate_controls

ROOT=Path(__file__).resolve().parent
LABELS=(
 ("workshop","कार्यशाला का आरंभ समय"),
 ("exhibition","प्रदर्शनी का प्रवेश समय"),
 ("reading","पठन सत्र का आरंभ समय"),
)
DEVA=str.maketrans("0123456789","०१२३४५६७८९")


def record(ctx, mode, token):
    return LABELS[ctx][1]+" ["+mode+"]: "+token+"।"


def script(text, deva):
    return text.translate(DEVA) if deva else text


def encode_h23(value, deva=False):
    h,m=divmod(value,60)
    return script(f"{h:02}:{m:02}",deva)


def encode_h12(value,deva=False,padded=False,upper=False):
    h,m=divmod(value,60)
    via12=h%12 or 12
    hour=f"{via12:02}" if padded else str(via12)
    period="am" if h<12 else "pm"
    return script(f"{hour}:{m:02}",deva)+" "+(period.upper() if upper else period)


class Tests(unittest.TestCase):
    def supported(self,field,exact,*,ctx,mode,digit_script,hour,minute,meridiem):
        out=clock.parse_field(field)
        self.assertTrue(out["supported"],(field,out))
        h,m=divmod(exact,60)
        self.assertEqual(out,{"supported":True,"reason":"parsed_exact_machine_clock",
          "context":LABELS[ctx][0],"mode":mode,"digit_script":digit_script,
          "minute_of_day":exact,"canonical_ascii_hhmm":f"{h:02}:{m:02}",
          "hour_component":hour,"minute_component":minute,"meridiem":meridiem})
        return out

    def unsupported(self,field,reason=None):
        out=clock.parse_field(field)
        self.assertFalse(out["supported"],(field,out))
        for k in ("minute_of_day","canonical_ascii_hhmm","hour_component","minute_component","meridiem"):
            self.assertIsNone(out[k],(field,k))
        if reason is not None:
            self.assertEqual(out["reason"],reason)
        return out

    def test_h23_every_minute_both_scripts(self):
        self.assertEqual(clock.CONTEXTS,LABELS)
        # All 1440 minute values, two allowed scripts, rotating the fixed labels.
        for n in range(1440):
            h,m=divmod(n,60);ctx=n%3
            for d in (False,True):
                self.supported(record(ctx,"h23",encode_h23(n,d)),n,ctx=ctx,mode="h23",
                   digit_script="devanagari" if d else "ascii",hour=h,minute=m,meridiem=None)

    def test_h12_every_minute_script_width_and_meridiem_case(self):
        # Two scripts × two width-generation choices × two exact cases.
        # Padded/unpadded generation sometimes has identical surface (10..12).
        for n in range(1440):
            h,m=divmod(n,60);ctx=(n+1)%3
            for d in (False,True):
                for padded in (False,True):
                    for upper in (False,True):
                        self.supported(record(ctx,"h12",encode_h12(n,d,padded,upper)),n,
                          ctx=ctx,mode="h12",digit_script="devanagari" if d else "ascii",
                          hour=h%12 or 12,minute=m,meridiem="am" if h<12 else "pm")

    def test_exact_cycle_bridge_and_changed_value_all_minutes(self):
        for n in range(1440):
            ctx=n%3
            x=record(ctx,"h23",encode_h23(n,True))
            y=record(ctx,"h12",encode_h12(n,False,False,True))
            z=record(ctx,"h12",encode_h12((n+1)%1440,True,True,False))
            half=record(ctx,"h23",encode_h23((n+720)%1440,False))
            for a,b,c in ((x,y,"ACCEPT"),(y,x,"ACCEPT"),(x,z,"REJECT"),(y,half,"REJECT")):
                result=clock.compare(a,b,stipulated_minute=n)
                self.assertEqual(result["decision"],c)
                self.assertEqual(result["reference"]["minute_of_day"],n)
                self.assertEqual(result["stipulated_minute"],n)

    def test_h23_invalid_numeric_range_grid(self):
        for d in (False,True):
            for h in range(24,100):
                for m in range(60):
                    self.unsupported(record(0,"h23",script(f"{h:02}:{m:02}",d)),"clock_out_of_range")
            for h in range(24):
                for m in range(60,100):
                    self.unsupported(record(1,"h23",script(f"{h:02}:{m:02}",d)),"clock_out_of_range")

    def test_h12_invalid_hour_and_minute_boundaries(self):
        for d in (False,True):
            for h in (0,*range(13,100)):
                for m in (0,59):
                    for mer in ("am","AM","pm","PM"):
                        self.unsupported(record(0,"h12",script(f"{h:02}:{m:02}",d)+" "+mer),"clock_out_of_range")
            for h in range(1,13):
                for m in range(60,100):
                    for mer in ("am","pm"):
                        self.unsupported(record(2,"h12",script(f"{h:02}:{m:02}",d)+" "+mer),"clock_out_of_range")

    def test_mixed_digit_masks_and_disallowed_sets(self):
        # All non-uniform masks on prescribed 4-digit and 3-digit surfaces.
        for raw,mode,suffix in (("1015","h23",""),("0115","h12"," am"),("115","h12"," PM")):
            for mask in range(1,(1<<len(raw))-1):
                a="".join(script(ch,bool(mask&(1<<i))) for i,ch in enumerate(raw))
                token=a[:-2]+":"+a[-2:]+suffix
                self.unsupported(record(1,mode,token),"mixed_digit_scripts")
        for token in ("١٠:١٥","۱۰:۱۵","১০:১৫","௧௦:௧௫","１０:１５","𝟙𝟘:𝟙𝟝","¹⁰:¹⁵",
                      "1٠:15","१٠:१५","1O:15","I0:15","10:1⑤","1\u200d:15","10:१\ud800","10:1\u202e"):
            self.unsupported(record(0,"h23",token),"unsupported_digit_set")
        # Air-tight script guard concerns token only; ASCII tag digits fixed.
        supported=clock.parse_field(record(2,"h23","१०:१५"))
        self.assertEqual(supported["digit_script"],"devanagari")

    def test_strict_mode_width_meridiem_context_and_punctuation(self):
        for token in ("7:05","007:05","10:5","10.15","10：15","10:15:00","10:15 PM",
                      "am 10:15","10:15 IST","10:15।","10:15?","10:15  "," 10:15",
                      "+1:05","10:15 pm/am","10:15 या 11:15","दो:पाँच"):
            self.unsupported(record(0,"h23",token))
        for token in ("10:15","10:15 "," 10:15 am","10:15am","10:15  am","10:15 a.m.",
                      "10:15 Am","10:15 aM","10:15 Pm","10:15 pM","am 10:15",
                      "10:15\u00a0am","10:15\tAM","10:15 पूर्वाह्न","सुबह 10:15",
                      "10:15 रात","010:15 am","10:5 AM","10:15 AM PM"):
            self.unsupported(record(0,"h12",token))
        for mode in ("h24","h11","H23","H12","24h","12h","h23 "," h12","h२३",""):
            self.unsupported(record(0,mode,"10:15"))
        base=record(0,"h23","10:15")
        for old,new in (
            ("कार्यशाला","कार्यशालाएँ"),("आरंभ","आरम्भ"),("का","के"),
            (" का "," का  "),(" समय "," समय\u00a0"),("[h23]","(h23)"),
            ("]: ","]:  "),("]: ","] : "),("]: ","]:"),
            ("।","."),("।","।।"),("।","!"),("।","?"),("कार्यशाला","लगभग कार्यशाला"),
            ("कार्यशाला","कार्य\u200dशाला"),("कार्यशाला","\u202eकार्यशाला")):
            self.unsupported(base.replace(old,new))
        for v in (" "+base,base+" ",base+"\n",base[:-1]+" या 11:00।",
                  "कल "+base,base[:-1]+" UTC।",LABELS[0][1]+": 10:15।",""):
            self.unsupported(v)

    def test_nonstring_codepoint_cap_and_no_partial_echo(self):
        class S(str):
            pass
        for v in (None,0,True,1.2,[],{},b"abc",S(record(0,"h23","10:15"))):
            self.unsupported(v,"non_string")
        for ch in ("अ","😀","\ud800"):
            self.assertNotEqual(self.unsupported(ch*160)["reason"],"length_cap")
            self.unsupported(ch*161,"length_cap")
        out=self.unsupported(record(0,"h12","12:65 PM"),"clock_out_of_range")
        self.assertEqual(out["context"],"workshop")
        self.assertEqual(out["mode"],"h12")
        self.assertEqual(out["digit_script"],"ascii")
        self.assertNotIn("12:65",str(out))

    def test_stipulated_reference_and_context_guard_preserve_supported_traces(self):
        a=record(0,"h23","१२:००");b=record(0,"h12","12:00 PM")
        for v in (None,True,720.0,"720",-1,1440,[],{},{"minute":720}):
            out=clock.compare(a,b,stipulated_minute=v)
            self.assertEqual((out["decision"],out["reason"],out["stipulated_minute"]),("ABSTAIN","invalid_stipulated_minute",None))
            self.assertEqual(out["reference"]["minute_of_day"],720)
            self.assertEqual(out["candidate"]["minute_of_day"],720)
        out=clock.compare(a,b,stipulated_minute=721)
        self.assertEqual((out["decision"],out["reason"]),("ABSTAIN","reference_stipulation_mismatch"))
        self.assertEqual(out["stipulated_minute"],721)
        self.assertEqual(out["reference"]["minute_of_day"],720)
        for ctx in (1,2):
            for value in (0,720,1439):
                out=clock.compare(a,record(ctx,"h23",encode_h23(value)),stipulated_minute=720)
                self.assertEqual((out["decision"],out["reason"]),("ABSTAIN","context_mismatch"))
                self.assertEqual(out["reference"]["minute_of_day"],720)
                self.assertEqual(out["candidate"]["minute_of_day"],value)
        out=clock.compare("bad",b,stipulated_minute=720)
        self.assertEqual((out["decision"],out["reason"]),("ABSTAIN","reference_unsupported"))
        self.assertIsNone(out["reference"]["minute_of_day"])
        self.assertEqual(out["candidate"]["minute_of_day"],720)
        with self.assertRaises(TypeError):clock.compare(a,b)

    def test_in_memory_evaluator_closed_schema_and_discordance(self):
        row={"id":"T","family":"invented","reference":record(0,"h23","12:00"),
             "candidate":record(0,"h12","12:00 pm"),"stipulated_minute":720,
             "expected":"ACCEPT","expected_reference_minute":720,"expected_candidate_minute":720}
        out=evaluate_controls([row],cohort="development")
        self.assertEqual((out["decision_matches"],out["side_matches"],out["exact_row_matches"]),(1,2,1))
        # A synthetic deliberately wrong side label and wrong decision is retained.
        wrong={**row,"expected":"ABSTAIN","expected_candidate_minute":None}
        out=evaluate_controls([wrong],cohort="independent_reviewer")
        self.assertEqual(out["false_decisive"],1)
        self.assertEqual(out["side_matches"],1)
        self.assertEqual(len(out["discordances"]),1)
        for value in ([],{},{"x":["invented"]},True,None):
            out=evaluate_controls([{**row,"reference":value,"expected":"ABSTAIN","expected_reference_minute":None}],cohort="development")
            self.assertEqual(out["exact_row_matches"],1)
        for rows in ([row,row],[{**row,"unexpected":1}],[{**row,"expected_reference_minute":True}],
                     [{**row,"expected":"REJECT"}],[{**row,"stipulated_minute":False}],
                     [{**row,"reference":object()}],[{**row,"candidate":float("nan")}]):
            with self.assertRaises(ValueError):evaluate_controls(rows,cohort="development")
        with self.assertRaises(ValueError):evaluate_controls([row],cohort="live")

    def test_exact_frozen_development(self):
        raw=(ROOT/"development-controls.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),"b0147b956f191bb6d25bb7ca2d0b91b25c6838fb8e10a10a9aee2a6123152657")
        controls=json.loads(raw)["controls"]
        out=evaluate_controls(controls,cohort="development")
        self.assertEqual(out["total"],120)
        self.assertEqual(out["decision_matches"],120)
        self.assertEqual(out["side_matches"],240)
        self.assertEqual(out["exact_row_matches"],120)
        self.assertEqual(out["decisive"],60)
        self.assertEqual(out["false_decisive"],0)
        self.assertEqual(out["discordances"],[])


    def test_visible_independent_reviewer_regression(self):
        raw=(ROOT/"reviewer-controls.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),"62cc4e42baeab444deb6bfb5c7a0b25c599641cdc675029d7cdd8b1a0ce0cb28")
        controls=json.loads(raw)["controls"]
        report=evaluate_controls(controls,cohort="independent_reviewer")
        self.assertEqual(report["total"],72)
        self.assertEqual(report["expected_counts"],{"ACCEPT":18,"REJECT":18,"ABSTAIN":36})
        self.assertEqual(report["observed_counts"],report["expected_counts"])
        self.assertEqual(report["decision_matches"],72)
        self.assertEqual(report["side_matches"],144)
        self.assertEqual(report["exact_row_matches"],72)
        self.assertEqual(report["decisive"],36)
        self.assertEqual(report["false_decisive"],0)
        self.assertEqual(report["discordances"],[])
        supported=unsupported=0
        for rec in report["rows"]:
            for side in ("reference","candidate"):
                trace=rec["comparison"][side]
                if trace["supported"]:
                    supported+=1
                    hour=trace["hour_component"]
                    minute=trace["minute_component"]
                    self.assertIn(trace["digit_script"],("ascii","devanagari"))
                    self.assertIn(trace["context"],("workshop","exhibition","reading"))
                    self.assertTrue(0<=minute<=59)
                    if trace["mode"]=="h23":
                        self.assertTrue(0<=hour<=23)
                        self.assertIsNone(trace["meridiem"])
                        canonical_hour=hour
                    else:
                        self.assertEqual(trace["mode"],"h12")
                        self.assertTrue(1<=hour<=12)
                        self.assertIn(trace["meridiem"],("am","pm"))
                        canonical_hour=hour%12+(12 if trace["meridiem"]=="pm" else 0)
                    self.assertEqual(trace["minute_of_day"],60*canonical_hour+minute)
                    self.assertEqual(trace["canonical_ascii_hhmm"],f"{canonical_hour:02}:{minute:02}")
                else:
                    unsupported+=1
                    for key in ("minute_of_day","canonical_ascii_hhmm","hour_component","minute_component","meridiem"):
                        self.assertIsNone(trace[key])
        self.assertEqual((supported,unsupported),(113,31))


if __name__=="__main__":unittest.main(verbosity=2)

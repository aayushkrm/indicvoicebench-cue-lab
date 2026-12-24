"""Offline typed policy tests and constructed arithmetic properties."""
import json, unittest, tempfile, hashlib
from pathlib import Path
from inr_comparator import compare, parse_field, DEVA, ASCII
from evaluate_controls import evaluate, strict_json, load_exact

HERE=Path(__file__).parent
DEV_SHA="79a47471b4b7087c502cd6e466da32ec45daf13655116c3645ff64b911d47133"
def stmt(amount,ctx="ticket"):
    return {"ticket":f"The ticket price is {amount}.",
            "deposit":f"The deposit amount is {amount}.",
            "booking":f"The booking fee is {amount}."}[ctx]
def deva(text):return text.translate(str.maketrans(ASCII,DEVA))
def indian(whole):
    s=str(whole)
    if len(s)<=3:return s
    tail=s[-3:]; head=s[:-3]; chunks=[]
    while head:
        chunks.append(head[-2:])
        head=head[:-2]
    return ",".join(reversed(chunks))+","+tail
def written(minors):
    return f"₹{minors//100}.{minors%100:02d}"
def parts(minors):
    return f"{minors//100} Indian rupees and {minors%100:02d} paise"

class PolicyTests(unittest.TestCase):
    def test_exact_development(self):
        data=load_exact(HERE/"development-controls.json",DEV_SHA)
        result=evaluate(data["cases"])
        self.assertEqual(result["label_agreement_count"],100)
        self.assertEqual(result["decisive_count"],44)
        self.assertEqual(result["false_decisive_count"],0)
        self.assertEqual(result["matrix_expected_to_actual"]["ABSTAIN"]["ABSTAIN"],56)
    def test_same_context(self):
        for ctx in ("ticket","deposit","booking"):
            self.assertEqual(compare(stmt("₹13.2",ctx),stmt("INR 13.20",ctx))["decision"],"ACCEPT")
    def test_context_mismatch(self):
        result=compare(stmt("₹13","deposit"),stmt("₹14","booking"))
        self.assertEqual(result["reason"],"context_mismatch")
        self.assertEqual(result["decision"],"ABSTAIN")
    def test_exact_context(self):
        for text in ("the ticket price is ₹1."," The ticket price is ₹1.","The ticket price is ₹1. ","The ticket price is ₹1","The ticket price is ₹1.\n","The ticket price is\u00a0₹1."):
            self.assertFalse(parse_field(text)["supported"])
    def test_modal_negation(self):
        for text in ("The ticket price might be ₹3.","The ticket price is not ₹3.","The ticket price is about ₹3.","The ticket price is at least ₹3."):
            self.assertEqual(compare(stmt("₹3"),text)["decision"],"ABSTAIN")
    def test_exact_grammar_forms(self):
        for s in ("₹43.08","₹ 43.08","INR 43.08","43.08 INR","43.08 Indian rupees","43 Indian rupees and 8 paise"):
            self.assertEqual(parse_field(stmt(s))["minor_units"],4308)
    def test_case_and_token(self):
        for s in ("inr 2","Inr 2","Rs. 2","Rs 2","2 rupees","2 paisa","2 Indian Rupees","2₹","₹2 INR","INR2","₹ ₹2","USD 2"):
            with self.subTest(s=s): self.assertFalse(parse_field(stmt(s))["supported"])
    def test_separators(self):
        for s in (" ","\u00a0","\u202f"):
            self.assertEqual(parse_field(stmt("INR"+s+"47.3"))["minor_units"],4730)
            self.assertEqual(parse_field(stmt("₹"+s+"47.30"))["minor_units"],4730)
            self.assertEqual(parse_field(stmt(s.join(("47","Indian","rupees","and","30","paise"))))["minor_units"],4730)
    def test_other_whitespace(self):
        for s in ("\t","\n","\u2002","\u2003","  ","\u00a0\u00a0",""):
            self.assertFalse(parse_field(stmt("INR"+s+"47.3"))["supported"])
    def test_fraction_exact(self):
        for s,v in [("₹2",200),("₹2.0",200),("₹2.5",250),("₹2.05",205),("₹0.00",0),("₹0.01",1)]:
            self.assertEqual(parse_field(stmt(s))["minor_units"],v)
    def test_fraction_unsupported(self):
        for s in ("₹.5","₹1.","₹1.000","₹1.2.3","₹1,5","₹1.2,3","₹1e3"):
            self.assertFalse(parse_field(stmt(s))["supported"])
    def test_explicit_components(self):
        for p in ("0","00","1","01","9","09","10","99"):
            self.assertEqual(parse_field(stmt(f"11 Indian rupees and {p} paise"))["minor_units"],1100+int(p))
    def test_component_unsupported(self):
        for s in ("11.0 Indian rupees and 1 paisa","11 Indian rupees and 000 paise","11 Indian rupees and 100 paise","11 Indian rupees and -1 paisa","11 Indian rupees and 1.2 paise","11 Indian rupees and 1 paise and 2 paise"):
            self.assertFalse(parse_field(stmt(s))["supported"])
    def test_grouping_exact(self):
        for s,v in (("₹1,234","1234"),("₹12,345","12345"),("₹123,456","123456"),("₹1,23,456","123456"),("₹12,34,56,789","123456789"),("₹123,456,789","123456789")):
            self.assertEqual(parse_field(stmt(s))["minor_units"],int(v)*100)
    def test_malformed_groups(self):
        for s in ("₹1,23","₹1,234,56","₹1,23,4567","₹1,,234","₹,123","₹01,234","₹1,23,45","₹1 234","₹1.234,56","₹1,2,345","₹00","₹012","₹0,000"):
            with self.subTest(s=s):self.assertFalse(parse_field(stmt(s))["supported"])
    def test_digit_cap(self):
        for s in ("₹1000000000","₹1,000,000,000","₹1,00,00,00,000","₹100000000000000000000"):
            r=parse_field(stmt(s));self.assertFalse(r["supported"])
            self.assertEqual(r["reason"],"integer_digit_cap")
        self.assertEqual(parse_field(stmt("₹99,99,99,999.99"))["minor_units"],99999999999)
    def test_no_signs(self):
        for s in ("₹-1","₹−1","₹+1","(₹1)","₹1–2"):
            self.assertFalse(parse_field(stmt(s))["supported"])
    def test_supported_digits(self):
        side=parse_field(stmt("₹१२,३४,५६७.८९"))
        self.assertEqual((side["digit_script"],side["minor_units"]),("devanagari",123456789))
        self.assertEqual(compare(stmt("INR 1234567.89"),stmt("₹१२,३४,५६७.८९"))["decision"],"ACCEPT")
    def test_mixed_digit_scripts(self):
        for s in ("₹१2","₹१२.5","₹11.५०","१ Indian rupee and 1 paisa","1 Indian rupee and ०१ paisa"):
            r=parse_field(stmt(s));self.assertFalse(r["supported"]);self.assertEqual(r["reason"],"mixed_digit_scripts")
    def test_other_digit_systems(self):
        for s in ("₹٣٢","₹３２","₹৩২","₹²","₹Ⅻ","₹𝟛"):
            self.assertEqual(parse_field(stmt(s))["reason"],"unsupported_numeric_script")
    def test_category_c(self):
        for ch in ("\u0000","\u001b","\u200b","\u200d","\u202e","\u200f","\ue000","\ud800"):
            self.assertEqual(parse_field(stmt("₹4"+ch+"2"))["reason"],"disallowed_codepoint")
    def test_nonstring_and_cap(self):
        for value in (None,17,1.0,True,{},[],b"INR 1"): self.assertEqual(parse_field(value)["reason"],"non_string")
        self.assertEqual(parse_field("a"*161)["reason"],"length_cap")
    def test_different_context_cannot_reject(self):
        self.assertEqual(compare(stmt("₹999"),stmt("₹12","booking"))["decision"],"ABSTAIN")
    def test_unsupported_reference(self):
        result=compare(stmt("Rs. 99"),stmt("₹9"))
        self.assertEqual(result["reason"],"reference_unsupported")
        self.assertIsNone(result["reference"]["minor_units"])
    def test_zero_not_null(self):
        r=compare(stmt("₹0"),stmt("0 Indian rupees and 00 paise"))
        self.assertEqual(r["decision"],"ACCEPT")
        self.assertEqual(r["reference"]["minor_units"],0)
        self.assertIsNone(compare(stmt("0"),stmt("₹0"))["reference"]["minor_units"])
    def test_reversed_decisions(self):
        for a,b in ((stmt("₹4"),stmt("₹5")),(stmt("₹4"),stmt("INR 4")),(stmt("₹4"),stmt("Rs 4"))):
            self.assertEqual(compare(a,b)["decision"],compare(b,a)["decision"])
    def test_strict_evaluator(self):
        with self.assertRaises(ValueError): strict_json(b'{"x":1,"x":2}')
        with self.assertRaises(ValueError): strict_json(b'{"x":NaN}')
        row={"id":"1","family":"fixture","reference":stmt("₹1"),"candidate":stmt("₹1"),"expected":"ACCEPT"}
        with self.assertRaises(ValueError): evaluate([row,row])
        with self.assertRaises(ValueError): evaluate([{**row,"unknown":1}])
        with self.assertRaises(ValueError): evaluate([{**row,"expected":"YES"}])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"data.json";p.write_text("{}")
            with self.assertRaises(ValueError):load_exact(p,"0"*64)

class ConstructedArithmeticProperties(unittest.TestCase):
    """Arithmetic consistency only; not population coverage or real text accuracy."""
    def test_all_minor_units_zero_to_9999(self):
        for amount in range(10000):
            a=stmt(written(amount)); b=stmt(parts(amount)); d=stmt(deva(written(amount)))
            self.assertEqual(parse_field(a)["minor_units"],amount)
            self.assertEqual(parse_field(b)["minor_units"],amount)
            self.assertEqual(parse_field(d)["minor_units"],amount)
            self.assertEqual(compare(a,b)["decision"],"ACCEPT")
            self.assertEqual(compare(a,d)["decision"],"ACCEPT")
            self.assertEqual(compare(b,stmt(written(amount+1)))["decision"],"REJECT")
    def test_grouped_boundary_amounts(self):
        vals={0,1,9,10,99,100,999999999}
        for k in range(1,10):
            for delta in (-1,0,1):
                n=10**k+delta
                if 0<=n<=999999999:vals.add(n)
        for n in sorted(vals):
            for p in (0,1,9,10,99):
                a=stmt(f"₹{n}.{p:02d}")
                b=stmt(f"₹{indian(n)}.{p:02d}")
                c=stmt(f"{n:,} Indian rupees and {p:02d} paise")
                self.assertEqual(parse_field(b)["minor_units"],n*100+p)
                self.assertEqual(parse_field(c)["minor_units"],n*100+p)
                self.assertEqual(compare(a,b)["decision"],"ACCEPT")
                self.assertEqual(compare(b,c)["decision"],"ACCEPT")
    def test_one_decimal_digit_exact_tens(self):
        for n in (0,1,29,999,123456,999999999):
            for p in range(10):
                a=stmt(f"₹{n}.{p}")
                b=stmt(f"{n} Indian rupees and {p*10:02d} paise")
                self.assertEqual(compare(a,b)["decision"],"ACCEPT")
                if p: self.assertEqual(compare(a,stmt(f"₹{n}.0{p}"))["decision"],"REJECT")

if __name__=="__main__": unittest.main(verbosity=2)

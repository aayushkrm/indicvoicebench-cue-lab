"""Offline build integrity and inert fixture embedding tests."""
from pathlib import Path
from html.parser import HTMLParser
from unittest.mock import patch
import base64, hashlib, importlib.util, json, tempfile, shutil, unittest
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("cue_build",ROOT/"tools/build.py")
build=importlib.util.module_from_spec(spec);spec.loader.exec_module(build)
class Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False);self.csp=None;self.cur=None;self.blocks=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="meta" and attrs.get("http-equiv")=="Content-Security-Policy":self.csp=attrs["content"]
        if tag in ("script","style"):self.cur=(tag,attrs,[])
    def handle_data(self,data):
        if self.cur:self.cur[2].append(data)
    def handle_endtag(self,tag):
        if self.cur and self.cur[0]==tag:
            t,a,d=self.cur;self.blocks.append((t,a,"".join(d)));self.cur=None

class BuildTests(unittest.TestCase):
    def test_hash_csp_matches_exact_emitted_scripts_and_style(self):
        reader=Reader();reader.feed(build.build().decode("utf-8"))
        self.assertNotIn("unsafe-inline",reader.csp)
        self.assertNotIn("unsafe-eval",reader.csp)
        self.assertIn("connect-src 'none'",reader.csp)
        executable=[content for tag,attrs,content in reader.blocks if tag=="style" or tag=="script" and attrs.get("type")!="application/json"]
        self.assertEqual(len(executable),3)
        for content in executable:
            digest=base64.b64encode(hashlib.sha256(content.encode("utf-8")).digest()).decode("ascii")
            self.assertIn("'sha256-"+digest+"'",reader.csp)
        self.assertEqual(build.build(),(ROOT/"index.html").read_bytes())

    def test_literal_fixture_data_cannot_escape_or_trigger_marker_pass(self):
        with tempfile.TemporaryDirectory()as d:
            temp=Path(d)
            shutil.copytree(ROOT/"data",temp/"data");shutil.copytree(ROOT/"src",temp/"src")
            p=temp/"data/examples.json";obj=json.loads(p.read_text())
            sentinel="</script><script>window.__unexpected=1</script> /*__POLICY__*/ /*__UI__*/"
            obj["examples"][0]["title"]=sentinel;p.write_text(json.dumps(obj))
            with patch.object(build,"ROOT",temp):
                reader=Reader();reader.feed(build.build().decode("utf-8"))
            self.assertEqual(sum(tag=="script" for tag,_,_ in reader.blocks),3)
            embedded=next(content for tag,attrs,content in reader.blocks if tag=="script" and attrs.get("id")=="example-data")
            self.assertNotIn("<script>",embedded)
            self.assertEqual(json.loads(embedded)["examples"][0]["title"],sentinel)

    def test_invalid_template_or_inline_closing_tags_rejected(self):
        with tempfile.TemporaryDirectory()as d:
            temp=Path(d);shutil.copytree(ROOT/"data",temp/"data");shutil.copytree(ROOT/"src",temp/"src")
            p=temp/"src/index.template.html";original=p.read_text()
            with patch.object(build,"ROOT",temp):
                p.write_text(original+"/*__DATA__*/")
                with self.assertRaises(ValueError):build.build()
                p.write_text(original)
                u=temp/"src/ui.js";old=u.read_text();u.write_text(old+"\n// </script>\n")
                with self.assertRaises(ValueError):build.build()
                u.write_text(old)
                css=temp/"src/style.css";css.write_text(css.read_text()+"\n/* </STYLE> */")
                with self.assertRaises(ValueError):build.build()

if __name__=="__main__":unittest.main()

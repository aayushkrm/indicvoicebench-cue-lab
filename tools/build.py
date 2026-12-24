"""Deterministic standalone synthetic demo builder, standard library only."""
from pathlib import Path
import argparse,json
ROOT=Path(__file__).resolve().parents[1]
def build():
 data=json.dumps(json.loads((ROOT/"data/examples.json").read_text()),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
 template=(ROOT/"src/index.template.html").read_text()
 css=(ROOT/"src/style.css").read_text()
 policy=(ROOT/"src/cue-check.js").read_text()
 ui=(ROOT/"src/ui.js").read_text()
 assert "</script" not in policy.lower() and "</script" not in ui.lower()
 return template.replace("/*__CSS__*/",css).replace("/*__DATA__*/",data).replace("/*__POLICY__*/",policy).replace("/*__UI__*/",ui).encode()
if __name__=="__main__":
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--check",action="store_true");a=p.parse_args();out=ROOT/"index.html";b=build()
 if a.check:
  if out.read_bytes()!=b:raise SystemExit("Build differs from standalone HTML")
  print("Standalone build verified.")
 else:out.write_bytes(b);print("Wrote standalone HTML")

"""Load only the exact six authored public Cue Lab examples, never arbitrary input."""
from __future__ import annotations
from pathlib import Path
import hashlib
import os
import stat
import re
import sys
from transport import FixtureError,require,strict_json,print_json

FIXTURE_PATH=Path(__file__).resolve().parents[1]/"data"/"examples.json"
FIXTURE_SHA256="03258460739c45763039a79f8a4af22259a16589aa35047f7be818d2d89714fe"
MAX_FIXTURE_BYTES=16*1024
FIXTURE_BYTES=2442
LABELS=("accept","reject","abstain")

def _text(value):
    return isinstance(value,str) and 0<len(value)<=480 and all(32<=ord(c)<=126 for c in value)

def _fingerprint(info):
    return (info.st_dev,info.st_ino,info.st_mode,info.st_size,info.st_mtime_ns,info.st_ctime_ns)

def get_catalog():
    try:
        # Reject special files/direct symlinks before opening. Compare the
        # selected regular file with the opened descriptor; O_NONBLOCK also
        # prevents a blocking special-file swap on supporting platforms.
        selected=os.lstat(FIXTURE_PATH)
        require(stat.S_ISREG(selected.st_mode) and selected.st_ino!=0
                and selected.st_size==FIXTURE_BYTES,
                "The authored fixture catalog must be the pinned regular file.")
        fingerprint=_fingerprint(selected)
        flags=os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0)|getattr(os,"O_BINARY",0)|getattr(os,"O_CLOEXEC",0)
        fd=os.open(FIXTURE_PATH,flags)
        try:
            before=os.fstat(fd)
            require(stat.S_ISREG(before.st_mode) and _fingerprint(before)==fingerprint,
                    "The authored fixture catalog changed before validation.")
            with os.fdopen(fd,"rb",closefd=False)as stream:raw=stream.read(FIXTURE_BYTES+1)
            require(_fingerprint(os.fstat(fd))==fingerprint and _fingerprint(os.lstat(FIXTURE_PATH))==fingerprint,
                    "The authored fixture catalog changed during validation.")
        finally:
            os.close(fd)
    except (OSError,ValueError):
        raise FixtureError("Cannot read the fixed authored fixture catalog.") from None
    require(len(raw)==FIXTURE_BYTES and hashlib.sha256(raw).hexdigest()==FIXTURE_SHA256,
            "The authored fixture catalog does not match its pinned public source.")
    obj=strict_json(raw,MAX_FIXTURE_BYTES)
    require(set(obj)=={"schema","status","examples"} and obj["schema"]=="cue-lab-synthetic/1" and
            obj["status"]=="authored invented text examples only" and isinstance(obj["examples"],list) and len(obj["examples"])==6,
            "Unexpected authored fixture catalog.")
    catalog={}
    for row in obj["examples"]:
        require(isinstance(row,dict) and set(row)=={"id","number","kind","title","cue","reference","candidates"},
                "Unexpected authored fixture row.")
        id_=row["id"];kind=row["kind"];cue=row["cue"]
        require(isinstance(id_,str) and re.fullmatch(r"[a-z][a-z0-9-]{0,30}",id_) and id_ not in catalog,
                "Invalid authored fixture identifier.")
        require(kind in ("clock","identifier") and _text(row["title"]) and _text(row["reference"]),
                "Invalid authored fixture fields.")
        require(isinstance(cue,str) and bool(re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]" if kind=="clock" else r"[0-9]{1,32}",cue)),
                "Invalid stipulated field.")
        require(isinstance(row["candidates"],dict) and set(row["candidates"])==set(LABELS)
                and all(_text(v) for v in row["candidates"].values()),"Invalid authored variants.")
        catalog[id_]=row
    return catalog

def select_fixture(fixture,variant=None):
    catalog=get_catalog()
    require(isinstance(fixture,str) and fixture in catalog,"Choose a fixed authored fixture ID from the catalog.")
    if variant is not None:require(variant in LABELS,"Choose an authored variant.")
    return catalog[fixture]

def main():
    try:
        catalog=get_catalog()
        print_json({"scope":"Invented public fixtures only; no key or request.","catalog":[{"id":r["id"],"title":r["title"],"kind":r["kind"],"variants":list(LABELS)}for r in catalog.values()]},sys.stdout)
        return 0
    except FixtureError as e:
        print(str(e),file=sys.stderr)
        return 2

if __name__=="__main__":raise SystemExit(main())

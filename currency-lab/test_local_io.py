"""Reproduce and guard local evaluator path and publication boundaries."""
from __future__ import annotations
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import evaluate_controls as evaluator
import local_io as L

HERE=Path(__file__).resolve().parent
FIXTURE={"cases":[{"id":"F001","family":"invented","reference":"The ticket price is ₹73.10.",
                    "candidate":"The ticket price is INR 73.1.","expected":"ACCEPT"}]}
RAW=(json.dumps(FIXTURE,ensure_ascii=False)+"\n").encode()
DIGEST=hashlib.sha256(RAW).hexdigest()
REPORT=b'{"invented":true}\n'


@unittest.skipUnless(os.name=="posix" and hasattr(os,"mkfifo") and hasattr(os,"O_NOFOLLOW"),
                     "Local POSIX file-boundary tests")
class LocalBoundaries(unittest.TestCase):
    def setup(self):
        return tempfile.TemporaryDirectory()

    def cli(self, dataset, output, digest=DIGEST, extra=()):
        return subprocess.run([sys.executable,str(HERE/"evaluate_controls.py"),
                               "--dataset",str(dataset),"--expected-sha256",digest,
                               "--out",str(output),*extra],
                              capture_output=True,timeout=3,
                              env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1"})

    def make(self, t):
        d=Path(t); source=d/"fixture.json";source.write_bytes(RAW)
        return d,source,d/"report.json"

    def assert_no_temp(self,d):
        self.assertEqual(list(d.glob(".cue-inr-*.tmp")),[])

    def test_cli_complete_new_report(self):
        with self.setup() as t:
            d,source,out=self.make(t)
            p=self.cli(source,out)
            self.assertEqual(p.returncode,0,p.stderr)
            value=json.loads(out.read_bytes())
            self.assertEqual(value["label_agreement_count"],1)
            self.assertEqual(value["rows"][0]["trace"]["reference"]["minor_units"],7310)
            self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
            self.assertNotIn(b"F001",p.stdout)
            self.assert_no_temp(d)

    def test_dataset_raw_directory_syntax_refused(self):
        with self.setup() as t:
            d,source,out=self.make(t)
            for suffix in ("/","/.","/.."):
                p=self.cli(str(source)+suffix,out)
                self.assertEqual(p.returncode,2);self.assertFalse(out.exists())
                self.assertNotIn(str(source).encode(),p.stderr)
            self.assert_no_temp(d)

    def test_output_raw_directory_syntax_refused_before_read(self):
        with self.setup() as t:
            d,source,out=self.make(t)
            for suffix in ("/","/.","/.."):
                stdout,stderr=io.StringIO(),io.StringIO()
                with patch.object(evaluator,"load_exact",side_effect=AssertionError("should not read")):
                    with contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
                        rc=evaluator.main(["--dataset",str(source),"--expected-sha256",DIGEST,"--out",str(out)+suffix])
                self.assertEqual(rc,2);self.assertFalse(out.exists())
                self.assertNotIn(str(out),stderr.getvalue())
            self.assert_no_temp(d)

    def test_direct_input_symlink_refused_before_open(self):
        with self.setup() as t:
            d,source,out=self.make(t);link=d/"link.json";link.symlink_to(source)
            with patch.object(L.os,"open",side_effect=AssertionError("should not open")):
                with self.assertRaises(L.LocalIOError):evaluator.load_exact(str(link),DIGEST)
            p=self.cli(link,out)
            self.assertEqual(p.returncode,2);self.assertFalse(out.exists())

    def test_direct_fifo_refused_without_hang(self):
        with self.setup() as t:
            d,source,out=self.make(t);fifo=d/"fifo.json";os.mkfifo(fifo)
            with patch.object(L.os,"open",side_effect=AssertionError("should not open")):
                with self.assertRaises(L.LocalIOError):evaluator.load_exact(fifo,DIGEST)
            p=self.cli(fifo,out)
            self.assertEqual(p.returncode,2);self.assertFalse(out.exists())

    def test_dataset_regular_replaced_before_open(self):
        with self.setup() as t:
            d,source,_=self.make(t);replacement=d/"replace.json";replacement.write_bytes(RAW)
            real=L.os.open
            def raced(path,flags,*a,**kw):
                if Path(path)==source:
                    replacement.replace(source)
                self.assertTrue(flags & os.O_NOFOLLOW)
                self.assertTrue(flags & os.O_NONBLOCK)
                return real(path,flags,*a,**kw)
            with patch.object(L.os,"open",side_effect=raced):
                with self.assertRaises(L.LocalIOError):evaluator.load_exact(source,DIGEST)

    def test_dataset_replaced_with_fifo_before_open(self):
        with self.setup() as t:
            d,source,_=self.make(t)
            real=L.os.open
            def raced(path,flags,*a,**kw):
                if Path(path)==source:
                    source.unlink();os.mkfifo(source)
                self.assertTrue(flags & os.O_NONBLOCK)
                return real(path,flags,*a,**kw)
            with patch.object(L.os,"open",side_effect=raced):
                with self.assertRaises(L.LocalIOError):evaluator.load_exact(source,DIGEST)

    def test_dataset_mutated_during_descriptor_read(self):
        with self.setup() as t:
            d,source,_=self.make(t)
            real=L.os.fdopen
            class Mutator:
                def __init__(self,stream): self.stream=stream
                def __enter__(self):self.stream.__enter__();return self
                def __exit__(self,*a):return self.stream.__exit__(*a)
                def read(self,n):
                    data=self.stream.read(n)
                    # Mutate observable file metadata only; bytes stay identical.
                    st=source.stat();os.utime(source,ns=(st.st_atime_ns,st.st_mtime_ns+1_000_000_000))
                    return data
            with patch.object(L.os,"fdopen",side_effect=lambda *a,**kw:Mutator(real(*a,**kw))):
                with self.assertRaises(L.LocalIOError):evaluator.load_exact(source,DIGEST)

    def test_dataset_path_replaced_after_read_even_same_bytes(self):
        with self.setup() as t:
            d,source,_=self.make(t);replacement=d/"replace.json";replacement.write_bytes(RAW)
            real=L.os.fdopen
            class Replacer:
                def __init__(self,stream):self.stream=stream
                def __enter__(self):self.stream.__enter__();return self
                def __exit__(self,*a):return self.stream.__exit__(*a)
                def read(self,n):
                    data=self.stream.read(n);replacement.replace(source);return data
            with patch.object(L.os,"fdopen",side_effect=lambda *a,**kw:Replacer(real(*a,**kw))):
                with self.assertRaises(L.LocalIOError):evaluator.load_exact(source,DIGEST)

    def test_dataset_cap_and_digest_gate(self):
        with self.setup() as t:
            d,source,out=self.make(t)
            oversize=d/"oversize.json"
            with oversize.open("wb") as f:f.truncate(evaluator.MAX_DATASET_BYTES+1)
            with patch.object(L.os,"open",side_effect=AssertionError("should not open")):
                with self.assertRaises(L.LocalIOError):evaluator.load_exact(oversize,DIGEST)
            with patch.object(evaluator,"read_regular",side_effect=AssertionError("should not read")):
                with self.assertRaises(L.LocalIOError):evaluator.load_exact(source,"invalid")
            p=self.cli(source,out,"0"*64)
            self.assertEqual(p.returncode,2);self.assertFalse(out.exists())

    def test_bad_json_and_cli_error_do_not_echo_input(self):
        with self.setup() as t:
            d,source,out=self.make(t)
            marker="NEVER_ECHO_LOCAL_LITERAL_38721"
            source.write_text('{"key":"'+marker+'", invalid}')
            digest=hashlib.sha256(source.read_bytes()).hexdigest()
            p=self.cli(source,out,digest)
            self.assertEqual(p.returncode,2);self.assertFalse(out.exists())
            self.assertNotIn(marker.encode(),p.stderr)
            self.assertNotIn(str(source).encode(),p.stderr)
            self.assertNotIn(b"Traceback",p.stderr)
            p=self.cli(source,out,digest,extra=("--"+marker,))
            self.assertEqual(p.returncode,2); self.assertNotIn(marker.encode(),p.stderr)

    def test_cli_abbreviations_refused(self):
        with self.setup() as t:
            d,source,out=self.make(t)
            p=subprocess.run([sys.executable,str(HERE/"evaluate_controls.py"),"--data",str(source),
                              "--expected-sha256",DIGEST,"--out",str(out)],capture_output=True,timeout=3)
            self.assertEqual(p.returncode,2);self.assertFalse(out.exists())
            self.assertNotIn(str(source).encode(),p.stderr)

    def test_file_path_controls_and_special_output_suffix(self):
        for text in ("a\n.json","a\u200d.json","a\x00.json","",".","..","a.json/","a.json/."):
            with self.assertRaises(L.LocalIOError):L.file_path(text)
        with self.assertRaises(L.LocalIOError):L.ExclusiveJSONOutput("a.wav")

    def test_existing_target_including_symlink_never_replaced(self):
        with self.setup() as t:
            d,source,out=self.make(t);out.write_bytes(b"existing")
            p=self.cli(source,out);self.assertEqual(p.returncode,2);self.assertEqual(out.read_bytes(),b"existing")
            out.unlink();out.symlink_to(source)
            p=self.cli(source,out);self.assertEqual(p.returncode,2);self.assertTrue(out.is_symlink())
            self.assertEqual(source.read_bytes(),RAW);self.assert_no_temp(d)

    def test_output_directory_symlink_not_followed(self):
        with self.setup() as t:
            d,source,_=self.make(t);real=d/"real";real.mkdir(mode=0o700);link=d/"alias";link.symlink_to(real,target_is_directory=True)
            p=self.cli(source,link/"report.json");self.assertEqual(p.returncode,2)
            self.assertEqual(list(real.iterdir()),[])

    def test_output_directory_owner_permissions(self):
        with self.setup() as t:
            d,source,_=self.make(t);selected=d/"selected";selected.mkdir(mode=0o700)
            try:
                for mode in (0o777,0o770,0o500,0o600):
                    selected.chmod(mode)
                    p=self.cli(source,selected/"report.json")
                    self.assertEqual(p.returncode,2)
                    selected.chmod(0o700)
                    self.assertEqual(list(selected.iterdir()),[])
            finally:selected.chmod(0o700)

    def test_simulated_fchmod_failure_never_leaves_target(self):
        with self.setup() as t:
            d,_,out=self.make(t)
            with L.ExclusiveJSONOutput(out) as target:
                with patch.object(L.os,"fchmod",side_effect=OSError("local fabricated failure")):
                    with self.assertRaises(L.LocalIOError):target.save(REPORT)
            self.assertFalse(out.exists());self.assert_no_temp(d)

    def test_simulated_fsync_failure_never_leaves_target(self):
        with self.setup() as t:
            d,_,out=self.make(t)
            with L.ExclusiveJSONOutput(out) as target:
                with patch.object(L.os,"fsync",side_effect=OSError("local fabricated failure")):
                    with self.assertRaises(L.LocalIOError):target.save(REPORT)
            self.assertFalse(out.exists());self.assert_no_temp(d)

    def test_partial_write_failure_never_leaves_target(self):
        with self.setup() as t:
            d,_,out=self.make(t); real=L.os.fdopen
            class Short:
                def __init__(self,stream):self.stream=stream
                def __enter__(self):self.stream.__enter__();return self
                def __exit__(self,*a):return self.stream.__exit__(*a)
                def write(self,raw):return self.stream.write(raw[:3])
            with L.ExclusiveJSONOutput(out) as target:
                with patch.object(L.os,"fdopen",side_effect=lambda *a,**kw:Short(real(*a,**kw))):
                    with self.assertRaises(L.LocalIOError):target.save(REPORT)
            self.assertFalse(out.exists());self.assert_no_temp(d)

    def test_late_target_link_race_never_replaces(self):
        with self.setup() as t:
            d,_,out=self.make(t);real=L.os.link
            def raced(src,dst,*a,**kw):
                out.write_bytes(b"racing file")
                return real(src,dst,*a,**kw)
            with L.ExclusiveJSONOutput(out) as target:
                with patch.object(L.os,"link",side_effect=raced):
                    with self.assertRaises(L.LocalIOError):target.save(REPORT)
            self.assertEqual(out.read_bytes(),b"racing file")
            self.assert_no_temp(d)

    def test_parent_replaced_while_writing_is_refused(self):
        with self.setup() as t:
            d=Path(t);selected=d/"selected";selected.mkdir(mode=0o700);moved=d/"moved";out=selected/"report.json"; real=L.os.fsync
            def raced(fd):
                real(fd);selected.rename(moved);selected.mkdir(mode=0o700)
            with L.ExclusiveJSONOutput(out) as target:
                with patch.object(L.os,"fsync",side_effect=raced):
                    with self.assertRaises(L.LocalIOError):target.save(REPORT)
            self.assertEqual(list(selected.iterdir()),[])
            self.assertEqual(list(moved.iterdir()),[])

    def test_permissions_changed_while_writing_is_refused(self):
        with self.setup() as t:
            d=Path(t);selected=d/"selected";selected.mkdir(mode=0o700);out=selected/"report.json";real=L.os.fsync
            def changed(fd):real(fd);selected.chmod(0o500)
            try:
                with L.ExclusiveJSONOutput(out) as target:
                    with patch.object(L.os,"fsync",side_effect=changed):
                        with self.assertRaises(L.LocalIOError):target.save(REPORT)
            finally:selected.chmod(0o700)
            self.assertFalse(out.exists())
            # On non-root, the still-owned temp may remain if directory permissions disallow cleanup.
            self.assertTrue(all(p.name.startswith(".cue-inr-") for p in selected.iterdir()))

    def test_successful_output_exact_bytes_and_no_temp(self):
        with self.setup() as t:
            d,_,out=self.make(t)
            with L.ExclusiveJSONOutput(out) as target:target.save(REPORT)
            self.assertEqual(out.read_bytes(),REPORT);self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
            self.assert_no_temp(d)


if __name__=="__main__":unittest.main(verbosity=2)

"""Constructed offline receipt handoff controls; no service or speech results."""
import base64
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import pty
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import review_transcript as review
import transcribe

MODULE = Path(__file__).absolute().parents[1]
SCRIPT = MODULE / "review_transcript.py"
CONTROL_PATH = MODULE / "review-transcript-controls.json"
CONTROL_SHA = "49520649c11b530c9f283f178a5453498d00da7befd86407b9727b5558fcd456"
CORE = MODULE.parent / "src" / "cue-check.js"
COUNTS = {"successful":52, "refusals":55, "wire_recipes":11}
BASE = "The parcel locker PIN is 0048."
CUE = "0048"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def record(obj, compact=False):
    return (json.dumps(obj, ensure_ascii=True, allow_nan=False,
                       separators=(",", ":") if compact else None) + "\n").encode("ascii")


def intention(reference=BASE, cue=CUE):
    return record({"schema":"cue-lab-written-intent/1", "kind":"identifier",
                   "reference":reference, "stipulatedCue":cue}, compact=True)


def receipt(text=BASE):
    return record({"transcript":text, "language_code":"en-IN"})


def raw(case):
    return base64.b64decode(case["raw_base64"], validate=True)


def wire_recipe(name):
    i, r = intention(), receipt()
    def pad(line, n):
        assert len(line) <= n and line.endswith(b"\n")
        return line[:-1] + b" " * (n - len(line)) + b"\n"
    cases = {
        "intent-at-byte-cap": lambda: pad(i, review.INTENT_MAX) + r,
        "receipt-at-byte-cap": lambda: i + pad(r, review.RECEIPT_MAX),
        "both-at-byte-cap": lambda: pad(i, review.INTENT_MAX) + pad(r, review.RECEIPT_MAX),
        "intent-over-byte-cap": lambda: pad(i, review.INTENT_MAX+1) + r,
        "receipt-over-byte-cap": lambda: i + pad(r, review.RECEIPT_MAX+1),
        "total-over-cap": lambda: b"x" * (review.INPUT_MAX+1),
        "long-transcript-at-receipt-cap": lambda: i + receipt("a" * (review.RECEIPT_MAX-len(receipt("")))),
        "reference-2048-utf16": lambda: intention("🙂"*1024) + r,
        "reference-2049-utf16": lambda: intention("🙂"*1024+"x") + r,
        "cue-2048-utf16": lambda: intention(cue="0"*2048) + r,
        "cue-2049-utf16": lambda: intention(cue="0"*2049) + r,
    }
    return cases[name]()


class Response:
    """Synthetic HTTP response; only in-memory bytes, no connection."""
    def __init__(self, body):
        self.status = 200
        self.headers = http.client.HTTPMessage()
        self.headers["Content-Type"] = "application/json"
        self.headers["Content-Length"] = str(len(body))
        self.stream = io.BytesIO(body)
        self.closed = False
    def getheaders(self): return list(self.headers.items())
    def getheader(self, name, default=None): return self.headers.get(name, default)
    def read(self, n): return self.stream.read(n)
    def close(self):
        self.closed = True
        self.stream.close()


class Connection:
    def __init__(self, response):
        self.response = response
        self.calls = []
        self.closed = False
    def request(self, method, path, body, headers):
        self.calls.append((method, path, len(body)))
    def getresponse(self): return self.response
    def close(self): self.closed = True


def technical_pcm():
    # Technical zero-sample-byte structure for actual helper validation only.
    n = 320
    return (b"RIFF"+struct.pack("<I",36+n)+b"WAVEfmt "+
            struct.pack("<IHHIIHH",16,1,1,16000,32000,2,16)+
            b"data"+struct.pack("<I",n)+bytes(n))


class ReviewTranscriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data=CONTROL_PATH.read_bytes()
        if sha(data)!=CONTROL_SHA:
            raise AssertionError("frozen controls changed")
        cls.controls=json.loads(data)
        for k,v in COUNTS.items():
            if len(cls.controls[k])!=v:
                raise AssertionError("frozen control count changed")
        cls.authored=[c for c in cls.controls["successful"] if c["category"]=="authored-18"]
        if len(cls.authored)!=18:
            raise AssertionError("authored count changed")
        cls.command=[sys.executable,"-I","-S","-B",str(SCRIPT)]
        cls.env={"PATH":os.environ.get("PATH",os.defpath)}

    def cli(self,data,args=(),env=None):
        return subprocess.run(self.command+list(args),input=data,capture_output=True,
                              env=self.env if env is None else env,timeout=20,check=False)

    def assert_success(self,case,data):
        actual=self.cli(data)
        self.assertEqual(actual.returncode,case["expected_exit"])
        self.assertEqual(actual.stderr,b"")
        self.assertEqual(actual.stdout,case["expected_stdout_ascii"].encode("ascii"))
        self.assertEqual(sha(actual.stdout),case["expected_stdout_sha256"])
        report=json.loads(actual.stdout)
        self.assertEqual(report["comparison"],case["expected_trace"])
        self.assertEqual(set(report),{"schema","kind","intent_sha256","receipt_sha256","core_sha256","comparison"})
        self.assertEqual(report["core_sha256"],review.CORE_SHA256)

    def assert_refusal(self,case,data):
        actual=self.cli(data)
        self.assertEqual((actual.returncode,actual.stdout,actual.stderr),
                         (case["expected_exit"],b"",case["expected_stderr_ascii"].encode("ascii")))

    def capture_main(self,data,argv=None,write_failure=None):
        calls=[]
        def writer(fd,b):
            calls.append((fd,b))
            if write_failure is not None:
                return write_failure(fd,b)
            return len(b)
        with patch.object(review,"_read_stdin",return_value=data),patch.object(review.os,"write",side_effect=writer):
            code=review.main([] if argv is None else argv)
        return code,calls

    def assert_pre_worker(self,data,expected):
        with patch.object(review,"_load_core",side_effect=AssertionError("premature source access")) as core, \
             patch.object(review,"_node_path",side_effect=AssertionError("premature runtime access")) as node, \
             patch.object(review.subprocess,"run",side_effect=AssertionError("premature worker")) as worker:
            result=self.capture_main(data)
            core.assert_not_called();node.assert_not_called();worker.assert_not_called()
        self.assertEqual(result,(2,[(2,(expected+"\n").encode("ascii"))]))

    def test_authored_all18_full_exact_reports(self):
        for c in self.authored:
            with self.subTest(id=c["id"]):
                self.assert_success(c,raw(c))

    def test_actual_mock_transcribe_stdout_handoff_all18(self):
        # Exercise the existing helper's true CLI entry, bounded WAV parser,
        # HTTP framing/reversible JSON response, with an explicit fake reader
        # and fake connection. Nothing is sent to a provider or played.
        with tempfile.TemporaryDirectory() as d, \
             patch("http.client.HTTPSConnection",side_effect=AssertionError("Network forbidden")), \
             patch("socket.create_connection",side_effect=AssertionError("Network forbidden")):
            wav=Path(d)/"technical-pcm.wav";wav.write_bytes(technical_pcm())
            for index,c in enumerate(self.authored):
                with self.subTest(id=c["id"]):
                    first,second=raw(c).splitlines(keepends=True)
                    mocked=json.loads(second)
                    response=Response(json.dumps({**mocked,"ignored":"invented-only"}).encode("ascii"))
                    conn=Connection(response);factories=[];reads=[]
                    out,err=io.StringIO(),io.StringIO()
                    def factory(host,port,timeout,context):
                        factories.append((host,port,timeout))
                        self.assertTrue(context.check_hostname)
                        return conn
                    def reader(name):
                        reads.append(name)
                        return "mock-only-noncredential-"+str(index)
                    with patch.dict(os.environ,{},clear=True):
                        status=transcribe.main([str(wav),"--model","mock:fixture",
                                                "--language","en-IN","--send"],
                                              key_reader=reader,connection_factory=factory,
                                              out=out,err=err)
                    self.assertEqual((status,err.getvalue()),(0,""))
                    self.assertEqual(out.getvalue().encode("ascii"),second)
                    self.assertEqual(reads,[transcribe.KEY_ENV])
                    self.assertEqual(factories,[(transcribe.HOST,443,transcribe.SOCKET_TIMEOUT_SECONDS)])
                    self.assertEqual(len(conn.calls),1)
                    self.assertEqual(conn.calls[0][:2],("POST",transcribe.ENDPOINT))
                    self.assertTrue(conn.closed and response.closed)
                    self.assert_success(c,first+out.getvalue().encode("ascii"))

    def test_constructed_custom_and_boundary_exact_reports(self):
        for c in self.controls["successful"]:
            if c["category"]=="authored-18":
                continue
            with self.subTest(id=c["id"]):
                self.assert_success(c,raw(c))

    def test_all55_raw_refusals_before_source_runtime_worker(self):
        for c in self.controls["refusals"]:
            with self.subTest(id=c["id"]):
                data=raw(c)
                self.assertEqual(sha(data),c["sha256"])
                self.assert_refusal(c,data)
                self.assert_pre_worker(data,c["expected_stderr_ascii"].removesuffix("\n"))

    def test_exact_generated_wire_caps_and_utf16_intent_limits(self):
        for c in self.controls["wire_recipes"]:
            with self.subTest(id=c["id"]):
                data=wire_recipe(c["id"])
                self.assertEqual((len(data),sha(data)),(c["input_bytes"],c["raw_sha256"]))
                if "expected_trace" in c:
                    self.assert_success(c,data)
                else:
                    self.assert_refusal(c,data)
                    self.assert_pre_worker(data,c["expected_stderr_ascii"].removesuffix("\n"))

    def test_actual_arguments_tty_closed_input_and_read_boundary(self):
        self.assertEqual((lambda x:(x.returncode,x.stdout,x.stderr))(self.cli(b"",("--help",))),
                         (2,b"",b"invalid_arguments\n"))
        with patch.object(review,"_read_stdin",side_effect=AssertionError("argv must refuse first")), \
             patch.object(review,"_load_core",side_effect=AssertionError("source read")):
            writes=[]
            with patch.object(review.os,"write",side_effect=lambda fd,b:(writes.append((fd,b)),len(b))[1]):
                self.assertEqual(review.main(["--help"]),2)
            self.assertEqual(writes,[(2,b"invalid_arguments\n")])
        master,slave=pty.openpty()
        try:
            actual=subprocess.run(self.command,stdin=slave,capture_output=True,env=self.env,timeout=20)
            self.assertEqual((actual.returncode,actual.stdout,actual.stderr),(2,b"",b"stdin_tty\n"))
        finally:
            os.close(slave);os.close(master)
        actual=subprocess.run(self.command,stdin=subprocess.DEVNULL,preexec_fn=lambda:os.close(0),
                              capture_output=True,env=self.env,timeout=20)
        self.assertEqual((actual.returncode,actual.stdout,actual.stderr),(3,b"",b"stdin_io\n"))
        calls=[]
        def oversupply(fd,n):
            calls.append((fd,n));return b"x"*n
        with patch.object(review.os,"isatty",return_value=False),patch.object(review.os,"read",side_effect=oversupply):
            with self.assertRaises(review.Refusal) as exc:review._read_stdin()
        self.assertEqual((exc.exception.code,exc.exception.exit_code),("input_limit",2))
        self.assertEqual(sum(n for _,n in calls),review.INPUT_MAX+1)
        self.assertTrue(all(fd==0 and 0<n<=8192 for fd,n in calls))

    def test_fixed_core_exact_capture_and_refusal(self):
        source=CORE.read_bytes();self.assertEqual(sha(source),review.CORE_SHA256)
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);good=d/"core.js";good.write_bytes(source)
            with patch.object(review,"CORE_PATH",good):
                self.assertEqual(review._load_core(),source.decode("utf-8"))
            altered=d/"altered.js";altered.write_bytes(b" "+source[1:])
            missing=d/"missing.js"
            link=d/"link.js";link.symlink_to(good)
            fifo=d/"fifo";os.mkfifo(fifo)
            for path in (altered,missing,link,fifo,d):
                with self.subTest(type=path.name),patch.object(review,"CORE_PATH",path), \
                     patch.object(review,"_node_path",side_effect=AssertionError("unexpected runtime")) as node:
                    with self.assertRaises(review.Refusal) as exc:review._compare("identifier",BASE,BASE,CUE)
                    self.assertEqual((exc.exception.code,exc.exception.exit_code),("core_integrity",3))
                    node.assert_not_called()
            hard=d/"hard.js";os.link(good,hard)
            with patch.object(review,"CORE_PATH",hard),patch.object(review,"_node_path",side_effect=AssertionError("unexpected runtime")) as node:
                with self.assertRaises(review.Refusal) as exc:review._compare("identifier",BASE,BASE,CUE)
                self.assertEqual((exc.exception.code,exc.exception.exit_code),("core_integrity",3));node.assert_not_called()
            hard.unlink()
            real_read=os.read
            def mutate(fd,n):
                b=real_read(fd,n)
                if b:
                    good.write_bytes(b" "+source[1:])
                return b
            with patch.object(review,"CORE_PATH",good),patch.object(review.os,"read",side_effect=mutate), \
                 patch.object(review,"_node_path",side_effect=AssertionError("unexpected runtime")) as node:
                with self.assertRaises(review.Refusal) as exc:review._compare("identifier",BASE,BASE,CUE)
                self.assertEqual((exc.exception.code,exc.exception.exit_code),("core_integrity",3));node.assert_not_called()

    def test_captured_exact_core_once_fixed_worker_clean_environment(self):
        sample=self.authored[0];expected=sample["expected_trace"]
        kind,reference,transcript,cue,_,_=review._parse(raw(sample))
        source=CORE.read_text(encoding="utf-8")
        node=review._node_path();calls=[]
        def worker(argv,**kwargs):
            calls.append(argv)
            self.assertEqual(argv,[node,"-e",review.STATIC_WORKER])
            self.assertEqual(kwargs["env"],{});self.assertFalse(kwargs["shell"])
            self.assertEqual(kwargs["cwd"],review.ROOT);self.assertEqual(kwargs["timeout"],10)
            self.assertEqual(kwargs["stdout"],subprocess.PIPE);self.assertEqual(kwargs["stderr"],subprocess.DEVNULL)
            p=json.loads(kwargs["input"])
            self.assertEqual(p,{"core":source,"kind":kind,"reference":reference,"transcript":transcript,"stipulatedCue":cue})
            self.assertEqual(sha(p["core"].encode("utf-8")),review.CORE_SHA256)
            return subprocess.CompletedProcess(argv,0,record(expected,compact=True),None)
        with patch.object(review,"_load_core",return_value=source) as core,patch.object(review,"_node_path",return_value=node),patch.object(review.subprocess,"run",side_effect=worker):
            self.assertEqual(review._compare(kind,reference,transcript,cue),expected)
            core.assert_called_once_with()
        self.assertEqual(len(calls),1)
        # Child must not inherit Node preloads; a nonexistent local preload
        # would fail if an inherited NODE_OPTIONS reached the pinned worker.
        actual=self.cli(raw(sample),env={**self.env,"NODE_OPTIONS":"--require /nonexistent-cuelab-mock-preload"})
        self.assertEqual((actual.returncode,actual.stdout,actual.stderr),
                         (sample["expected_exit"],sample["expected_stdout_ascii"].encode("ascii"),b""))
        with patch.dict(os.environ,{"PATH":".:relative:/usr/bin:/bin"},clear=True),patch.object(review.shutil,"which",return_value=node) as which:
            self.assertEqual(review._node_path(),node)
            which.assert_called_once_with("node",path="/usr/bin:/bin")
        with patch.dict(os.environ,{"PATH":".:relative"},clear=True),patch.object(review.shutil,"which",side_effect=AssertionError("relative PATH lookup")) as which:
            with self.assertRaises(review.Refusal) as exc:review._node_path()
            self.assertEqual((exc.exception.code,exc.exception.exit_code),("node_unavailable",3));which.assert_not_called()

    def test_worker_errors_malformed_trace_and_no_echo(self):
        sample=self.authored[0]
        base=sample["expected_trace"]
        source=CORE.read_text(encoding="utf-8")
        data=raw(sample)
        bad=[b"",b"{}\n",b"\xef\xbb\xbf{}\n",b"\xff\n",b"{}\n\n",b"x"*(review.OUTPUT_MAX+1),
             b'{"state":"accept","state":"reject","reason":"same-value","observed":"0048","detail":"x"}\n',
             record({**base,"state":"not-a-state"}),record({**base,"observed":"invented-unsafe-echo"}),
             record({**base,"detail":"\nforbidden"}),record({**base,"reason":"arbitrary !"}),record({**base,"extra":"invented"})]
        with patch.object(review,"_load_core",return_value=source),patch.object(review,"_node_path",return_value="/trusted/mock-node"):
            for payload in bad:
                with self.subTest(payload_bytes=len(payload)),patch.object(review.subprocess,"run",return_value=subprocess.CompletedProcess([],0,payload,None)) as child:
                    self.assertEqual(self.capture_main(data),(3,[(2,b"unexpected_trace\n")]))
                    child.assert_called_once()
            for fault,expected in [(subprocess.TimeoutExpired("invented",10),"worker_timeout"),(OSError("invented-sensitive"),"worker_failed")]:
                with self.subTest(code=expected),patch.object(review.subprocess,"run",side_effect=fault) as child:
                    self.assertEqual(self.capture_main(data),(3,[(2,(expected+"\n").encode("ascii"))]));child.assert_called_once()
            with patch.object(review.subprocess,"run",return_value=subprocess.CompletedProcess([],3,record(base),None)):
                self.assertEqual(self.capture_main(data),(3,[(2,b"worker_failed\n")]))
            with patch.object(review,"WORKER_INPUT_MAX",1),patch.object(review.subprocess,"run",side_effect=AssertionError("worker entered")) as child:
                self.assertEqual(self.capture_main(data),(3,[(2,b"worker_input\n")]));child.assert_not_called()

    def test_output_and_error_fd_failures_sanitized_and_no_retry(self):
        sample=self.authored[0];data=raw(sample);trace=sample["expected_trace"]
        with patch.object(review,"_compare",return_value=trace):
            normal=(sample["expected_exit"],[(1,sample["expected_stdout_ascii"].encode("ascii"))])
            self.assertEqual(self.capture_main(data),normal)
            payload=normal[1][0][1]
            for raises in (False,True):
                def fail_stdout(fd,b):
                    if fd==1:
                        if raises:raise OSError("invented-io-detail")
                        return len(b)-1
                    return len(b)
                self.assertEqual(self.capture_main(data,write_failure=fail_stdout),
                                 (3,[(1,payload),(2,b"stdout_io\n")]))
            def fail_stderr(fd,b):
                raise OSError("invented-io-detail")
            self.assertEqual(self.capture_main(data,argv=["--help"],write_failure=fail_stderr),
                             (2,[(2,b"invalid_arguments\n")]))
            with patch.object(review,"OUTPUT_MAX",1):
                self.assertEqual(self.capture_main(data),(3,[(2,b"output_limit\n")]))
        with patch.object(review,"_compare",return_value={**trace,"detail":object()}):
            self.assertEqual(self.capture_main(data),(3,[(2,b"output_serialization\n")]))


if __name__ == "__main__":
    unittest.main()

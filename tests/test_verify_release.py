"""Offline verification boundary tests; all injected data and processes are fictional."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).absolute().parents[1]
spec = importlib.util.spec_from_file_location('cue_release_verifier', ROOT / 'tools/verify_release.py')
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


class ReleaseVerifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files, cls.sha = v.verify_tree(ROOT)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.root = self.work / 'release'
        v._make_snapshot(self.root, self.files)

    def refuse(self, code, fn, *args):
        with self.assertRaises(v.Refusal) as caught:
            fn(*args)
        self.assertEqual(str(caught.exception), code)

    def refresh_root(self):
        manifest = ''.join(f'{v.digest((self.root/name).read_bytes())}  {name}\n'
                           for name in sorted(v.RELEASE_FILES - {v.ROOT_MANIFEST}))
        (self.root/'MANIFEST.sha256').write_text(manifest, encoding='ascii')

    @staticmethod
    def fake_summary(suite):
        if suite == 'python-identity':
            return b'3.12.16 final 0 15.0.0\n'
        if suite == 'node-identity':
            return b'24.24.0 17.0\n'
        kind, count = v.SUITE_MAP[suite][4:6]
        if kind == 'build':
            return b'Standalone build verified.\n'
        if kind == 'demo':
            return b'18 constructed illustration labels verified; 11 separate parser guard controls.\n12 additional input-boundary regressions verified.\n'
        if kind == 'change-review':
            return b'78 complete constructed pairs and 61 malformed inputs verified in each of CommonJS and isolated VM.\n18 separate dependency, descriptor and fault boundary recipes verified.\n'
        if kind == 'properties':
            return json.dumps({'status':'PASS','scope':'synthetic parser arithmetic and format closure only, not measured speech or model quality',
                               'counts':{'clock':{'accept':8460,'reject':14400,'abstain':3060},'identifier':{'accept':10000,'reject':21000,'abstain':10000}},'total':66920}).encode()
        return f'----------------------------------------------------------------------\nRan {count} tests in 0.100s\n\nOK\n'.encode()

    def test_exact_clean_snapshot(self):
        restored, sha = v.verify_tree(self.root, self.sha)
        self.assertEqual(restored, self.files)
        self.assertEqual(sha, self.sha)
        self.assertEqual(len(restored), 202)
        self.assertEqual(len(v.MANIFESTS), 11)
        self.assertEqual(len(v.PINNED), 198)
        self.assertEqual(restored['public-transcription/http_body.py'],restored['public-fixture-tools/http_body.py'])
        self.assertEqual(restored['currency-words/reference/inr_comparator.py'],restored['currency-lab/inr_comparator.py'])
        self.assertEqual(v.PINNED['civil-date/civil_date.py'], '27a8ba42eb58053b72b23d553f8bf9b6da72757d60a655a8ea4a24ea25a90336')
        self.assertIn('literal-digits/MANIFEST.sha256', v.MANIFESTS)
        self.assertEqual(v.PINNED['literal-digits/compare_tokens.py'], '3140e0948f144f10e669dc9c7324f3461a5e43c66b4cc5cc537f2b3899de5798')
        self.assertEqual(v.PINNED['public-fixture-tools/translation_preview.py'], 'ad9e62fca165227d2d02bebba19c4660d5c7b1def925a2c40cba7a3e3b8b0356')
        self.assertEqual(v.PINNED['public-fixture-tools/transport.py'], '289cdeeb6496abd609d7805b94c3bae3e0a317ec801f50e9eefadde0d9521e05')
        self.assertEqual(v.PINNED['literal-digits/test_compare_tokens.py'], '6793a6bc6bb2328ed4c971ce6928936c7487c1f8e06833db6745287be3be8db8')
        self.assertIn('civil-date/MANIFEST.sha256', v.MANIFESTS)
        self.assertIn('document-source-review/MANIFEST.sha256', v.MANIFESTS)
        self.assertEqual(v.PINNED['document-source-review/fixture/synthetic-pickup-order.pdf'], '812cfeb0bd62cd09d6eb43a7a7b044353e2b21f7cb7625f629c6fba9924a59ea')
        self.assertEqual(v.PINNED['field-batch/typed_batch.py'], '4ef9b882ee75055491ce966fcae9f6e79ceadaf40b87dcb930e6021fe339b168')
        self.assertEqual(v.PINNED['field-batch/typed_batch_v2.py'], '37567bffe241f3b9b1f1b89ec98d365f138a0e695e10c19129d87331288f1872')
        self.assertEqual(v.PINNED['field-batch/script_change_gate.py'], 'eca93033b64b994e5dbc13b270a30360e6e3e2bb55ed9bbed2f33f77dc15fe77')
        self.assertEqual(v.PINNED['listener-audit/validate.py'], '8619e72a69cda9eab08e9bb594ebfa1f6881921c125f5eddbb3d862f7a1897f4')
        self.assertEqual(v.PINNED['listener-audit/concordance.py'], 'fdc68a46c9d563899dea4d6780dbbde8280b8dee781dfd543f7ae495eea29dfc')

    def test_manifest_digest_mismatch(self):
        self.refuse('manifest-digest-mismatch',v.verify_tree,self.root,'0'*64)
        self.refuse('invalid-manifest-digest',v.verify_tree,self.root,'not-an-exact-digest')

    def test_tamper_without_rehash(self):
        p=self.root/'data/examples.json'; p.write_bytes(p.read_bytes()+b' ')
        self.refuse('root-checksum-mismatch',v.verify_tree,self.root)

    def test_tamper_even_after_manifest_regenerated(self):
        p=self.root/'src/cue-check.js'; p.write_bytes(p.read_bytes()+b'\n// invented tamper sentinel\n')
        self.refresh_root()
        self.refuse('reviewed-payload-mismatch',v.verify_tree,self.root)

    def test_nested_checksum_even_if_root_refreshed(self):
        p=self.root/'currency-lab/MANIFEST.sha256'; old=p.read_bytes();p.write_bytes(b'0'*64+old[64:])
        self.refresh_root()
        self.refuse('nested-checksum-mismatch',v.verify_tree,self.root)

    def test_unknown_member_never_read_or_stat(self):
        (self.root/'invented-local-note.txt').write_text('mock-only sensitive-looking placeholder')
        # Root inventory refuses it before any child read or stat.
        with patch.object(v,'_read_file',side_effect=AssertionError('unexpected read')):
            self.refuse('unlisted-release-member',v.verify_tree,self.root)

    def test_unknown_empty_directory(self):
        (self.root/'unlisted').mkdir()
        self.refuse('unlisted-release-member',v.verify_tree,self.root)

    def test_missing_release_member(self):
        (self.root/'src/ui.js').unlink()
        self.refuse('missing-release-member',v.verify_tree,self.root)

    def test_ignored_names_never_copied(self):
        dummy=self.work/'fictional-target'; dummy.write_text('invented fixture')
        for name in ['.git','__pycache__','.DS_Store','src/cache.pyc']:
            (self.root/name).symlink_to(dummy)
        os.mkfifo(self.root/'src/__pycache__')
        values, _ = v.verify_tree(self.root, self.sha)
        self.assertEqual(values, self.files)
        snapshot=self.work/'fresh'; v._make_snapshot(snapshot, values)
        self.assertFalse((snapshot/'.git').exists())
        self.assertFalse((snapshot/'src/__pycache__').exists())
        self.assertFalse((snapshot/'src/cache.pyc').exists())

    def test_nested_git_is_not_root_git(self):
        (self.root/'src/.git').mkdir()
        self.refuse('unlisted-release-member',v.verify_tree,self.root)

    def test_direct_file_symlink_refused(self):
        p=self.root/'README.md';target=self.work/'dummy.md';target.write_bytes(p.read_bytes());p.unlink();p.symlink_to(target)
        self.refuse('not-single-link-regular-file',v.verify_tree,self.root)

    def test_fifo_file_refused_before_open(self):
        p=self.root/'README.md';p.unlink();os.mkfifo(p)
        self.refuse('not-single-link-regular-file',v.verify_tree,self.root)

    def test_hardlink_file_refused(self):
        os.link(self.root/'README.md',self.work/'dummy-link')
        self.refuse('not-single-link-regular-file',v.verify_tree,self.root)

    def test_directory_symlink_refused(self):
        target=self.work/'fake-dir';(self.root/'src').rename(target);(self.root/'src').symlink_to(target,target_is_directory=True)
        self.refuse('not-release-directory',v.verify_tree,self.root)

    def test_root_symlink_refused(self):
        symlink=self.work/'linked-root';symlink.symlink_to(self.root,target_is_directory=True)
        self.refuse('not-release-directory',v.verify_tree,symlink)

    def test_oversized_file_and_manifest_refused(self):
        p=self.root/'README.md';p.write_bytes(b'x'*(v.MAX_FILE+1))
        self.refuse('file-too-large',v.verify_tree,self.root)
        p.write_bytes(self.files['README.md']);(self.root/'MANIFEST.sha256').write_bytes(b'x'*(v.MAX_MANIFEST+1))
        self.refuse('file-too-large',v.verify_tree,self.root)

    def test_total_bound(self):
        with patch.object(v,'MAX_TOTAL',100):
            self.refuse('release-too-large',v.verify_tree,self.root)

    def test_strict_manifest_format(self):
        d=b'0'*64;expected=frozenset({'x.txt'})
        for raw in (d+b'  x.txt',d+b'\tx.txt\n',d+b'  x.txt\r\n',b'F'*64+b'  x.txt\n',b'\xff\n',d+b'  x.txt\n\n'):
            with self.subTest(raw_length=len(raw)):
                self.refuse('malformed-manifest',v.parse_manifest,raw,expected)

    def test_manifest_traversal_attempts(self):
        for bad in (b'../x',b'a/../x',b'/x',b'./x',b'a/./x',b'a//x',b'a\\x',b'x/..',b'x/.'):
            with self.subTest(length=len(bad)):
                self.refuse('malformed-manifest',v.parse_manifest,b'0'*64+b'  '+bad+b'\n',frozenset({bad.decode()}))

    def test_manifest_duplicate_unknown_missing(self):
        d=b'0'*64;line=d+b'  x.txt\n'
        self.refuse('duplicate-manifest-member',v.parse_manifest,line+line,frozenset({'x.txt'}))
        self.refuse('unlisted-manifest-member',v.parse_manifest,line,frozenset({'y.txt'}))
        self.refuse('missing-manifest-member',v.parse_manifest,line,frozenset({'x.txt','y.txt'}))

    def test_observed_replacement_refused(self):
        fd=os.open(self.root,os.O_DIRECTORY|os.O_RDONLY)
        self.addCleanup(os.close,fd)
        real_open=os.open
        target=self.root/'README.md'; replaced=self.work/'replacement';replaced.write_bytes(target.read_bytes())
        def replace(name,flags,*,dir_fd):
            os.replace(replaced,target)
            return real_open(name,flags,dir_fd=dir_fd)
        with patch.object(v.os,'open',side_effect=replace):
            self.refuse('file-identity-changed',v._read_file,fd,'README.md','README.md')

    def test_child_env_is_allowlist_not_filter(self):
        runtime={'python':'/example/local/python','node':'/example/other/node'}
        sentinel='DO_NOT_COPY_FICTIONAL_SECRET'
        with patch.dict(os.environ,{'SARVAM_API_KEY':sentinel,'NODE_OPTIONS':sentinel,'PYTHONPATH':sentinel,'HTTP_PROXY':sentinel,'HOME':sentinel},clear=True):
            env=v._child_env(self.work,runtime)
        self.assertEqual(set(env),{'PATH','HOME','TMPDIR','TMP','TEMP','XDG_CACHE_HOME','LANG','LC_ALL','PYTHONUTF8','PYTHONNOUSERSITE','PYTHONDONTWRITEBYTECODE'})
        self.assertNotIn(sentinel,json.dumps(env)); self.assertEqual(env['PATH'],'/example/local:/example/other')
        for key in ('HOME','TMPDIR','XDG_CACHE_HOME'):
            p=Path(env[key]);self.assertEqual(p.parent,self.work);self.assertTrue(p.is_dir());self.assertEqual(p.stat().st_mode&0o077,0)

    def test_temporary_parent_outside_original_source_only(self):
        temp_parent=self.work/'tempbase';temp_parent.mkdir()
        with patch.dict(os.environ,{'TMPDIR':str(temp_parent)},clear=True):
            self.assertEqual(v._temporary_parent(self.root),temp_parent.resolve())
        for bad in ('relative-path',str(self.root),str(self.root/'src'),str(self.work/'does-not-exist')):
            with patch.dict(os.environ,{'TMPDIR':bad},clear=True):
                self.refuse('temporary-parent-refused',v._temporary_parent,self.root)
        # A source-local TMPDIR must fail before any snapshot write/launch.
        with patch.dict(os.environ,{'TMPDIR':str(self.root)},clear=True),patch.object(v,'_runtime_paths',return_value={'python':'/example/python','node':'/example/node'}),patch.object(v,'_make_snapshot',side_effect=AssertionError('must not copy')),patch.object(v.subprocess,'Popen',side_effect=AssertionError('must not launch')):
            report=v.verify_release(self.root)
        self.assertEqual((report['status'],report['failed_stage'],report['reason']),('FAIL','private-temporary-snapshot','temporary-parent-refused'))

    def test_fixed_commands_and_workdirs(self):
        runtimes={'python':'/example/local/python','node':'/example/local/node'}
        self.assertEqual(len(v.SUITES),34)
        self.assertEqual(v.SUITE_MAP['indic-decimal-profile-tests'], ('indic-decimal-profile-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'literal-digits', '-p', 'test_compare_profiles.py', '-q'), 'unittest', 8, 'explicit ten-alphabet profile, exact legacy and actual CLI constructed boundaries'))
        self.assertEqual(v.SUITE_MAP['translation-fixture-tests'], ('translation-fixture-tests', 'python', 'public-fixture-tools', ('-m', 'unittest', 'discover', '-s', 'translation_preview_tests', '-q'), 'unittest', 11, 'mock translation wire, actual local preview, fixed opt-in and separate literal-token methods'))
        self.assertEqual(v.SUITE_MAP['document-source-review-tests'], ('document-source-review-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'document-source-review', '-p', 'test_review_extract.py', '-q'), 'unittest', 10, 'fixed synthetic document metadata, original written traces and mandatory visible-only hold methods'))
        self.assertEqual(v.SUITE_MAP['time-code-change-review-tests'], ('time-code-change-review-tests', 'node', '.', ('tests/test_change_review.cjs',), 'change-review', 18, 'constructed paired Core traces and 18 descriptor/dependency/fault boundary recipes'))
        self.assertEqual(v.SUITE_MAP['literal-digit-tests'], ('literal-digit-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'literal-digits', '-p', 'test_compare_tokens.py', '-q'), 'unittest', 6, 'constructed cross-script literal-sequence, actual CLI and local I/O methods'))
        self.assertEqual(v.SUITE_MAP['source-bound-literal-tests'], ('source-bound-literal-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'literal-digits', '-p', 'test_source_bound_literal.py', '-q'), 'unittest', 17, 'constructed independently pinned written line/span, unchanged selector/v2 parity, hold/refusal and source/fault methods; review required'))
        self.assertEqual(v.SUITE_MAP['singleton-word-readback-tests'], ('singleton-word-readback-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'literal-digits', '-p', 'test_compare_word_readback.py', '-q'), 'unittest', 7, 'constructed mixed singleton written readbacks, frozen original v2 parity and actual CLI/source/I-O methods; review required'))
        self.assertEqual(v.SUITE_MAP['civil-date-tests'], ('civil-date-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'civil-date', '-p', 'test_*.py', '-q'), 'unittest', 17, 'constructed civil-date full trace, Gregorian arithmetic and fixed replay methods'))
        self.assertEqual(v.SUITE_MAP['field-batch-tests'], ('field-batch-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_typed_batch.py', '-q'), 'unittest', 15, 'explicit in-memory route, direct-trace and fixed-source boundary methods'))
        self.assertEqual(v.SUITE_MAP['field-batch-v2-tests'], ('field-batch-v2-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_typed_batch_v2.py', '-q'), 'unittest', 16, 'explicit v2 route, v1 compatibility, direct-trace and fixed-source boundary methods'))
        self.assertEqual(v.SUITE_MAP['script-change-gate-tests'], ('script-change-gate-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_script_change_gate.py', '-q'), 'unittest', 14, 'constructed paired script-change transitions, exact v2 traces and boundary methods'))
        self.assertEqual(v.SUITE_MAP['bound-script-review-tests'], ('bound-script-review-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_bound_script_review.py', '-q'), 'unittest', 10, 'constructed exact bound snapshot/span, original gate report and capture/source/fault methods'))
        self.assertEqual(v.SUITE_MAP['gate-stdin-tests'], ('gate-stdin-tests', 'python', 'field-batch', ('-m', 'unittest', 'test_gate_stdin', 'test_gate_stdin_recipe', '-q'), 'unittest', 20, 'constructed raw JSON/FD, exact gate report, fixed-source transport and fixed invented voice-workflow recipe methods'))
        self.assertEqual(v.SUITE_MAP['local-reminder-handoff-tests'], ('local-reminder-handoff-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_local_reminder_handoff.py', '-q'), 'unittest', 7, 'fixed original bound reports and actual isolated SQLite consent, persistence, hold, replay, rollback and CLI methods'))
        self.assertEqual(v.SUITE_MAP['reviewed-reminder-draft-tests'], ('reviewed-reminder-draft-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_reviewed_reminder_draft.py', '-q'), 'unittest', 17, 'constructed independent written intent/consent, real two-row SQLite persistence, replay/conflict and COMMIT busy/rollback methods'))
        self.assertEqual(v.SUITE_MAP['loopback-review-tool-tests'], ('loopback-review-tool-tests', 'python', '.', ('-m', 'unittest', 'discover', '-s', 'field-batch', '-p', 'test_loopback_review_tool.py', '-q'), 'unittest', 11, 'actual loopback-only one-request HTTP, original gate parity, fixed-intent refusal and local source/I-O methods; no action'))
        self.assertEqual(v.SUITE_MAP['transcription-tests'], ('transcription-tests', 'python', 'public-transcription', ('-m', 'unittest', 'discover', '-s', 'tests', '-q'), 'unittest', 38, 'mock transcription, local-input, optional captured-WAV digest and serialized-output methods'))
        self.assertEqual(v.SUITE_MAP['listener-template-tests'], ('listener-template-tests', 'python', 'listener-audit', ('-m', 'unittest', 'discover', '-s', 'tests', '-q'), 'unittest', 20, 'unfilled template and artificial structure methods'))
        self.assertEqual(v.SUITE_MAP['listener-concordance-tests'], ('listener-concordance-tests', 'python', 'listener-audit', ('-m', 'unittest', 'discover', '-s', 'concordance_tests', '-q'), 'unittest', 18, 'invented paired-report literal count, binding, refusal and CLI methods'))
        self.assertEqual(v.RUNTIME_PROBES,(
            ('python-identity','python','.',('-I','-c',v.PY_IDENTITY)),
            ('node-identity','node','.',('-p',v.NODE_IDENTITY))))
        for probe,runtime,cwd,args in v.RUNTIME_PROBES:
            cmd,p=v._fixed_command(probe,self.root,runtimes)
            self.assertEqual(cmd,[runtimes[runtime],*(v.PY_FLAGS if runtime=='python' else ()),*args])
            self.assertEqual(p,self.root/cwd)
        for task,runtime,cwd,args,_,_,_ in v.SUITES:
            cmd,p=v._fixed_command(task,self.root,runtimes)
            self.assertEqual(cmd,[runtimes[runtime],*(v.PY_FLAGS if runtime=='python' else ()),*args]); self.assertEqual(p,self.root/cwd)
        self.refuse('unapproved-suite',v._fixed_command,'fictional-command',self.root,runtimes)

    def test_bad_source_stops_before_any_runtime_or_subprocess(self):
        (self.root/'index.html').write_bytes(b'invented tamper')
        with patch.object(v,'_runtime_paths',side_effect=AssertionError('must not run')),patch.object(v.subprocess,'Popen',side_effect=AssertionError('must not run')):
            report=v.verify_release(self.root)
        self.assertEqual((report['status'],report['failed_stage'],report['reason'],report['checks']),('FAIL','source-integrity','root-checksum-mismatch',[]))

    def test_all_fixed_suites_run_on_private_curated_snapshot(self):
        seen=[]
        runtime={'python':'/example/local/python','node':'/example/local/node'}
        (self.root/'.git').mkdir(); (self.root/'.git/fake').write_text('invented local metadata')
        def capture(task,snapshot,paths,env):
            seen.append((task,snapshot)); self.assertNotEqual(snapshot,self.root); self.assertEqual(snapshot.stat().st_mode&0o077,0)
            self.assertFalse((snapshot/'.git').exists());self.assertEqual(v.verify_tree(snapshot,self.sha)[0],self.files)
            self.assertEqual(paths,runtime); self.assertNotIn('SARVAM_API_KEY',env)
            self.assertEqual(Path(env['HOME']).parent,snapshot.parent)
            return self.fake_summary(task)
        with patch.object(v,'_runtime_paths',return_value=runtime),patch.object(v,'_capture',side_effect=capture):
            report=v.verify_release(self.root,self.sha)
        self.assertEqual(report['status'],'PASS')
        self.assertEqual([s[0] for s in seen],[p[0] for p in v.RUNTIME_PROBES]+[s[0] for s in v.SUITES])
        self.assertEqual(len(report['checks']),34)
        self.assertEqual(report['schema'],'cue-lab-offline-release-check/2')
        self.assertEqual(report['runtime_identity'],{
            'python':{'version':'3.12.16','releaselevel':'final','serial':0,'unicode':'15.0.0'},
            'node':{'version':'24.24.0','unicode':'17.0'}})
        self.assertEqual(report['browser_runtime'],'NOT_TESTED');self.assertEqual(report['live_api'],'NOT_TESTED');self.assertTrue(report['external_manifest_digest_checked'])
        self.assertTrue(all(not p.exists() for _,p in seen))

    def test_unexpected_summary_stops_and_withholds_output(self):
        secret=b'FICTIONAL_SECRET_DO_NOT_ECHO'
        with patch.object(v,'_runtime_paths',return_value={'python':'/example/python','node':'/example/node'}),patch.object(v,'_capture',side_effect=[self.fake_summary(p[0]) for p in v.RUNTIME_PROBES]+[secret]) as capture:
            report=v.verify_release(self.root)
        self.assertEqual(capture.call_count,3); self.assertEqual(report['status'],'FAIL');self.assertEqual(report['failed_stage'],'standalone-build');self.assertNotIn(secret.decode(),json.dumps(report));self.assertEqual(report['checks'],[])

    def test_exact_runtime_identity_formats(self):
        self.assertEqual(v._interpret_identity('python-identity',b'3.13.5 final 0 15.1.0\n'),
                         {'version':'3.13.5','releaselevel':'final','serial':0,'unicode':'15.1.0'})
        self.assertEqual(v._interpret_identity('python-identity',b'3.15.0 candidate 2 17.0.0\n'),
                         {'version':'3.15.0','releaselevel':'candidate','serial':2,'unicode':'17.0.0'})
        for raw,u in [(b'24.24.0 17.0\n','17.0'),(b'24.24.0 17.0.1\n','17.0.1')]:
            self.assertEqual(v._interpret_identity('node-identity',raw),{'version':'24.24.0','unicode':u})

    def test_runtime_identity_refuses_extra_raw_or_malformed_output(self):
        py=b'3.12.16 final 0 15.0.0\n'; node=b'24.24.0 17.0\n'
        for probe,valid in [('python-identity',py),('node-identity',node)]:
            invalid=[b'',valid[:-1],valid+b'FICTIONAL_SECRET\n',b' '+valid,valid.replace(b'\n',b'\r\n'),
                     valid.replace(b'.',b'..',1),valid.replace(b' ',b'  ',1),b'\xff'+valid,
                     b'x'*(v.PROBE_OUTPUT_LIMIT+1),valid.decode(),bytearray(valid),
                     b'/fictional/local/executable\n',valid.replace(b'0',b'00',1),
                     valid.replace(b'.',b'.9999.',1)]
            for raw in invalid:
                with self.subTest(probe=probe,typ=type(raw)):
                    self.refuse('unexpected-runtime-identity',v._interpret_identity,probe,raw)
        for bad in (b'3.12.16 final 1 15.0.0\n',b'3.12.16 development 0 15.0.0\n',node):
            self.refuse('unexpected-runtime-identity',v._interpret_identity,'python-identity',bad)
        for bad in (b'24.24.0 undefined\n',b'24.24.0-pre 17.0\n',py):
            self.refuse('unexpected-runtime-identity',v._interpret_identity,'node-identity',bad)
        self.refuse('unapproved-suite',v._interpret_identity,'fictional-probe',py)

    def test_malformed_identity_stops_before_suites_and_withholds_output(self):
        bad=b'FICTIONAL_SECRET_AND_PATH'
        runtime={'python':'/example/python','node':'/example/node'}
        for stage,outputs,expected in [
            ('python-identity',[bad],{'python':None,'node':None}),
            ('node-identity',[self.fake_summary('python-identity'),bad],
             {'python':{'version':'3.12.16','releaselevel':'final','serial':0,'unicode':'15.0.0'},'node':None})]:
            with self.subTest(stage=stage),patch.object(v,'_runtime_paths',return_value=runtime),patch.object(v,'_capture',side_effect=outputs) as cap:
                report=v.verify_release(self.root)
            self.assertEqual((report['status'],report['failed_stage'],report['reason']),('FAIL',stage,'unexpected-runtime-identity'))
            self.assertEqual(report['runtime_identity'],expected)
            self.assertEqual(report['checks'],[])
            self.assertEqual(cap.call_count,len(outputs));self.assertNotIn(bad.decode(),json.dumps(report))

    def test_identity_probe_capture_uses_fixed_command_and_small_limits(self):
        runtimes={'python':'/example/python','node':'/example/node'}
        env={'HOME':'/example/home'};proc=Mock();proc.stdout.fileno.return_value=17;proc.wait.return_value=0
        with patch.object(v.subprocess,'Popen',return_value=proc) as launch,patch.object(v.select,'select',return_value=([17],[],[])) as poll,patch.object(v.os,'read',side_effect=[self.fake_summary('python-identity'),b'']) as read,patch.object(v.time,'monotonic',return_value=100):
            got=v._capture('python-identity',self.root,runtimes,env)
        self.assertEqual(got,self.fake_summary('python-identity'))
        launch.assert_called_once_with([runtimes['python'],*v.PY_FLAGS,'-I','-c',v.PY_IDENTITY],cwd=self.root,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True,shell=False)
        self.assertEqual(v.PROBE_TIMEOUT_SECONDS,10);self.assertEqual(v.PROBE_OUTPUT_LIMIT,1024)
        self.assertTrue(all(call.args[3]==10 for call in poll.call_args_list))
        self.assertEqual(read.call_args_list[0].args,(17,1025))
        proc.wait.assert_called_once_with(timeout=10)
        proc.stdout.close.assert_called_once()

    def test_identity_probe_timeout_and_output_cap_cleanup(self):
        runtimes={'python':'/example/python','node':'/example/node'}
        proc=Mock();proc.stdout.fileno.return_value=17
        with patch.object(v.subprocess,'Popen',return_value=proc),patch.object(v.select,'select',return_value=([],[],[])),patch.object(v,'_kill_group') as kill:
            self.refuse('process-timeout',v._capture,'node-identity',self.root,runtimes,{})
            kill.assert_called_once_with(proc)
        with patch.object(v.subprocess,'Popen',return_value=proc),patch.object(v.select,'select',return_value=([17],[],[])),patch.object(v.os,'read',return_value=b'x'*1025),patch.object(v,'_kill_group') as kill:
            self.refuse('process-output-limit',v._capture,'node-identity',self.root,runtimes,{})
            kill.assert_called_once_with(proc)

    def test_summary_cannot_pass_zero_skips_duplicate_or_noninteger(self):
        self.refuse('unexpected-suite-summary',v._interpret,'build-tests',b'Ran 0 tests in 0s\n\nOK\n')
        self.refuse('unexpected-suite-summary',v._interpret,'build-tests',b'Ran 3 tests in 0s\n\nOK (skipped=1)\n')
        self.refuse('unexpected-suite-summary',v._interpret,'build-tests',b'Ran 3 tests in 0s\nRan 3 tests in 0s\n\nOK\n')
        review=self.fake_summary('time-code-change-review-tests')
        self.assertEqual(v._interpret('time-code-change-review-tests',review)['count'],18)
        self.refuse('unexpected-suite-summary',v._interpret,'time-code-change-review-tests',review.replace(b'78 complete',b'77 complete'))
        self.refuse('unexpected-suite-summary',v._interpret,'time-code-change-review-tests',review.splitlines()[0])
        self.refuse('unexpected-suite-summary',v._interpret,'time-code-change-review-tests',review+b'fictional extra')
        raw=self.fake_summary('typed-field-properties')
        self.refuse('unexpected-suite-summary',v._interpret,'typed-field-properties',raw.replace(b'66920',b'66920.0'))
        self.refuse('unexpected-suite-summary',v._interpret,'typed-field-properties',raw.replace(b'"status": "PASS"',b'"status": "PASS", "status": "PASS"'))

    def test_capture_launch_flags_and_bounded_success(self):
        runtimes={'python':'/example/python','node':'/example/node'};env={'HOME':'/example/home'}
        proc=Mock();proc.stdout.fileno.return_value=17;proc.wait.return_value=0
        with patch.object(v.subprocess,'Popen',return_value=proc) as launch,patch.object(v.select,'select',return_value=([17],[],[])),patch.object(v.os,'read',side_effect=[b'local output',b'']):
            got=v._capture('standalone-build',self.root,runtimes,env)
        self.assertEqual(got,b'local output'); launch.assert_called_once_with([runtimes['python'],*v.PY_FLAGS,'tools/build.py','--check'],cwd=self.root,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True,close_fds=True,shell=False)
        proc.stdout.close.assert_called_once()

    def test_capture_timeout_and_output_cap_cleanup(self):
        runtime={'python':'/example/python','node':'/example/node'};proc=Mock();proc.stdout.fileno.return_value=17
        with patch.object(v.subprocess,'Popen',return_value=proc),patch.object(v.select,'select',return_value=([],[],[])),patch.object(v,'_kill_group') as kill:
            self.refuse('process-timeout',v._capture,'standalone-build',self.root,runtime,{})
            kill.assert_called_once_with(proc)
        with patch.object(v.subprocess,'Popen',return_value=proc),patch.object(v.select,'select',return_value=([17],[],[])),patch.object(v.os,'read',return_value=b'123456'),patch.object(v,'OUTPUT_LIMIT',5),patch.object(v,'_kill_group') as kill:
            self.refuse('process-output-limit',v._capture,'standalone-build',self.root,runtime,{})
            kill.assert_called_once_with(proc)

    def test_capture_unapproved_suite_fails_before_launch(self):
        with patch.object(v.subprocess,'Popen',side_effect=AssertionError('unapproved launch')):
            self.refuse('unapproved-suite',v._capture,'invented-unapproved',self.root,{}, {})

    def test_kill_group_only_before_reap(self):
        proc=Mock();proc.returncode=1
        with patch.object(v.os,'killpg') as kill:
            v._kill_group(proc);kill.assert_not_called()
        proc.returncode=None;proc.pid=1234
        with patch.object(v.os,'killpg') as kill:
            v._kill_group(proc);kill.assert_called_once_with(1234,v.signal.SIGKILL);proc.wait.assert_called_once_with(timeout=5)

    def test_failed_capture_nonzero_does_not_reveal_output(self):
        proc=Mock();proc.stdout.fileno.return_value=17;proc.wait.return_value=9;proc.returncode=9
        with patch.object(v.subprocess,'Popen',return_value=proc),patch.object(v.select,'select',return_value=([17],[],[])),patch.object(v.os,'read',side_effect=[b'FICTIONAL_SECRET',b'']):
            self.refuse('process-exit-nonzero',v._capture,'standalone-build',self.root,{'python':'/example/python','node':'/example/node'}, {})

    def test_snapshot_recheck_refuses_changed_copy(self):
        def capture(task,snapshot,*_):
            if task==v.SUITES[-1][0]: (snapshot/'index.html').write_bytes(b'fictional mutation')
            return self.fake_summary(task)
        with patch.object(v,'_runtime_paths',return_value={'python':'/example/python','node':'/example/node'}),patch.object(v,'_capture',side_effect=capture):
            report=v.verify_release(self.root)
        self.assertEqual((report['status'],report['failed_stage']),('FAIL','snapshot-recheck'))
        self.assertEqual((self.root/'index.html').read_bytes(),self.files['index.html'])

    def test_original_recheck_refuses_changed_source(self):
        def capture(task,snapshot,*_):
            if task==v.SUITES[-1][0]: (self.root/'README.md').write_bytes(b'fictional mutation')
            return self.fake_summary(task)
        with patch.object(v,'_runtime_paths',return_value={'python':'/example/python','node':'/example/node'}),patch.object(v,'_capture',side_effect=capture):
            report=v.verify_release(self.root)
        self.assertEqual((report['status'],report['failed_stage']),('FAIL','original-recheck'))

    def test_argument_failure_withholds_unrecognized_value(self):
        output=io.StringIO()
        with redirect_stdout(output),patch.object(v,'verify_release',side_effect=AssertionError('must not run')):
            code=v.main(['--expected-manifest-sha','FICTIONAL_SECRET'])
        self.assertEqual(code,2);self.assertNotIn('FICTIONAL_SECRET',output.getvalue());self.assertEqual(json.loads(output.getvalue())['reason'],'invalid-arguments')

    def test_runtime_lookup_refuses_relative_path_entries(self):
        with patch.dict(os.environ,{'PATH':'.:relative:/absolute:/second'},clear=True),patch.object(v.shutil,'which',return_value=None) as lookup:
            self.refuse('required-runtime-not-found',v._runtime_paths)
        lookup.assert_called_once_with('node',path='/absolute:/second')


if __name__=='__main__':
    unittest.main()

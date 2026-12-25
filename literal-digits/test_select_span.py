"""Independent authored selector reports, fixed Unicode17 scope, and actual local CLI."""
import hashlib
import json
import os
from pathlib import Path
import pty
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import select_span as span
import compare_tokens as original

HERE = Path(__file__).resolve().parent
CLI = HERE / 'select_span.py'
FLAGS = ('--reference-digits', 'ascii', '--candidate-digits', 'devanagari')
FIXTURE_SHA = '89a884b7045a8173433b0888f651017dfed50163ad425302d1b74bba7152df80'
OLD_SHA = '3140e0948f144f10e669dc9c7324f3461a5e43c66b4cc5cc537f2b3899de5798'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def packed(report):
    return (json.dumps(report, separators=(',', ':'), ensure_ascii=True) + '\n').encode('ascii')


def run(raw, flags=FLAGS, cli=CLI):
    return subprocess.run([sys.executable, '-I', '-S', '-B', str(cli), *flags],
                          input=raw, capture_output=True, timeout=5, check=False)


def frame(ref, text):
    return (ref + '\n' + text + '\n').encode('utf-8')


def controls():
    raw = (HERE / 'span-controls.json').read_bytes()
    if sha(raw) != FIXTURE_SHA:
        raise AssertionError('changed frozen expectations')
    data = json.loads(raw)
    if data['original_comparator_sha256'] != OLD_SHA:
        raise AssertionError('changed original oracle')
    return data['cases']


def interval_digest(points):
    runs = []
    for i in sorted(points):
        if runs and i == runs[-1][1] + 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    return len(runs), sha(''.join(f'{a:06X}..{b:06X}\n' for a, b in runs).encode('ascii'))


class LiteralSpan(unittest.TestCase):
    def test_exact_frozen_unicode17_membership(self):
        # Independently reviewed canonical merged interval hashes from versioned
        # Unicode17 Decimal property and restricted L/M minus DICP tables.
        self.assertEqual(len(span.DECIMALS), 770)
        self.assertEqual(interval_digest(span.DECIMALS), (72, '4b4e849e655688d914859bb6bb2ff1edc6ffee5e5b5550e2d341137699af27a9'))
        self.assertEqual((len(span.LETTERS), len(span.MARKS)), (565, 203))
        self.assertEqual(interval_digest(span.WORD_BODY), (109, '7df9c30a50d36a6030dd414462b4394ab689b57937392efe2721690ec71f0c73'))
        self.assertFalse(span.LETTERS & span.MARKS)
        self.assertFalse(span.WORD_BODY & span.DECIMALS)
        self.assertEqual(sha((HERE / 'compare_tokens.py').read_bytes()), OLD_SHA)
        self.assertEqual(set(span.STARTS), set(original.INDIC_DECIMAL_V2))
        for name, zero in span.STARTS.items():
            self.assertEqual(''.join(map(chr, range(zero, zero + 10))), original.INDIC_DECIMAL_V2[name])
        # Every Nd scalar not in the ten declared alphabets is visible to the
        # whole-line run guard (including Unicode17-only astral decimals).
        for cp in span.DECIMALS:
            with self.subTest(cp=cp):
                c = chr(cp)
                self.assertEqual(span._runs('Code 0017 ' + c + '.'), [(5, 9), (10, 11)])
        self.assertNotIn(0x200D, span.WORD_BODY)
        self.assertNotIn(0x034F, span.WORD_BODY)

    def test_frozen_independent_complete_direct_reports_and_exact_offsets(self):
        cases = controls()
        self.assertEqual(len(cases), 96)
        self.assertEqual(sum(c['report']['selection_status'] == 'selected' for c in cases), 43)
        for c in cases:
            with self.subTest(label=c['label']):
                actual = span.select_span(c['reference'], c['candidate'], c['reference_digits'], c['candidate_digits'])
                self.assertEqual(actual, c['report'])
                self.assertTrue(actual['review_required'] and actual['context_not_evaluated'])
                self.assertNotIn('state', actual)
                selected = actual['selected_span']
                if selected is not None:
                    candidate_bytes = c['candidate'].encode('utf-8')
                    token = selected['token']
                    self.assertEqual(c['candidate'][selected['codepoint_start']:selected['codepoint_end']], token)
                    self.assertEqual(candidate_bytes[selected['utf8_start']:selected['utf8_end']], token.encode('utf-8'))
                    self.assertEqual(sha(token.encode('utf-8')), selected['token_sha256'])
                    self.assertEqual(actual['token_comparison'], original.compare_indic_decimal_v2(
                        c['reference'], token, c['reference_digits'], c['candidate_digits']))
                else:
                    self.assertIsNone(actual['token_comparison'])

    def test_all_authored_actual_cli_exact_bytes_and_review_exit(self):
        for c in controls():
            with self.subTest(label=c['label']):
                p = run(frame(c['reference'], c['candidate']), ('--reference-digits', c['reference_digits'], '--candidate-digits', c['candidate_digits']))
                self.assertEqual((p.returncode, p.stdout, p.stderr), (11, packed(c['report']), b''))
        p = run(frame('0017', 'कोड ००१७ है।'), ('--candidate-digits', 'devanagari', '--reference-digits', 'ascii'))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (11, packed(span.select_span('0017', 'कोड ००१७ है।', 'ascii', 'devanagari')), b''))

    def test_no_loader_for_refused_selection_or_invalid_direct_types(self):
        class Trap(str):
            def __hash__(self): raise AssertionError('called hostile hash')
            def __eq__(self, _): raise AssertionError('called hostile equality')
            def encode(self, *_, **__): raise AssertionError('called hostile encode')
        with patch.object(span, '_load_comparator', side_effect=AssertionError('unexpected load')) as load:
            for c in controls():
                if c['report']['selection_status'] == 'abstain':
                    self.assertEqual(span.select_span(c['reference'], c['candidate'], c['reference_digits'], c['candidate_digits']), c['report'])
            for idx in range(4):
                for invalid in (None, 1, [], {}, b'a', Trap('ascii')):
                    args = ['0017','Code 0017.','ascii','ascii']; args[idx] = invalid
                    with self.assertRaisesRegex(TypeError, '^Expected four ordinary string arguments[.]$'):
                        span.select_span(*args)
            for args,error in [(['0017','Code 0017.','ASCII','ascii'],'invalid_arguments'),
                               (['0017','Code\r0017','ascii','ascii'],'expected_two_lf_lines'),
                               (['0017','Code\n0017','ascii','ascii'],'expected_two_lf_lines'),
                               (['0017','\ud800','ascii','ascii'],'invalid_utf8'),
                               (['\udfff','Code 0017.','ascii','ascii'],'invalid_utf8'),
                               (['0017','x'*16384,'ascii','ascii'],'input_limit'),
                               (['0017','क'*5462,'ascii','ascii'],'input_limit')]:
                with self.assertRaisesRegex(ValueError, '^'+error+'$'):
                    span.select_span(*args)
            load.assert_not_called()
        # Exactly one comparator invocation for a valid selected span.
        expected = original.compare_indic_decimal_v2('0017','0018','ascii','ascii')
        with patch.object(span, '_load_comparator', return_value=unittest.mock.Mock(return_value=expected)) as load:
            report = span.select_span('0017','Code 0018.','ascii','ascii')
            self.assertEqual(report['token_comparison'],expected)
            load.assert_called_once_with()
            load.return_value.assert_called_once_with('0017','0018','ascii','ascii')

    def test_actual_cli_framing_size_and_status(self):
        bad = [(b'', 'expected_two_lf_lines'), (b'0017\n', 'expected_two_lf_lines'),
               (b'0017\nCode 0017.', 'expected_two_lf_lines'), (b'0017\nCode 0017.\n\n', 'expected_two_lf_lines'),
               (b'0017\r\nCode 0017.\n','expected_two_lf_lines'), (b'0017\n\xed\xa0\x80\n','invalid_utf8'),
               (b'0017\n\xff\n','invalid_utf8'), (b'0017\n'+b'a'*16384+b'\n','input_limit')]
        for raw,error in bad:
            p=run(raw)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b'',(error+'\n').encode()))
        flags_duplicate = ('--reference-digits','ascii','--reference-digits','ascii')
        for flags in ((), ('--help','x'), flags_duplicate, ('--reference-dig','ascii','--candidate-digits','ascii'),
                      ('--reference-digits','ASCII','--candidate-digits','ascii'), ('--reference-digits','ascii','--candidate-digits','a'*33)):
            p=run(b'',flags)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b'',b'invalid_arguments\n'))
        p=run(b'',('--help',)); self.assertEqual((p.returncode,p.stdout,p.stderr),(0,span.USAGE,b''))
        for n in (16383,16384):
            text='a'*(n-6-4-1)+' 0017'
            raw=frame('0017',text)
            self.assertEqual(len(raw),n)
            p=run(raw,('--reference-digits','ascii','--candidate-digits','ascii'))
            self.assertEqual((p.returncode,p.stdout,p.stderr),(11,packed(span.select_span('0017',text,'ascii','ascii')),b''))
        master,slave=pty.openpty()
        try:
            p=subprocess.run([sys.executable,'-I','-S','-B',str(CLI),*FLAGS],stdin=slave,capture_output=True,timeout=5)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(2,b'',b'stdin_tty\n'))
        finally:
            os.close(master);os.close(slave)

    def test_exact_pinned_source_refusal_on_actual_cli(self):
        valid=frame('0017','कोड ००१७।')
        refused=frame('0017','कोड ००१७ और ००१७।')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); cli=root/'select_span.py'; cli.write_bytes(CLI.read_bytes())
            source=root/'compare_tokens.py'
            old=(HERE/'compare_tokens.py').read_bytes()
            p=run(valid,cli=cli);self.assertEqual((p.returncode,p.stdout,p.stderr),(3,b'',b'source_integrity\n'))
            p=run(refused,cli=cli);self.assertEqual((p.returncode,p.stdout,p.stderr),(11,packed(span.select_span('0017','कोड ००१७ और ००१७।','ascii','devanagari')),b''))
            for altered in (b'x', b'x'+old[1:]):
                source.write_bytes(altered)
                p=run(valid,cli=cli);self.assertEqual((p.returncode,p.stdout,p.stderr),(3,b'',b'source_integrity\n'))
                source.unlink()
            target=root/'target';target.write_bytes(old)
            for kind in ('symlink','hardlink','fifo','directory'):
                if kind=='symlink':source.symlink_to(target)
                elif kind=='hardlink':os.link(target,source)
                elif kind=='fifo':os.mkfifo(source)
                else:source.mkdir()
                p=run(valid,cli=cli);self.assertEqual((p.returncode,p.stdout,p.stderr),(3,b'',b'source_integrity\n'))
                if kind=='directory':source.rmdir()
                else:source.unlink()
            source.write_bytes(old)
            p=run(valid,cli=cli)
            self.assertEqual((p.returncode,p.stdout,p.stderr),(11,packed(span.select_span('0017','कोड ००१७।','ascii','devanagari')),b''))

    def test_local_io_faults_sanitized_and_short_write(self):
        with patch.object(span.os,'isatty',return_value=False),patch.object(span.os,'read',side_effect=OSError('private-marker')),patch.object(span,'_emit',return_value=True) as emit:
            self.assertEqual(span.main(list(FLAGS)),3)
            emit.assert_called_once_with(2,b'input_io\n')
        with patch.object(span.os,'write',return_value=0):
            self.assertFalse(span._emit(1,b'123'))
        with patch.object(span.os,'write',side_effect=OSError('private-marker')):
            self.assertFalse(span._emit(1,b'123'))
        with patch.object(span.os,'isatty',return_value=False),patch.object(span.os,'read',side_effect=[frame('0017','कोड ००१७ और ००१७।'),b'']),patch.object(span,'_emit',side_effect=[False,True]) as emit:
            self.assertEqual(span.main(list(FLAGS)),3)
            self.assertEqual(emit.call_args_list[-1].args,(2,b'output_io\n'))
        # Actual broken stdout pipe, no raw error or candidate echoed.
        with tempfile.TemporaryFile() as f:
            f.write(frame('0017','कोड ००१७।'));f.seek(0)
            read_fd,write_fd=os.pipe();os.close(read_fd)
            try:
                p=subprocess.run([sys.executable,'-I','-S','-B',str(CLI),*FLAGS],stdin=f,stdout=write_fd,stderr=subprocess.PIPE,timeout=5)
                self.assertEqual((p.returncode,p.stderr),(3,b'output_io\n'))
            finally:
                os.close(write_fd)


if __name__ == '__main__':
    unittest.main()

#!/usr/bin/env node
/* TEXTJOIN regression tests — run: node test_textjoin.js */
const T = require('./textjoin.js');
let pass = 0, fail = 0;
function eq(name, got, want) {
  const ok = got === want;
  if (ok) pass++; else { fail++; console.log('FAIL', name, '\n got :', JSON.stringify(got), '\n want:', JSON.stringify(want)); }
}
function ok(name, cond, detail) { if (cond) pass++; else { fail++; console.log('FAIL', name, detail || ''); } }

/* T1: two consecutive sections — the reported bug */
{
  const r = T.join('AAAWEQ123asfa\nseq1231\n\n', 'q2e312fsfas\n1231gs\n\n');
  eq('t1_two_sections', r.text, 'AAAWEQ123asfa\nseq1231\nq2e312fsfas\n1231gs');
  ok('t1_no_artificial_gap', !/\n{3,}/.test(r.text));
}

/* T2: multiple sections accumulate without gap growth */
{
  const caps = ['alpha one\nalpha two\n', '\n\nbeta one\nbeta two\n\n', 'gamma one', 'delta one\ndelta two\n'];
  const r = T.joinAll(caps);
  eq('t2_multi', r.text, 'alpha one\nalpha two\nbeta one\nbeta two\ngamma one\ndelta one\ndelta two');
}

/* T3: large scrolling distance (non-contiguous captures join cleanly) */
{
  const r = T.join('start of doc\nmiddle line\n', 'far away section\nend\n');
  eq('t3_large_distance', r.text, 'start of doc\nmiddle line\nfar away section\nend');
}

/* T4: overlapping captures — dedupe boundary */
{
  const r = T.join('line one\nline two\nline three', 'line two\nline three\nline four');
  eq('t4_overlap', r.text, 'line one\nline two\nline three\nline four');
  ok('t4_overlap_detected', r.stats.overlap > 0, JSON.stringify(r.stats));
}

/* T5: repeated capture of same section — no duplication */
{
  const r = T.join('aaa\nbbb\nccc', 'aaa\nbbb\nccc');
  eq('t5_repeat', r.text, 'aaa\nbbb\nccc');
  ok('t5_marked_duplicate', r.stats.duplicate === true);
}

/* T6: intentional blank paragraph INSIDE a capture is preserved */
{
  const r = T.join('intro text', 'para one\n\npara two\n\npara three');
  eq('t6_interior_breaks', r.text, 'intro text\npara one\n\npara two\n\npara three');
}

/* T7: code block + indentation preserved */
{
  const r = T.join('before code', 'def f():\n    if x:\n        return 1\n    return 0\n\nafter');
  eq('t7_code_indent', r.text,
     'before code\ndef f():\n    if x:\n        return 1\n    return 0\n\nafter');
}

/* T8: mixed punctuation/numbers/special chars, word order preserved */
{
  const a = 'Price: ₱1,234.56 — 50%+tax (v2.0)\nemail: a@b.co #tag_1';
  const b = 'next: café→naïve… "quotes" \\ path / end.';
  const r = T.join(a, b);
  eq('t8_special', r.text, a + '\n' + b);
}

/* T9: long document — 200 capture sections */
{
  const caps = [];
  for (let i = 0; i < 200; i++) caps.push(`section ${i} line A\nsection ${i} line B\n`);
  const r = T.joinAll(caps);
  const lines = r.text.split('\n');
  eq('t9_count_200', lines.length, 400);
  ok('t9_order', r.text.startsWith('section 0') && r.text.includes('section 199 line B'));
  ok('t9_no_gaps', !/\n{3,}/.test(r.text));
}

/* T10: partial-line overlap (mid-line scroll capture) */
{
  const r = T.join('the quick brown fox jumps', 'brown fox jumps over');
  eq('t10_midline_overlap', r.text, 'the quick brown fox jumps over');
}

/* T11: empty/whitespace-only capture does not corrupt or add gap */
{
  const r = T.join('keep me', '   \n\n  \n');
  eq('t11_empty_capture', r.text, 'keep me');
  ok('t11_flagged', r.stats.emptyCapture === true);
}

/* T12: first capture has no predecessor */
{
  const r = T.join('', '\n\nhello world\n\n');
  eq('t12_first', r.text, 'hello world');
}

/* T13: CRLF normalization */
{
  const r = T.join('a\r\nb\r\n', 'c\r\nd');
  eq('t13_crlf', r.text, 'a\nb\nc\nd');
}

/* T14: keepEdgeBreaks policy preserves ONE paragraph break */
{
  const r = T.join('end of para', '\n\nstart of next para', { keepEdgeBreaks: true });
  eq('t14_edgebreak_opt', r.text, 'end of para\n\nstart of next para');
  const r2 = T.join('end of para', '\n\nstart of next para');
  eq('t14_default_strict', r2.text, 'end of para\nstart of next para');
}

/* T15: spaces within sentences preserved exactly */
{
  const a = 'word  double-space  kept';
  const b = 'and   triple   spaces';
  const r = T.join(a, b);
  eq('t15_spaces', r.text, a + '\n' + b);
}

/* T16: overlapping partial duplicate at boundary doesn't duplicate content */
{
  const r = T.joinAll(['one\ntwo\nthree', 'three\nfour', 'four\nfive\nsix']);
  eq('t16_chain_overlap', r.text, 'one\ntwo\nthree\nfour\nfive\nsix');
}

/* T17: unicode/emoji preserved */
{
  const r = T.join('α β γ  🎯', 'δ ε ζ — end');
  eq('t17_unicode', r.text, 'α β γ  🎯\nδ ε ζ — end');
}

console.log(`\n=== ${pass} PASS / ${fail} FAIL ===`);
process.exit(fail ? 1 : 0);

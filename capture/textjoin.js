#!/usr/bin/env node
/* TEXTJOIN — continuous text capture engine.
 * Joins successive clipboard captures (e.g. scroll-and-copy sessions) into
 * one continuous document WITHOUT artificial gaps, WITH boundary dedupe,
 * preserving interior formatting, indentation, and intentional breaks.
 *
 * Root cause addressed: each raw capture carries selection-edge artifacts
 * (trailing/leading blank lines, block-boundary newlines). Naive
 * concatenation turns those into visible gaps; naive whitespace-stripping
 * destroys intentional paragraph breaks and code indentation.
 *
 * Policy: edge blank LINES are artifacts by default (strict). Interior
 * whitespace is never touched. Overlapping boundaries are deduplicated by
 * longest suffix/prefix match. Optionally preserveEdgeBreaks keeps ONE
 * blank line at a boundary when the source capture showed blank lines.
 *
 * Works in browser (window.TextJoiner) and Node (module.exports). */
(function (root, factory) {
  const api = factory();
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.TextJoiner = api;
})(typeof self !== 'undefined' ? self : globalThis, function () {
  'use strict';

  const isBlankLine = (l) => /^\s*$/.test(l);

  function normalize(s) {
    return String(s == null ? '' : s).replace(/\r\n?/g, '\n');
  }

  /* Strip whitespace-only lines at the edges. Interior untouched.
   * Returns {text, leadBlanks, trailBlanks} counts for policy decisions. */
  function trimEdges(s) {
    const lines = s.split('\n');
    let i = 0, j = lines.length - 1, lead = 0, trail = 0;
    while (i <= j && isBlankLine(lines[i])) { i++; lead++; }
    while (j >= i && isBlankLine(lines[j])) { j--; trail++; }
    if (i > j) return { text: '', leadBlanks: lead, trailBlanks: trail, empty: true };
    return { text: lines.slice(i, j + 1).join('\n'),
             leadBlanks: lead, trailBlanks: trail, empty: false };
  }

  /* Longest k such that suffix of `a` (k chars) === prefix of `b` (k chars).
   * Line-boundary matches preferred; char-level fallback bounded to edges. */
  function overlapLen(a, b) {
    const max = Math.min(a.length, b.length);
    if (max === 0) return 0;
    // 1) line-level: compare trailing lines of a with leading lines of b
    const la = a.split('\n'), lb = b.split('\n');
    let lineK = 0;
    for (let k = 1; k <= Math.min(la.length, lb.length); k++) {
      const sa = la.slice(la.length - k).join('\n');
      const sb = lb.slice(0, k).join('\n');
      if (sa === sb) lineK = sa.length;   // join('\n') already includes inner newlines
      else break;
    }
    // 2) char-level on bounded window (captures can split mid-line)
    const CAP = 4000;
    const aEnd = a.slice(-CAP), bStart = b.slice(0, CAP);
    let charK = 0;
    const lim = Math.min(aEnd.length, bStart.length);
    for (let k = lim; k > 0; k--) {
      if (aEnd.endsWith(bStart.slice(0, k))) { charK = k; break; }
    }
    // prefer whichever evidence is stronger; char-level needs >=8 chars
    // to avoid trivial coincidental overlaps
    return Math.max(lineK, charK >= 8 ? charK : 0);
  }

  /* join(previousAccumulated, rawCapture, opts) -> {text, stats}
   * opts.keepEdgeBreaks: preserve one blank line at boundary if source had blanks
   * opts.dryRun: don't mutate anything (pure anyway) */
  function join(prev, next, opts) {
    opts = opts || {};
    const stats = { overlap: 0, trimmedLead: 0, trimmedTrail: 0,
                    edgeBlanksPrev: 0, edgeBlanksNext: 0,
                    joined: false, duplicate: false, emptyCapture: false };
    const p = trimEdges(normalize(prev));
    const n = trimEdges(normalize(next));
    stats.trimmedLead = n.leadBlanks; stats.trimmedTrail = n.trailBlanks;
    stats.edgeBlanksPrev = p.trailBlanks; stats.edgeBlanksNext = n.leadBlanks;
    if (n.empty) { stats.emptyCapture = true; return { text: p.text, stats }; }
    if (p.empty) {
      stats.joined = true;
      return { text: n.text, stats };
    }
    const ov = overlapLen(p.text, n.text);
    stats.overlap = ov;
    if (ov >= n.text.length) {           // entire capture already present
      stats.duplicate = true;
      return { text: p.text, stats };
    }
    let sep;
    if (ov > 0) {
      sep = '';                          // shared text continues seamlessly
      stats.joined = true;
      return { text: p.text + n.text.slice(ov), stats };
    }
    // no overlap: separate blocks. Collapse edge artifacts to ONE newline,
    // or preserve a paragraph break if policy allows and evidence exists.
    const hadEdgeBlanks = p.trailBlanks > 0 || n.leadBlanks > 0;
    if (opts.keepEdgeBreaks && hadEdgeBlanks) sep = '\n\n';
    else sep = '\n';
    stats.joined = true;
    return { text: p.text + sep + n.text, stats };
  }

  /* Batch join for scroll sessions: captures[] -> {text, stats[]} */
  function joinAll(captures, opts) {
    let acc = '', stats = [];
    for (const c of captures || []) {
      const r = join(acc, c, opts);
      acc = r.text; stats.push(r.stats);
    }
    return { text: acc, stats };
  }

  return { join, joinAll, normalize, trimEdges, overlapLen };
});

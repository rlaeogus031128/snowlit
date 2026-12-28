import type { Highlight, PageBlocks } from "./api";

// Where highlights and comments fall on a page: on their own words in the original, and on the sentences that
// translate those words where the translation is set in the page. No AI: code only.

// Compatibility forms and accents folded: a ligature "ﬁ" matches "fi", a math letter "𝑥" an "x", "é" an "e"
export const squash = (s: string) => s.normalize("NFKD").toLowerCase().replace(/[^a-z0-9]/g, "");
/** The same for a text in any script. */
const letters = (s: string) => s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

/** loose: a whole translated sentence standing for a few words of the original. */
export type Range = { a: number; b: number; h: Highlight; loose?: boolean };
type Ranges = Map<number, Range[]>;

/** The occurrence of `key` nearest to `near`. */
function nearest(s: string, key: string, near: number) {
  let best = -1;
  for (let i = s.indexOf(key); i >= 0; i = s.indexOf(key, i + 1)) {
    if (best < 0 || Math.abs(i - near) < Math.abs(best - near)) best = i;
    if (i >= near) break;
  }
  return best;
}

/** Where a highlight's words are in a squashed text: [start, length], or null. */
function find(text: string, h: Highlight): [number, number] | null {
  const key = squash(h.text);
  if (!key) return null;
  const pos = h.pos == null ? text.indexOf(key) : nearest(text, key, h.pos);
  if (pos >= 0) return [pos, key.length];
  const head = key.length > 60 ? text.indexOf(key.slice(0, 60)) : -1;
  return head < 0 ? null : [head, Math.min(key.length, text.length - head)];
}

/** The page's text items as one squashed string, and the way back to the items. */
function indexItems(items: string[], fold: (s: string) => string) {
  const starts: number[] = [];
  let S = "";
  items.forEach((s) => { starts.push(S.length); S += s + " "; });
  const sq: string[] = [];
  const idx: number[] = [], ends: number[] = [];  // where each letter's character starts and ends in S
  for (let i = 0; i < S.length;) {  // by code point ("𝑥" is two UTF-16 units); "ﬁ" gives two letters at one place
    const ch = String.fromCodePoint(S.codePointAt(i)!);
    for (const c of fold(ch)) { sq.push(c); idx.push(i); ends.push(i + ch.length); }
    i += ch.length;
  }
  /** Marks letters from..to (exclusive) for a highlight. */
  const put = (out: Ranges, from: number, to: number, h: Highlight, loose?: boolean) => {
    if (to <= from || from >= idx.length) return;
    const a = idx[from], b = ends[Math.min(to, idx.length) - 1];
    items.forEach((s, i) => {
      const st = starts[i], en = st + s.length;
      if (en <= a || st >= b || !s) return;
      out.set(i, [...(out.get(i) || []), { a: Math.max(a, st) - st, b: Math.min(b, en) - st, h, loose }]);
    });
  };
  return { text: sq.join(""), put };
}

/** Map highlight sentences onto pdf.js text items (character ranges per item). `tr`: the page's paragraphs with their
 * translation, when it is set in the page; `source`: the original page's squashed text, to tell repeated words apart. */
export function computeRanges(items: string[], hls: Highlight[], tr?: PageBlocks | null, source?: string): Ranges {
  const out: Ranges = new Map();
  if (!hls.length || !items.length) return out;
  const rest = tr?.items ? onTranslation(out, items, hls, tr, source) : hls;
  if (!rest.length) return out;
  const { text, put } = indexItems(items, squash);
  for (const h of rest) {
    const at = find(text, h);
    if (!at) continue;
    // a word or two is marked only right where it was selected: elsewhere it is another occurrence
    if (squash(h.text).length < 8 && (h.pos == null || Math.abs(at[0] - h.pos) > 3)) continue;
    put(out, at[0], at[0] + at[1], h);
  }
  return out;
}

// ---- on the translation

/** Marks the sentences that translate each highlight's words; returns the highlights it has no place for (a paragraph
 * kept in the original: they are looked for as usual). */
function onTranslation(out: Ranges, items: string[], hls: Highlight[], tr: PageBlocks, source?: string): Highlight[] {
  const page = indexItems(items, letters), blocks = tr.blocks, texts = blocks.map((b) => squash(b.text));
  const places = locate(page.text, blocks.map((b) => letters(tr.items![b.id] || "")));
  const pairs = new Map<number, ReturnType<typeof pairUp>>();
  return hls.filter((h) => {
    const spans = spansOf(h, texts, source);
    let marked = false;
    for (const { i, a, b } of spans) {
      if (!places[i]) continue;
      if (!pairs.has(i)) pairs.set(i, pairUp(blocks[i].text, tr.items![blocks[i].id]));
      for (const [from, to, loose] of translatedSpans(h, a, b, pairs.get(i)!)) {
        const r = places[i]!(from, to);
        if (r) { page.put(out, r[0], r[1], h, loose); marked = true; }
      }
    }
    return !marked;
  });
}

/** Where each paragraph's letters are in the page's: a function from a part of the page to the part of the paragraph
 * in it, or null. The page may have letters the paragraph lacks (the line numbers of a manuscript under review), so
 * a place is not simply so many letters from the paragraph's start. */
function within(source: string, texts: string[]) {
  let cur = 0;
  return texts.map((t) => {
    const heads = t ? [40, 24, 12].map((n) => t.slice(0, n)) : [];
    const s = [...heads.map((h) => source.indexOf(h, cur)), ...heads.slice(0, 1).map((h) => source.indexOf(h))].find((i) => i >= 0) ?? -1;
    if (s < 0) return null;
    const { at, k } = source.startsWith(t, s) ? { at: [[0, s]] as [number, number][], k: t.length } : pieces(source, t, s);
    if (!at.length) return null;
    cur = at[at.length - 1][1] + k;
    return (from: number, to: number): [number, number] | null => {
      const inside = at.filter(([, p]) => p < to && p + k > from);
      if (!inside.length) return null;
      const [i0, p0] = inside[0], [i1, p1] = inside[inside.length - 1];
      return [i0 + Math.max(0, from - p0), i1 + Math.min(k, to - p1)];
    };
  });
}

/** The paragraphs a highlight's words are in, with their place in each (in squashed letters). */
function spansOf(h: Highlight, texts: string[], source?: string) {
  if (squash(h.text).length < 8 && h.pos == null) return [];
  const cut = (at: [number, number] | null, starts: number[]) => !at ? [] : texts.flatMap((t, i) => {
    const a = Math.max(0, at[0] - starts[i]), b = Math.min(t.length, at[0] + at[1] - starts[i]);
    return starts[i] >= 0 && b > a ? [{ i, a, b }] : [];
  });
  if (source) {
    const at = find(source, h);
    const spans = !at ? [] : within(source, texts).flatMap((place, i) => {
      const r = place?.(at[0], at[0] + at[1]);
      return r && r[1] > r[0] ? [{ i, a: r[0], b: r[1] }] : [];
    });
    if (spans.length) return spans;
  }
  let n = 0;
  return cut(find(texts.join(""), h), texts.map((t) => (n += t.length) - t.length));
}

/** The pieces of k letters of a text found in the page's, one after another, each close to where the one before puts
 * it: [letter of the text, letter of the page]. */
function pieces(page: string, t: string, from: number) {
  const k = Math.min(8, t.length), at: [number, number][] = [];
  for (let i = 0; k && i + k <= t.length; i++) {
    const piece = t.slice(i, i + k), last = at[at.length - 1];
    let p: number;
    if (last) {
      const near = page.slice(last[1] + 1, last[1] + (i - last[0]) + 20 + k).indexOf(piece);
      p = near < 0 ? -1 : last[1] + 1 + near;
    } else { p = page.indexOf(piece, from); if (p < 0) p = page.indexOf(piece); }
    if (p >= 0) at.push([i, p]);
  }
  return { at, k };
}

/** Where each paragraph's translation is in the page's letters: a function from a part of the translation to its place
 * there, or null. Formulas are drawn, not written, so the page lacks their letters: pieces of text are matched one
 * after another, each close to where the one before puts it. */
function locate(page: string, trs: string[]) {
  let from = 0;
  return trs.map((t) => {
    const { at, k } = pieces(page, t, from);
    if (!at.length) return null;
    from = at[at.length - 1][1] + k;
    return (a: number, b: number): [number, number] | null => {
      const inside = at.filter(([i]) => i < b && i + k > a);
      if (!inside.length) return null;
      const [i0, p0] = inside[0], [i1, p1] = inside[inside.length - 1];
      return [p0 + Math.max(0, a - i0), p1 + Math.min(k, b - i1)];
    };
  });
}

const ABBR = /(?:\b(?:al|e\.g|i\.e|etc|cf|vs|resp|approx|Fig|Figs|Eq|Eqs|Sec|Secs|Tab|Thm|Def|No|Dr|St)|\b[A-Z]|^\s*\d{1,2})\.$/;
/** A paragraph's sentences. */
export function sentences(text: string): string[] {
  const out: string[] = [];
  let start = 0;
  for (const m of text.matchAll(/[.!?。！？]["'”’)\]]*(?=\s|$)|[。！？]/g)) {
    const end = m.index! + m[0].length, s = text.slice(start, end), next = text.slice(end).trimStart();
    if (end < text.trimEnd().length && (ABBR.test(s) || /^(?:[a-z][a-z ]|[,;)])/.test(next))) continue;  // a Latin letter with Hangul right after it does start one
    out.push(s); start = end;
  }
  if (letters(text.slice(start))) out.push(text.slice(start));
  else if (out.length) out[out.length - 1] += text.slice(start);
  return out;
}

const terms = (s: string) => new Set((s.normalize("NFKC").toLowerCase().match(/[a-z][a-z0-9-]+|\d+(?:\.\d+)?/g) || []));
const MOVES: [number, number, number][] = [[1, 1, 0], [1, 2, .3], [2, 1, .3], [2, 2, 1.1], [1, 3, .6], [3, 1, .6], [1, 0, 1.2], [0, 1, 1.2]];

/** Which sentences of a translation stand for which of the original: the pairing, in order, whose lengths and shared
 * terms (numbers, names, words left in English) agree best. */
export function pairUp(src: string, dst: string) {
  const S = sentences(src), T = sentences(dst), ls = S.map((s) => letters(s).length), lt = T.map((s) => letters(s).length);
  const sum = (xs: number[]) => xs.reduce((x, y) => x + y, 0), ratio = sum(ls) / Math.max(1, sum(lt));
  const ts = S.map(terms), tt = T.map(terms);
  const cost = (i: number, j: number, m: number, n: number) => {
    if (!m || !n) return 0;
    const a = sum(ls.slice(i, i + m)), b = sum(lt.slice(j, j + n)) * ratio;
    const kept = tt.slice(j, j + n).flatMap((x) => [...x]), known = new Set(ts.slice(i, i + m).flatMap((x) => [...x]));
    return Math.abs(a - b) / Math.max(1, a + b) + (kept.length ? .9 * (1 - kept.filter((x) => known.has(x)).length / kept.length) : .2);
  };
  const best = S.concat("").map(() => T.concat("").map(() => ({ c: Infinity, m: 0, n: 0 })));
  best[0][0].c = 0;
  for (let i = 0; i <= S.length; i++) for (let j = 0; j <= T.length; j++) for (const [m, n, extra] of MOVES) {
    if (i + m > S.length || j + n > T.length || best[i][j].c === Infinity) continue;
    const c = best[i][j].c + extra + cost(i, j, m, n), to = best[i + m][j + n];
    if (c < to.c) { to.c = c; to.m = m; to.n = n; }
  }
  const pair: number[][] = S.map(() => []);
  for (let i = S.length, j = T.length; i > 0 || j > 0;) {
    const { m, n } = best[i][j];
    for (let x = i - m; x < i; x++) for (let y = j - n; y < j; y++) pair[x].push(y);
    i -= m; j -= n;
  }
  return { S, T, pair };
}

/** The parts of a paragraph's translation (in its letters) that stand for letters a..b of the original: whole
 * sentences, or just the words where the translation kept them in English. */
function translatedSpans(h: Highlight, a: number, b: number, { S, T, pair }: ReturnType<typeof pairUp>): [number, number, boolean][] {
  let n = 0;
  const over = S.map((s) => { const len = squash(s).length, o = Math.min(b, n + len) - Math.max(a, n); n += len; return { o, len }; });
  const most = Math.max(0, ...over.map((x) => x.o));
  if (!most) return [];
  const picked = over.flatMap((x, i) => (x.o === most || x.o >= .3 * x.len && x.o > 0 ? [i] : []));  // not a neighbour's stray word
  const start = (j: number) => T.slice(0, j).reduce((x, s) => x + letters(s).length, 0);
  const to = [...new Set(picked.flatMap((i) => pair[i]))].sort((x, y) => x - y);
  const loose = picked.length === 1 && over[picked[0]].o < .6 * over[picked[0]].len;
  if (loose) {
    const words = h.text.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+");
    for (const j of to) {
      const m = new RegExp(`(?<![a-z0-9])${words}(?![a-z0-9])`, "i").exec(T[j]);
      if (m) { const s = start(j) + letters(T[j].slice(0, m.index)).length; return [[s, s + letters(m[0]).length, false]]; }
    }
  }
  return to.map((j) => [start(j), start(j) + letters(T[j]).length, loose]);
}

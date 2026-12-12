import type { ReactNode } from "react";

export interface GlossaryEntry {
  term: string;
  note_en: string;
  note_zh: string;
}

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

interface Hit {
  start: number;
  end: number;
  node: (key: number) => ReactNode;
}

/** Renders text with placeholders highlighted and the first match of each glossary term tappable. */
export default function GlossaryText({
  text,
  glossary,
  onTerm,
}: {
  text: string;
  glossary: GlossaryEntry[];
  onTerm: (entry: GlossaryEntry) => void;
}) {
  const hits: Hit[] = [];
  for (const m of text.matchAll(/\[[^\]]+\]/g)) {
    const start = m.index ?? 0;
    hits.push({
      start,
      end: start + m[0].length,
      node: (key) => (
        <mark key={key} className="placeholder">
          {m[0]}
        </mark>
      ),
    });
  }
  for (const entry of glossary) {
    const m = new RegExp(`(?<![\\w])${escape(entry.term)}(?![\\w])`, "i").exec(text);
    if (!m) continue;
    const start = m.index;
    const end = start + m[0].length;
    if (hits.some((h) => start < h.end && end > h.start)) continue;
    hits.push({
      start,
      end,
      node: (key) => (
        <button key={key} type="button" className="term" onClick={() => onTerm(entry)}>
          {m[0]}
        </button>
      ),
    });
  }
  hits.sort((a, b) => a.start - b.start);
  const out: ReactNode[] = [];
  let pos = 0;
  hits.forEach((h, i) => {
    out.push(text.slice(pos, h.start), h.node(i));
    pos = h.end;
  });
  out.push(text.slice(pos));
  return <>{out}</>;
}

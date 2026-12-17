import { memo, useCallback, useRef } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";

// Models often write \( \) and \[ \]; remark-math wants $ and $$.
function normalizeMath(s: string) {
  return s
    .replace(/\\\[([\s\S]+?)\\\]/g, (_, m) => `$$${m}$$`)
    .replace(/\\\(([\s\S]+?)\\\)/g, (_, m) => `$${m}$`);
}

type Props = { text: string; onPage?: (p: number) => void };

/** Parsing Markdown and math is slow, so a text is parsed again only when it changes: the parent redraws on every
 *  key typed, with every answer of a long chat on screen. `onPage` may be a new function each time. */
export default function Markdown({ text, onPage }: Props) {
  const latest = useRef(onPage);
  latest.current = onPage;
  const openPage = useCallback((p: number) => latest.current?.(p), []);
  return <Parsed text={text} onPage={openPage} />;
}

const Parsed = memo(function Parsed({ text, onPage }: Props) {
  // turn [p.3] into clickable page links
  const withLinks = normalizeMath(text).replace(/\[p\.\s?(\d+)\]/g, (_, n) => `[p.${n}](#page-${n})`);
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          a: ({ href, children }) => {
            const m = href?.match(/^#page-(\d+)$/);
            if (m) return <a className="pref" href="#" onClick={(e) => { e.preventDefault(); onPage?.(+m[1]); }}>{children}</a>;
            return <a href={href} target="_blank" rel="noreferrer">{children}</a>;
          },
        }}
      >{withLinks}</ReactMarkdown>
    </div>
  );
});

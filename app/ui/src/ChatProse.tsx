import type { ReactNode } from "react";

/** Lightweight markdown → React for chat readability (no deps). */
export function ChatProse({ text, dense }: { text: string; dense?: boolean }) {
  const blocks = splitBlocks(text || "");
  return (
    <div className={`chat-prose ${dense ? "is-dense" : ""}`}>
      {blocks.map((b, i) => renderBlock(b, i))}
    </div>
  );
}

type Block =
  | { type: "heading"; level: number; text: string }
  | { type: "code"; lang: string; text: string }
  | { type: "list"; ordered: boolean; items: string[] }
  | { type: "table"; rows: string[][] }
  | { type: "quote"; text: string }
  | { type: "para"; text: string };

function splitBlocks(src: string): Block[] {
  const lines = src.replace(/\r\n/g, "\n").split("\n");
  const out: Block[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // fenced code
    const fence = line.match(/^```(\w*)\s*$/);
    if (fence) {
      const lang = fence[1] || "";
      i += 1;
      const body: string[] = [];
      while (i < lines.length && !lines[i].startsWith("```")) {
        body.push(lines[i]);
        i += 1;
      }
      i += 1; // closing ```
      out.push({ type: "code", lang, text: body.join("\n") });
      continue;
    }

    // heading
    const h = line.match(/^(#{1,4})\s+(.+)$/);
    if (h) {
      out.push({ type: "heading", level: h[1].length, text: h[2].trim() });
      i += 1;
      continue;
    }

    // table (contiguous | lines)
    if (line.trim().startsWith("|") && line.trim().endsWith("|")) {
      const rows: string[][] = [];
      while (
        i < lines.length &&
        lines[i].trim().startsWith("|") &&
        lines[i].trim().endsWith("|")
      ) {
        const cells = lines[i]
          .trim()
          .slice(1, -1)
          .split("|")
          .map((c) => c.trim());
        // skip markdown separator |---|
        if (!cells.every((c) => /^:?-{3,}:?$/.test(c))) {
          rows.push(cells);
        }
        i += 1;
      }
      if (rows.length) out.push({ type: "table", rows });
      continue;
    }

    // list
    if (/^\s*[-*•]\s+/.test(line) || /^\s*\d+\.\s+/.test(line)) {
      const ordered = /^\s*\d+\.\s+/.test(line);
      const items: string[] = [];
      while (
        i < lines.length &&
        (/^\s*[-*•]\s+/.test(lines[i]) || /^\s*\d+\.\s+/.test(lines[i]))
      ) {
        items.push(lines[i].replace(/^\s*([-*•]|\d+\.)\s+/, ""));
        i += 1;
      }
      out.push({ type: "list", ordered, items });
      continue;
    }

    // quote
    if (line.startsWith(">")) {
      const q: string[] = [];
      while (i < lines.length && lines[i].startsWith(">")) {
        q.push(lines[i].replace(/^>\s?/, ""));
        i += 1;
      }
      out.push({ type: "quote", text: q.join("\n") });
      continue;
    }

    // blank
    if (!line.trim()) {
      i += 1;
      continue;
    }

    // paragraph
    const para: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].startsWith("#") &&
      !lines[i].startsWith("```") &&
      !lines[i].startsWith(">") &&
      !(lines[i].trim().startsWith("|") && lines[i].trim().endsWith("|")) &&
      !/^\s*[-*•]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i])
    ) {
      para.push(lines[i]);
      i += 1;
    }
    out.push({ type: "para", text: para.join("\n") });
  }

  return out;
}

function renderInline(text: string): ReactNode[] {
  // **bold**, `code`, plain — split with regex
  const parts: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let key = 0;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) {
      parts.push(text.slice(last, m.index));
    }
    const token = m[0];
    if (token.startsWith("**")) {
      parts.push(<strong key={key++}>{token.slice(2, -2)}</strong>);
    } else {
      parts.push(
        <code key={key++} className="chat-inline-code">
          {token.slice(1, -1)}
        </code>,
      );
    }
    last = m.index + token.length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

function renderBlock(b: Block, i: number): ReactNode {
  switch (b.type) {
    case "heading": {
      const Tag = (`h${Math.min(b.level + 1, 4)}` as "h2" | "h3" | "h4");
      return (
        <Tag key={i} className={`chat-h chat-h${b.level}`}>
          {renderInline(b.text)}
        </Tag>
      );
    }
    case "code":
      return (
        <pre key={i} className="chat-code" data-lang={b.lang || undefined}>
          <code>{b.text}</code>
        </pre>
      );
    case "list":
      return b.ordered ? (
        <ol key={i} className="chat-list">
          {b.items.map((it, j) => (
            <li key={j}>{renderInline(it)}</li>
          ))}
        </ol>
      ) : (
        <ul key={i} className="chat-list">
          {b.items.map((it, j) => (
            <li key={j}>{renderInline(it)}</li>
          ))}
        </ul>
      );
    case "table":
      return (
        <div key={i} className="chat-table-wrap">
          <table className="chat-table">
            <tbody>
              {b.rows.map((row, r) => (
                <tr key={r}>
                  {row.map((cell, c) =>
                    r === 0 ? (
                      <th key={c}>{renderInline(cell)}</th>
                    ) : (
                      <td key={c}>{renderInline(cell)}</td>
                    ),
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    case "quote":
      return (
        <blockquote key={i} className="chat-quote">
          {renderInline(b.text)}
        </blockquote>
      );
    case "para":
      return (
        <p key={i} className="chat-p">
          {renderInline(b.text)}
        </p>
      );
  }
}

import katex from "katex";
import "katex/dist/katex.min.css";

/** Prose stays React text. Only KaTeX HTML is inserted, and trust stays off. */

function renderFormula(expr, displayMode) {
  try {
    return katex.renderToString(expr, {
      displayMode,
      throwOnError: false,
      trust: false,
      strict: "ignore",
    });
  } catch {
    return "";
  }
}

function Formula({ expr, display }) {
  const html = renderFormula(expr, display);
  if (!html) return <span>{expr}</span>;
  if (display) {
    return <div className="max-w-full overflow-x-auto" dangerouslySetInnerHTML={{ __html: html }} />;
  }
  return <span dangerouslySetInnerHTML={{ __html: html }} />;
}

function splitDisplay(source) {
  const parts = [];
  let text = "";
  let index = 0;
  const flush = () => {
    if (text) parts.push({ type: "text", value: text });
    text = "";
  };
  while (index < source.length) {
    if (source[index] === "\\" && source[index + 1] === "$") {
      text += "\\$";
      index += 2;
      continue;
    }
    if (source.startsWith("$$", index)) {
      const end = source.indexOf("$$", index + 2);
      if (end < 0) {
        flush();
        parts.push({ type: "raw", value: source.slice(index) });
        break;
      }
      flush();
      parts.push({ type: "math", value: source.slice(index + 2, end) });
      index = end + 2;
      continue;
    }
    text += source[index];
    index += 1;
  }
  flush();
  return parts;
}

function inlinePieces(source) {
  const parts = [];
  let text = "";
  let index = 0;
  const flush = () => {
    if (text) parts.push({ type: "text", value: text });
    text = "";
  };
  while (index < source.length) {
    if (source[index] === "\\" && source[index + 1] === "$") {
      text += "$";
      index += 2;
      continue;
    }
    if (source[index] === "$") {
      const lineEnd = source.indexOf("\n", index + 1);
      const limit = lineEnd < 0 ? source.length : lineEnd;
      let end = -1;
      for (let cursor = index + 1; cursor < limit; cursor += 1) {
        if (source[cursor] === "\\" && source[cursor + 1] === "$") {
          cursor += 1;
          continue;
        }
        if (source[cursor] === "$") {
          end = cursor;
          break;
        }
      }
      if (end < 0) {
        text += source.slice(index);
        break;
      }
      flush();
      parts.push({ type: "math", value: source.slice(index + 1, end).replaceAll("\\$", "$") });
      index = end + 1;
      continue;
    }
    text += source[index];
    index += 1;
  }
  flush();
  return parts;
}

function markup(text, key) {
  const nodes = [];
  let buf = "";
  let index = 0;
  let seq = 0;
  const flush = () => {
    if (buf) nodes.push(<span key={key + "-t" + seq}>{buf}</span>);
    buf = "";
    seq += 1;
  };
  while (index < text.length) {
    if (text.startsWith("**", index)) {
      const end = text.indexOf("**", index + 2);
      if (end > index + 1) {
        flush();
        nodes.push(<strong key={key + "-b" + seq}>{text.slice(index + 2, end)}</strong>);
        seq += 1;
        index = end + 2;
        continue;
      }
    }
    if (text[index] === "`") {
      const end = text.indexOf("`", index + 1);
      if (end > index) {
        flush();
        nodes.push(<code key={key + "-c" + seq} className="font-mono">{text.slice(index + 1, end)}</code>);
        seq += 1;
        index = end + 1;
        continue;
      }
    }
    buf += text[index];
    index += 1;
  }
  flush();
  return nodes;
}

function richInline(text, key) {
  return inlinePieces(text).map((part, index) => {
    if (part.type === "math") return <Formula key={key + "-m" + index} expr={part.value} display={false} />;
    return markup(part.value, key + "-p" + index);
  });
}

function parseBlocks(source) {
  const lines = String(source || "").replaceAll("\r\n", "\n").split("\n");
  const blocks = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }
    const heading = /^(#{2,3})\s+(.+)$/.exec(line);
    if (heading) {
      blocks.push({ type: "h", level: heading[1].length, text: heading[2] });
      index += 1;
      continue;
    }
    if (/^[-*]\s+/.test(line)) {
      const items = [];
      while (index < lines.length && /^[-*]\s+/.test(lines[index])) {
        items.push(lines[index].replace(/^[-*]\s+/, ""));
        index += 1;
      }
      blocks.push({ type: "ul", items });
      continue;
    }
    if (/^\d+\.\s+/.test(line)) {
      const items = [];
      while (index < lines.length && /^\d+\.\s+/.test(lines[index])) {
        items.push(lines[index].replace(/^\d+\.\s+/, ""));
        index += 1;
      }
      blocks.push({ type: "ol", items });
      continue;
    }
    const para = [];
    while (
      index < lines.length
      && lines[index].trim()
      && !/^(#{2,3})\s+/.test(lines[index])
      && !/^[-*]\s+/.test(lines[index])
      && !/^\d+\.\s+/.test(lines[index])
    ) {
      para.push(lines[index]);
      index += 1;
    }
    blocks.push({ type: "p", text: para.join("\n") });
  }
  return blocks;
}

function layout(source) {
  const blocks = [];
  for (const piece of splitDisplay(String(source || ""))) {
    if (piece.type === "math") blocks.push({ type: "math", value: piece.value });
    else if (piece.type === "raw") blocks.push({ type: "raw", value: piece.value });
    else blocks.push(...parseBlocks(piece.value));
  }
  return blocks;
}

function Block({ block, index }) {
  const key = "b" + index;
  if (block.type === "math") return <Formula expr={block.value} display />;
  if (block.type === "raw") return <p className="m-0 whitespace-pre-wrap">{block.value}</p>;
  if (block.type === "h") {
    const className = block.level === 2
      ? "font-headline text-headline-md text-light-on-surface m-0"
      : "font-title text-title-md text-light-on-surface m-0";
    const Tag = block.level === 2 ? "h2" : "h3";
    return <Tag className={className}>{richInline(block.text, key)}</Tag>;
  }
  if (block.type === "ul" || block.type === "ol") {
    const Tag = block.type === "ul" ? "ul" : "ol";
    const className = block.type === "ul"
      ? "list-disc pl-5 m-0 flex flex-col gap-1"
      : "list-decimal pl-5 m-0 flex flex-col gap-1";
    return (
      <Tag className={className}>
        {block.items.map((item, itemIndex) => <li key={key + itemIndex}>{richInline(item, key + itemIndex)}</li>)}
      </Tag>
    );
  }
  return <p className="m-0 whitespace-pre-wrap">{richInline(block.text, key)}</p>;
}

export function MathRichText({ text }) {
  const blocks = layout(text);
  return (
    <div className="math-rich min-w-0 max-w-full overflow-x-hidden flex flex-col gap-gutter-sm font-body text-body-md text-light-on-surface">
      {blocks.map((block, index) => <Block key={index} block={block} index={index} />)}
    </div>
  );
}

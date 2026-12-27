/** Turn stored LaTeX into readable text. No renderer and no network. */

const SYMBOLS = [
  ["\\times", "×"],
  ["\\div", "÷"],
  ["\\cdot", "·"],
  ["\\approx", "≈"],
  ["\\leq", "≤"],
  ["\\geq", "≥"],
  ["\\neq", "≠"],
  ["\\pm", "±"],
  ["\\le", "≤"],
  ["\\ge", "≥"],
  ["\\pi", "π"],
];

export function formatMathText(raw) {
  let text = String(raw ?? "");
  text = text.replace(/\$\$([\s\S]*?)\$\$/g, "$1");
  text = text.replace(/\$([^$]+)\$/g, "$1");
  text = text.replace(/\\textcircled\s*\{(\d{1,2})\}/g, (match, digits) => {
    const value = Number(digits);
    if (value >= 1 && value <= 20) return String.fromCodePoint(0x245f + value);
    return match;
  });
  text = text.replace(/\\(?:left|right)(?![A-Za-z])\s*/g, "");
  text = replaceFractions(text);
  text = unwrapTextCommands(text);
  for (const [command, glyph] of SYMBOLS) text = text.replace(new RegExp(command.replace("\\", "\\\\") + "(?![A-Za-z])", "g"), glyph);
  text = text.replace(/([\^_])\{([^{}]+)\}/g, (match, mark, body) => mark + (isAtom(body) ? body : "(" + body + ")"));
  let guard = 0;
  let previous = "";
  while (previous !== text && guard < 6) {
    previous = text;
    text = text.replace(/(^|[^A-Za-z\\])\{([^{}]+)\}/g, "$1$2");
    guard += 1;
  }
  return text.replace(/[ \t]{2,}/g, " ").replace(/[ \t]+\n/g, "\n").trim();
}

export function mathSnippet(raw, maxLen) {
  const text = formatMathText(raw);
  const limit = Math.max(0, Number(maxLen) || 0);
  if (text.length <= limit) return text;
  let end = limit;
  for (let index = 0; index < end; index += 1) {
    if (text[index] !== "\\") continue;
    let cursor = index + 1;
    while (cursor < text.length && /[a-zA-Z]/.test(text[cursor])) cursor += 1;
    if (cursor > index + 1 && cursor > end) {
      end = index;
      break;
    }
  }
  return text.slice(0, end);
}

function unwrapTextCommands(text) {
  const pattern = /\\(?:operatorname|mathrm|text)\s*\{([^{}]*)\}/g;
  let guard = 0;
  let previous = "";
  while (previous !== text && guard < 6) {
    previous = text;
    text = text.replace(pattern, "$1");
    guard += 1;
  }
  return text;
}

function isAtom(body) {
  return /^[A-Za-z0-9.]+$/.test(body.trim());
}

/** A sum over a bar must keep its brackets: (a+b)/2 is not a+b/2. A leading sign stays outside. */
function numerator(body) {
  const text = body.trim();
  return /[+\-−±]/.test(text.slice(1)) ? "(" + text + ")" : text;
}

function denominator(body) {
  const text = body.trim();
  return /^(?:\d+(?:\.\d+)?|[A-Za-z])$/.test(text) ? text : "(" + text + ")";
}

function replaceFractions(text) {
  const pattern = /(\d\s*)?\\(?:d|t)?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}(?=(\s*[A-Za-z0-9(])?)/g;
  let guard = 0;
  let previous = "";
  while (previous !== text && guard < 8) {
    previous = text;
    text = text.replace(pattern, (match, whole, top, bottom, next) => (
      (whole ? whole.trim() + " " : "") + numerator(top) + "/" + denominator(bottom) + (next ? " " : "")
    ));
    guard += 1;
  }
  return text;
}

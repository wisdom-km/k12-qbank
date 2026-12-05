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
  text = replaceFractions(text);
  text = unwrapTextCommands(text);
  for (const pair of SYMBOLS) text = text.split(pair[0]).join(pair[1]);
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

function replaceFractions(text) {
  const pattern = /\\(?:d|t)?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g;
  let guard = 0;
  let previous = "";
  while (previous !== text && guard < 8) {
    previous = text;
    text = text.replace(pattern, "$1/$2");
    guard += 1;
  }
  return text;
}

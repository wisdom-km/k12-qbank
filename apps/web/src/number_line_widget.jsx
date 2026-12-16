import { useRef, useState } from "react";
import { MathRichText } from "./math_rich_text.jsx";
import { btnOutline, btnPrimary, field } from "./ui_tone.js";

const MIN = -10;
const MAX = 10;
const STEP = 0.5;
const START = -3;
const END = 2;

export function NumberLineWidget() {
  const [a, setA] = useState(START);
  const [b, setB] = useState(END);
  const svgRef = useRef(null);
  const drag = useRef("");
  const absA = Math.abs(a);
  const absB = Math.abs(b);
  const distance = Math.abs(a - b);
  const formula = "$a=" + format(a) + "$, $b=" + format(b) + "$, $|a|=" + format(absA) + "$, $|b|=" + format(absB) + "$, $-a=" + format(-a) + "$, $|a-b|=" + format(distance) + "$";

  function move(event) {
    if (!drag.current) return;
    const value = valueFrom(event, svgRef.current);
    if (value === null) return;
    if (drag.current === "a") setA(value);
    else setB(value);
  }

  function down(event, which) {
    event.preventDefault();
    try {
      if (event.currentTarget.setPointerCapture) event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      drag.current = which;
    }
    drag.current = which;
    const value = valueFrom(event, svgRef.current);
    if (value === null) return;
    if (which === "a") setA(value);
    else setB(value);
  }

  return (
    <section id="number-line-widget" data-a={a} data-b={b} className="min-w-0 flex flex-col gap-gutter-sm p-gutter-sm">
      <div id="number-line-static" className="flex flex-col gap-gutter-xs">
        <p className="font-body text-body-md m-0">初值说明：默认点 a = -3、点 b = 2。</p>
        <p className="font-body text-body-md m-0">允许范围 [-10, 10]，步进 0.5。拖动或输入超界会夹紧在 [-10, 10]。</p>
        <p id="number-line-readout" className="font-body text-body-md m-0">
          {"点 a = " + format(a) + "，点 b = " + format(b) + "，|a| = " + format(absA) + "，|b| = " + format(absB) + "，相反数 -a = " + format(-a) + "，两点距离 |a - b| = " + format(distance)}
        </p>
        <MathRichText text={formula} />
      </div>
      <svg
        ref={svgRef}
        id="number-line-svg"
        viewBox="0 0 640 140"
        className="w-full max-w-full h-36 touch-none"
        onPointerMove={move}
        onPointerUp={() => { drag.current = ""; }}
        onPointerCancel={() => { drag.current = ""; }}
      >
        <line x1={xOf(MIN)} y1="78" x2={xOf(MAX)} y2="78" stroke="#44403c" strokeWidth="2" />
        <line id="number-line-abs-a" x1={xOf(0)} y1="70" x2={xOf(a)} y2="70" stroke="#1d4e89" strokeWidth="8" />
        <line id="number-line-abs-b" x1={xOf(0)} y1="86" x2={xOf(b)} y2="86" stroke="#b45309" strokeWidth="8" />
        <line id="number-line-distance" x1={xOf(a)} y1="58" x2={xOf(b)} y2="58" stroke="#0f766e" strokeWidth="8" />
        {[-10, -5, 0, 5, 10].map((tick) => (
          <g key={tick}>
            <line x1={xOf(tick)} y1="72" x2={xOf(tick)} y2="84" stroke="#44403c" strokeWidth="2" />
            <text x={xOf(tick)} y="108" textAnchor="middle" fontSize="14" fill="#292524">{tick}</text>
          </g>
        ))}
        <circle id="number-line-point-a" cx={xOf(a)} cy="70" r="9" fill="#1d4e89" onPointerDown={(event) => down(event, "a")} />
        <circle id="number-line-point-b" cx={xOf(b)} cy="86" r="9" fill="#b45309" onPointerDown={(event) => down(event, "b")} />
      </svg>
      <div className="flex flex-wrap gap-gutter-sm items-end min-w-0">
        <label className="font-label text-label-sm min-w-0">
          点 a
          <input id="number-line-a" className={field} type="number" min={MIN} max={MAX} step={STEP} value={a} onChange={(event) => setA(clamp(event.target.value))} />
          <input id="number-line-a-range" type="range" min={MIN} max={MAX} step={STEP} value={a} onChange={(event) => setA(clamp(event.target.value))} aria-label="点 a 滑块" />
        </label>
        <button type="button" id="number-line-a-dec" className={btnOutline} onClick={() => setA((value) => clamp(value - STEP))}>a − 0.5</button>
        <button type="button" id="number-line-a-inc" className={btnOutline} onClick={() => setA((value) => clamp(value + STEP))}>a + 0.5</button>
        <label className="font-label text-label-sm min-w-0">
          点 b
          <input id="number-line-b" className={field} type="number" min={MIN} max={MAX} step={STEP} value={b} onChange={(event) => setB(clamp(event.target.value))} />
          <input id="number-line-b-range" type="range" min={MIN} max={MAX} step={STEP} value={b} onChange={(event) => setB(clamp(event.target.value))} aria-label="点 b 滑块" />
        </label>
        <button type="button" id="number-line-b-dec" className={btnOutline} onClick={() => setB((value) => clamp(value - STEP))}>b − 0.5</button>
        <button type="button" id="number-line-b-inc" className={btnOutline} onClick={() => setB((value) => clamp(value + STEP))}>b + 0.5</button>
        <button type="button" id="number-line-reset" className={btnPrimary} onClick={() => { setA(START); setB(END); }}>复位默认</button>
      </div>
    </section>
  );
}

function format(value) {
  const rounded = Math.round(Number(value) * 10) / 10;
  if (Object.is(rounded, -0)) return "0";
  return String(rounded);
}

function clamp(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return MIN;
  const snapped = Math.round(number / STEP) * STEP;
  const fixed = Math.round(snapped * 10) / 10;
  if (fixed < MIN) return MIN;
  if (fixed > MAX) return MAX;
  return fixed;
}

function xOf(value) {
  return 40 + ((value + 10) / 20) * 560;
}

function valueFrom(event, svg) {
  if (!svg) return null;
  const box = svg.getBoundingClientRect();
  if (!box.width) return null;
  const x = ((event.clientX - box.left) / box.width) * 640;
  return clamp(((x - 40) / 560) * 20 - 10);
}

import { useId, useRef } from "react";
import { MathRichText } from "../math_rich_text.jsx";
import { num, snap } from "./maths.js";

/**
 * Shared parts of every classroom tool: the layout, the drawing area, a point to drag, a slider, and switches.
 * Sizes are in em, so a tool grows with the slide on a projector and stays small inside the lesson editor.
 */

export const INK = "#1d1d1f";
export const SOFT = "#86868b";
export const GRID = "#e3e3e8";
export const BLUE = "#0066cc";
export const ORANGE = "#b45309";
export const GREEN = "#0f766e";
export const RED = "#b42318";

const button =
  "inline-flex items-center justify-center min-h-[max(2.75rem,2em)] min-w-[max(2.75rem,2em)] px-[0.6em] rounded-[0.4em] border border-light-outline-variant bg-light-surface-container-lowest text-light-on-surface hover:bg-light-surface-container disabled:opacity-40";
const buttonOn =
  "inline-flex items-center justify-center min-h-[max(2.75rem,2em)] min-w-[max(2.75rem,2em)] px-[0.6em] rounded-[0.4em] border border-light-primary bg-light-primary text-light-on-primary";

/** `wide` puts the facts under the drawing, for tools that are one long line. */
export function Tool({ name, hint, facts, controls, wide = false, onReset, data = {}, children }) {
  return (
    <section
      aria-label={name}
      data-tool={name}
      {...data}
      className="min-w-0 flex flex-col gap-[0.5em] text-light-on-surface [&_.math-rich]:text-[1em] [&_.math-rich]:leading-normal"
    >
      <div className={wide ? "flex flex-col gap-[0.4em] min-w-0" : "flex flex-wrap gap-[0.8em] items-start min-w-0"}>
        <div className={wide ? "min-w-0 [&>svg]:max-h-[46vh]" : "min-w-0 basis-[min(18em,max(52%,20rem))] grow-[3]"}>{children}</div>
        <div className={wide ? "min-w-0 flex flex-col gap-[0.5em]" : "min-w-0 basis-[min(11em,max(38%,14rem))] grow flex flex-col gap-[0.5em]"}>
          <ul aria-live="polite" className={"list-none m-0 p-0 text-[0.85em] flex min-w-0 " + (wide ? "flex-wrap gap-x-[1.6em] gap-y-[0.2em]" : "flex-col gap-[0.25em]")}>
            {facts.filter(Boolean).map((fact) => <li key={fact} className="min-w-0"><MathRichText text={fact} /></li>)}
          </ul>
          <div className="flex flex-wrap items-center gap-[0.4em] text-[0.65em]">
            {controls}
            <button type="button" className={button} onClick={onReset}>复位</button>
          </div>
        </div>
      </div>
      <p className="m-0 text-[0.6em] text-light-on-surface-variant">{hint}</p>
    </section>
  );
}

export function Stage({ width = 640, height = 420, label, children }) {
  const ref = useRef(null);
  const clip = useId();
  const stage = {
    /** The drawing keeps its shape inside a wider box, so the empty margin has to be taken off first. */
    at(event) {
      const box = ref.current ? ref.current.getBoundingClientRect() : null;
      if (!box || !box.width || !box.height) return null;
      const scale = Math.min(box.width / width, box.height / height);
      return {
        x: (event.clientX - box.left - (box.width - width * scale) / 2) / scale,
        y: (event.clientY - box.top - (box.height - height * scale) / 2) / scale,
      };
    },
  };
  return (
    <svg ref={ref} viewBox={"0 0 " + width + " " + height} role="group" aria-label={label} className="block w-full h-auto max-h-[62vh] touch-none select-none">
      <defs><clipPath id={clip}><rect width={width} height={height} /></clipPath></defs>
      <g clipPath={"url(#" + clip + ")"}>{children(stage)}</g>
    </svg>
  );
}

/** A point the teacher drags. Arrow keys move it too, and then they do not turn the slide. */
export function Handle({ stage, x, y, color = BLUE, label, value, reach = 30, onDrag, onNudge }) {
  const held = useRef(false);
  const follow = (event) => {
    const point = held.current ? stage.at(event) : null;
    if (point) onDrag(point);
  };
  const keys = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
  return (
    <g
      tabIndex={0}
      role="slider"
      aria-label={label}
      aria-valuenow={Number.isFinite(value) ? value : undefined}
      aria-valuetext={String(value)}
      className="cursor-grab active:cursor-grabbing outline-none [&:focus-visible>.ring]:opacity-100"
      onPointerDown={(event) => {
        event.preventDefault();
        held.current = true;
        if (event.currentTarget.setPointerCapture) {
          try {
            event.currentTarget.setPointerCapture(event.pointerId);
          } catch (reason) {
            if (reason.name !== "NotFoundError") throw reason;
          }
        }
      }}
      onPointerMove={follow}
      onPointerUp={() => { held.current = false; }}
      onPointerCancel={() => { held.current = false; }}
      onKeyDown={(event) => {
        const way = keys[event.key];
        if (!way) return;
        event.preventDefault();
        event.stopPropagation();
        onNudge(way[0], way[1]);
      }}
    >
      <circle cx={x} cy={y} r={reach} fill="transparent" />
      <circle className="ring opacity-0" cx={x} cy={y} r="18" fill="none" stroke={color} strokeWidth="3" />
      <circle cx={x} cy={y} r="11" fill={color} stroke="#fff" strokeWidth="3" />
    </g>
  );
}

export function Slider({ label, value, min, max, step = 1, skipZero = false, onChange }) {
  const set = (next) => {
    let fixed = snap(next, min, max, step);
    if (skipZero && fixed === 0) fixed = value > 0 ? -step : step;
    onChange(fixed);
  };
  return (
    <div className="flex items-center gap-[0.4em] min-w-0 basis-full">
      <span className="shrink-0 min-w-[4em] tabular-nums"><i>{label}</i> = {num(value)}</span>
      <button type="button" className={button} aria-label={label + " 减 " + step} disabled={value <= min} onClick={() => set(value - step)}>−</button>
      <input type="range" aria-label={label} className="flex-1 min-w-[5em] h-[2em] accent-light-primary" min={min} max={max} step={step} value={value} onChange={(event) => set(event.target.value)} />
      <button type="button" className={button} aria-label={label + " 加 " + step} disabled={value >= max} onClick={() => set(value + step)}>+</button>
    </div>
  );
}

export function Switch({ on, children, onClick }) {
  return <button type="button" aria-pressed={on} className={on ? buttonOn : button} onClick={onClick}>{children}</button>;
}

/** One of several. `options` is [key, label] pairs. */
export function Pick({ value, options, onPick }) {
  return options.map(([key, label]) => <Switch key={key} on={value === key} onClick={() => onPick(key)}>{label}</Switch>);
}

export function Text({ x, y, size = 18, color = INK, anchor = "middle", bold = false, children }) {
  return (
    <text x={x} y={y} fontSize={size} fill={color} textAnchor={anchor} fontWeight={bold ? 600 : 400} stroke="#fff" strokeWidth="4" strokeLinejoin="round" paintOrder="stroke" className="pointer-events-none">
      {children}
    </text>
  );
}

export function Line({ from, to, color = INK, width = 3, dash = "" }) {
  return <line x1={from.x} y1={from.y} x2={to.x} y2={to.y} stroke={color} strokeWidth={width} strokeDasharray={dash} strokeLinecap="round" />;
}

export function Arrow({ from, to, color = INK, width = 3, head = 10 }) {
  const length = Math.hypot(to.x - from.x, to.y - from.y);
  if (length < 1) return null;
  const ux = (to.x - from.x) / length;
  const uy = (to.y - from.y) / length;
  const size = Math.min(head, length);
  const base = { x: to.x - ux * size, y: to.y - uy * size };
  const wing = size * 0.55;
  return (
    <g>
      <Line from={from} to={base} color={color} width={width} />
      <polygon fill={color} points={[to.x, to.y, base.x - uy * wing, base.y + ux * wing, base.x + uy * wing, base.y - ux * wing].join(" ")} />
    </g>
  );
}

/** A pie slice from `from` degrees, counter-clockwise, as seen on paper. */
export function Slice({ at, r, from, sweep, color, opacity = 0.25 }) {
  const spot = (degrees) => ({ x: at.x + r * Math.cos((degrees * Math.PI) / 180), y: at.y - r * Math.sin((degrees * Math.PI) / 180) });
  const start = spot(from);
  const end = spot(from + sweep);
  const path = ["M", at.x, at.y, "L", start.x, start.y, "A", r, r, 0, sweep > 180 ? 1 : 0, 0, end.x, end.y, "Z"].join(" ");
  return <path d={path} fill={color} fillOpacity={opacity} stroke={color} strokeWidth="2" />;
}

/* The coordinate plane every function tool draws on: 29 px to a unit, x to 11, y to 7. */
const UNIT = 29;
export const EDGE = { x: 11, y: 7.2 };
export const onPlane = (x, y) => ({ x: 320 + x * UNIT, y: 210 - y * UNIT });
export const fromPlane = (point) => ({ x: (point.x - 320) / UNIT, y: (210 - point.y) / UNIT });

export function Plane({ children }) {
  const columns = Array.from({ length: 21 }, (_, index) => index - 10);
  const rows = Array.from({ length: 15 }, (_, index) => index - 7);
  return (
    <>
      <rect width="640" height="420" fill="#fff" />
      {columns.map((x) => <Line key={"x" + x} from={onPlane(x, -EDGE.y)} to={onPlane(x, EDGE.y)} color={GRID} width={1} />)}
      {rows.map((y) => <Line key={"y" + y} from={onPlane(-EDGE.x, y)} to={onPlane(EDGE.x, y)} color={GRID} width={1} />)}
      <Arrow from={onPlane(-EDGE.x, 0)} to={onPlane(EDGE.x, 0)} width={2} />
      <Arrow from={onPlane(0, -EDGE.y)} to={onPlane(0, EDGE.y)} width={2} />
      {columns.filter((x) => x && x % 2 === 0).map((x) => <Text key={"tx" + x} x={onPlane(x, 0).x} y={onPlane(0, 0).y + 18} size={19} color="#515154">{x}</Text>)}
      {rows.filter((y) => y && y % 2 === 0).map((y) => <Text key={"ty" + y} x={onPlane(0, 0).x - 7} y={onPlane(0, y).y + 5} size={19} color="#515154" anchor="end">{y}</Text>)}
      <Text x={onPlane(0, 0).x - 9} y={onPlane(0, 0).y + 18} size={19} color="#515154">O</Text>
      <Text x={onPlane(EDGE.x, 0).x - 9} y={onPlane(0, 0).y - 12} size={17}><tspan fontStyle="italic">x</tspan></Text>
      <Text x={onPlane(0, 0).x + 16} y={16} size={17}><tspan fontStyle="italic">y</tspan></Text>
      {children}
    </>
  );
}

export function Curve({ runs, color = BLUE }) {
  return runs.map((run, index) => (
    <polyline key={index} points={run.map((point) => { const at = onPlane(point.x, point.y); return at.x.toFixed(1) + "," + at.y.toFixed(1); }).join(" ")} fill="none" stroke={color} strokeWidth="4" strokeLinejoin="round" strokeLinecap="round" />
  ));
}

import { useState } from "react";
import { clean, curve, equals, lineQuadrants, num, parabola, polynomial, quadrantOf, snap } from "./maths.js";
import { BLUE, Curve, EDGE, GREEN, Handle, Line, ORANGE, Pick, Plane, Slider, Stage, Switch, Text, Tool, fromPlane, onPlane } from "./stage.jsx";

const POINT = { x: 4, y: 3 };
const MIRROR = {
  none: null,
  x: { text: "关于 x 轴对称：横坐标不变，纵坐标变号", of: (p) => ({ x: p.x, y: -p.y }) },
  y: { text: "关于 y 轴对称：纵坐标不变，横坐标变号", of: (p) => ({ x: -p.x, y: p.y }) },
  o: { text: "关于原点对称：横、纵坐标都变号", of: (p) => ({ x: -p.x, y: -p.y }) },
};
const pair = (p) => "(" + num(p.x) + "," + num(p.y) + ")";

export function CoordinatePlane() {
  const [p, setP] = useState(POINT);
  const [mirror, setMirror] = useState("none");
  const put = (x, y) => setP({ x: snap(x, -10, 10), y: snap(y, -7, 7) });
  const rule = MIRROR[mirror];
  const twin = rule ? rule.of({ x: p.x || 0, y: p.y || 0 }) : null;
  const at = onPlane(p.x, p.y);
  return (
    <Tool
      name="平面直角坐标系"
      data={{ "data-point": p.x + "," + p.y }}
      hint="拖动点 P。初值 (4, 3)，x 从 -10 到 10，y 从 -7 到 7，每次移动 1。"
      facts={[
        "$P" + pair(p) + "$，在" + quadrantOf(p.x, p.y),
        "到 $x$ 轴的距离 $|y|=" + Math.abs(p.y) + "$",
        "到 $y$ 轴的距离 $|x|=" + Math.abs(p.x) + "$",
        "到原点的距离 $" + equals(Math.hypot(p.x, p.y)).replace(/^=/, "") + "$",
        twin ? "$P'" + pair({ x: clean(twin.x), y: clean(twin.y) }) + "$" : "",
        rule ? rule.text : "",
      ]}
      onReset={() => { setP(POINT); setMirror("none"); }}
      controls={<Pick value={mirror} onPick={setMirror} options={[["none", "只看 P"], ["x", "x 轴对称"], ["y", "y 轴对称"], ["o", "原点对称"]]} />}
    >
      <Stage label="坐标系">
        {(stage) => (
          <Plane>
            <Line from={at} to={onPlane(p.x, 0)} color={BLUE} width={2} dash="6 6" />
            <Line from={at} to={onPlane(0, p.y)} color={BLUE} width={2} dash="6 6" />
            {twin ? (
              <>
                <Line from={at} to={onPlane(twin.x, twin.y)} color={ORANGE} width={2} dash="3 7" />
                <circle cx={onPlane(twin.x, twin.y).x} cy={onPlane(twin.x, twin.y).y} r="10" fill="#fff" stroke={ORANGE} strokeWidth="4" />
                <Text x={onPlane(twin.x, twin.y).x} y={onPlane(twin.x, twin.y).y - 18} color={ORANGE} size={20} bold>P′</Text>
              </>
            ) : null}
            <Handle stage={stage} x={at.x} y={at.y} label="点 P" value={pair(p)} onDrag={(point) => { const to = fromPlane(point); put(to.x, to.y); }} onNudge={(dx, dy) => put(p.x + dx, p.y + dy)} />
            <Text x={at.x} y={at.y - 18} color={BLUE} size={20} bold>P</Text>
          </Plane>
        )}
      </Stage>
    </Tool>
  );
}

const LINEAR = { k: 1, b: 2 };

export function LinearFunction() {
  const [at, setAt] = useState(LINEAR);
  const [step, setStep] = useState(false);
  const { k, b } = at;
  const put = (key, limit) => (value) => setAt((now) => ({ ...now, [key]: snap(value, -limit, limit, 0.5) }));
  const y = (x) => k * x + b;
  const root = k ? -b / k : null;
  return (
    <Tool
      name="一次函数"
      data={{ "data-k": k, "data-b": b }}
      hint="拖动 y 轴上的点改 b，用滑块改 k。初值 k = 1、b = 2，k 从 -5 到 5，b 从 -6 到 6。"
      facts={[
        "$y=" + polynomial([[k, "x"], [b, ""]]) + "$",
        k ? "$y$ 随 $x$ 的增大而" + (k > 0 ? "增大" : "减小") : "$k=0$，不是一次函数",
        "图象" + lineQuadrants(k, b),
        "与 $y$ 轴交于 $(0," + num(b) + ")$",
        root === null ? "" : "与 $x$ 轴交点的横坐标 $x" + equals(root) + "$",
        step ? "$x$ 每增加 1，$y$ " + (k < 0 ? "减少" : "增加") + " $" + num(Math.abs(k)) + "$" : "",
      ]}
      onReset={() => { setAt(LINEAR); setStep(false); }}
      controls={
        <>
          <Slider label="k" value={k} min={-5} max={5} step={0.5} onChange={put("k", 5)} />
          <Slider label="b" value={b} min={-6} max={6} step={0.5} onChange={put("b", 6)} />
          <Switch on={step} onClick={() => setStep((now) => !now)}>看 k 的意义</Switch>
        </>
      }
    >
      <Stage label="一次函数图象">
        {(stage) => (
          <Plane>
            <Curve runs={[[{ x: -EDGE.x, y: y(-EDGE.x) }, { x: EDGE.x, y: y(EDGE.x) }]]} />
            {step ? (
              <>
                <Line from={onPlane(0, b)} to={onPlane(1, b)} color={GREEN} width={4} />
                <Line from={onPlane(1, b)} to={onPlane(1, b + k)} color={ORANGE} width={4} />
                <Text x={onPlane(1, 0).x + 10} y={onPlane(0, b + k / 2).y + 6} color={ORANGE} size={18} anchor="start" bold>{num(k)}</Text>
              </>
            ) : null}
            {root !== null && Math.abs(root) <= 10 ? <circle cx={onPlane(root, 0).x} cy={onPlane(0, 0).y} r="7" fill={GREEN} /> : null}
            <Handle stage={stage} x={onPlane(0, b).x} y={onPlane(0, b).y} color={ORANGE} label="与 y 轴的交点" value={b} onDrag={(point) => put("b", 6)(fromPlane(point).y)} onNudge={(_, dy) => put("b", 6)(b + dy / 2)} />
          </Plane>
        )}
      </Stage>
    </Tool>
  );
}

const INVERSE = { k: 6, x: 2 };

export function InverseFunction() {
  const [at, setAt] = useState(INVERSE);
  const { k } = at;
  /** The point stays inside the window, so x cannot get closer to 0 than |k| / 7. */
  const fit = (x, size) => {
    const low = Math.ceil((size / 7) * 2) / 2;
    return Math.sign(x || 1) * snap(Math.abs(x), low, 10, 0.5);
  };
  const x = at.x;
  const y = k / x;
  const p = onPlane(x, y);
  const o = onPlane(0, 0);
  const move = (next) => setAt((now) => ({ ...now, x: fit(next, Math.abs(now.k)) }));
  return (
    <Tool
      name="反比例函数"
      data={{ "data-k": k, "data-x": x }}
      hint="拖动曲线上的点，看长方形的面积变不变。初值 k = 6，k 从 -12 到 12，不能取 0。"
      facts={[
        "$y=" + (k < 0 ? "-" : "") + "\\dfrac{" + Math.abs(k) + "}{x}$",
        "图象在" + (k > 0 ? "第一、三象限" : "第二、四象限"),
        "在每个象限内，$y$ 随 $x$ 的增大而" + (k > 0 ? "减小" : "增大"),
        "$x=" + num(x) + "$ 时，$y" + equals(y) + "$",
        "长方形面积 $|x\\cdot y|=|k|=" + Math.abs(k) + "$",
      ]}
      onReset={() => setAt(INVERSE)}
      controls={<Slider label="k" value={k} min={-12} max={12} skipZero onChange={(next) => setAt((now) => ({ k: next, x: fit(now.x, Math.abs(next)) }))} />}
    >
      <Stage label="反比例函数图象">
        {(stage) => (
          <Plane>
            <rect x={Math.min(o.x, p.x)} y={Math.min(o.y, p.y)} width={Math.abs(p.x - o.x)} height={Math.abs(p.y - o.y)} fill={ORANGE} fillOpacity="0.2" stroke={ORANGE} strokeWidth="2" />
            <Curve runs={[...curve((t) => k / t, -EDGE.x, -0.05, -EDGE.y, EDGE.y), ...curve((t) => k / t, 0.05, EDGE.x, -EDGE.y, EDGE.y)]} />
            <Handle stage={stage} x={p.x} y={p.y} color={ORANGE} label="曲线上的点" value={num(x)} onDrag={(point) => move(fromPlane(point).x)} onNudge={(dx) => move(x + dx / 2)} />
          </Plane>
        )}
      </Stage>
    </Tool>
  );
}

const QUADRATIC = { a: 1, h: 1, k: -4 };

export function QuadraticFunction() {
  const [at, setAt] = useState(QUADRATIC);
  const { a, h, k } = at;
  const facts = parabola(a, h, k);
  const put = (x, y) => setAt((now) => ({ ...now, h: snap(x, -8, 8, 0.5), k: snap(y, -6, 6, 0.5) }));
  const top = onPlane(h, k);
  const square = h === 0 ? "x^2" : "(" + polynomial([[1, "x"], [-h, ""]]) + ")^2";
  return (
    <Tool
      name="二次函数"
      data={{ "data-vertex": h + "," + k, "data-a": a }}
      hint="拖动顶点平移图象，用滑块改开口。初值 a = 1、顶点 (1, -4)，a 从 -3 到 3，不能取 0。"
      facts={[
        "$y=" + polynomial([[a, square], [k, ""]]) + "$",
        "$y=" + polynomial([[facts.a, "x^2"], [facts.b, "x"], [facts.c, ""]]) + "$",
        "开口向" + (a > 0 ? "上" : "下") + "，对称轴 $x=" + num(h) + "$",
        "顶点 $(" + num(h) + "," + num(k) + ")$，有最" + (a > 0 ? "小" : "大") + "值 $" + num(k) + "$",
        "$b^2-4ac=" + num(facts.delta) + "$，与 $x$ 轴有 " + facts.roots.length + " 个交点",
      ]}
      onReset={() => setAt(QUADRATIC)}
      controls={<Slider label="a" value={a} min={-3} max={3} step={0.5} skipZero onChange={(next) => setAt((now) => ({ ...now, a: next }))} />}
    >
      <Stage label="二次函数图象">
        {(stage) => (
          <Plane>
            <Line from={onPlane(h, -EDGE.y)} to={onPlane(h, EDGE.y)} color={GREEN} width={2} dash="7 7" />
            <Curve runs={curve((x) => a * (x - h) ** 2 + k, -EDGE.x, EDGE.x, -EDGE.y, EDGE.y)} />
            {facts.roots.filter((x) => Math.abs(x) <= 10.5).map((x) => <circle key={x} cx={onPlane(x, 0).x} cy={onPlane(0, 0).y} r="7" fill={GREEN} />)}
            <Handle stage={stage} x={top.x} y={top.y} color={ORANGE} label="顶点" value={"(" + num(h) + "," + num(k) + ")"} onDrag={(point) => { const to = fromPlane(point); put(to.x, to.y); }} onNudge={(dx, dy) => put(h + dx / 2, k + dy / 2)} />
          </Plane>
        )}
      </Stage>
    </Tool>
  );
}

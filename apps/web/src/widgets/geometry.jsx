import { useState } from "react";
import { apart, cevian, circleAngles, equals, num, ratios, snap, triangle } from "./maths.js";
import { BLUE, GREEN, Handle, INK, Line, ORANGE, Pick, SOFT, Slice, Slider, Stage, Switch, Text, Tool } from "./stage.jsx";

const rad = (degrees) => (degrees * Math.PI) / 180;
const polar = (at, r, degrees) => ({ x: at.x + r * Math.cos(rad(degrees)), y: at.y - r * Math.sin(rad(degrees)) });
const bearing = (at, point) => (Math.atan2(at.y - point.y, point.x - at.x) * 180) / Math.PI;
const mid = (p, q) => ({ x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 });

/* Each angle is [which crossing, the sector it fills]. Sectors run 0 to 3, counter-clockwise from the right. */
const PAIRS = {
  same: { label: "同位角", rule: "两直线平行，同位角相等", angles: [["top", 0], ["low", 0]] },
  inner: { label: "内错角", rule: "两直线平行，内错角相等", angles: [["top", 2], ["low", 0]] },
  side: { label: "同旁内角", rule: "两直线平行，同旁内角互补", angles: [["top", 3], ["low", 0]] },
  across: { label: "对顶角", rule: "对顶角相等", angles: [["top", 0], ["top", 2]] },
};
const CENTER = { x: 320, y: 210 };

export function ParallelAngles() {
  const [tilt, setTilt] = useState(60);
  const [kind, setKind] = useState("same");
  const put = (value) => setTilt(snap(value, 30, 150));
  const shift = 80 / Math.tan(rad(tilt));
  const cross = { top: { x: 320 + shift, y: 130 }, low: { x: 320 - shift, y: 290 } };
  const reach = Math.min(250, 195 / Math.sin(rad(tilt)));
  const tip = polar(CENTER, reach, tilt);
  const pair = PAIRS[kind];
  const size = (sector) => (sector % 2 ? 180 - tilt : tilt);
  const start = (sector) => [0, tilt, 180, 180 + tilt][sector];
  const [one, two] = pair.angles.map(([, sector]) => size(sector));
  return (
    <Tool
      name="平行线与角"
      data={{ "data-tilt": tilt }}
      hint="拖动截线上端的点改变角度。初值 60°，范围 30° 到 150°。"
      facts={[
        "$a \\parallel b$，" + pair.label + "：",
        "$\\angle 1=" + one + "^\\circ,\\ \\angle 2=" + two + "^\\circ$",
        kind === "side" ? "$\\angle 1+\\angle 2=180^\\circ$" : "$\\angle 1=\\angle 2$",
        pair.rule,
      ]}
      onReset={() => { setTilt(60); setKind("same"); }}
      controls={<Pick value={kind} onPick={setKind} options={Object.entries(PAIRS).map(([key, row]) => [key, row.label])} />}
    >
      <Stage label="两条平行线和一条截线">
        {(stage) => (
          <>
            {pair.angles.map(([where, sector], index) => {
              const color = index ? ORANGE : BLUE;
              const spot = polar(cross[where], 82, start(sector) + size(sector) / 2);
              return (
                <g key={index}>
                  <Slice at={cross[where]} r={54} from={start(sector)} sweep={size(sector)} color={color} opacity={0.3} />
                  <Text x={spot.x} y={spot.y + 7} size={22} color={color} bold>{index + 1}</Text>
                </g>
              );
            })}
            <Line from={{ x: 30, y: 130 }} to={{ x: 610, y: 130 }} />
            <Line from={{ x: 30, y: 290 }} to={{ x: 610, y: 290 }} />
            <Line from={tip} to={polar(CENTER, reach, tilt + 180)} />
            <Text x={26} y={120} size={22} anchor="start"><tspan fontStyle="italic">a</tspan></Text>
            <Text x={26} y={280} size={22} anchor="start"><tspan fontStyle="italic">b</tspan></Text>
            <Handle stage={stage} x={tip.x} y={tip.y} color={GREEN} label="截线的角度" value={tilt} onDrag={(point) => { const angle = bearing(CENTER, point); put(angle < -90 ? 150 : angle); }} onNudge={(dx, dy) => put(tilt + (dy || -dx))} />
          </>
        )}
      </Stage>
    </Tool>
  );
}

const CORNERS = { A: { x: 11, y: 3 }, B: { x: 6, y: 17 }, C: { x: 26, y: 17 } };
const CELL = 20;
const px = (point) => ({ x: point.x * CELL, y: point.y * CELL });
const FROM_A = { height: "高", median: "中线", bisector: "角平分线" };

export function Triangle() {
  const [at, setAt] = useState(CORNERS);
  const [drawn, setDrawn] = useState("none");
  const facts = triangle(at.A, at.B, at.C);
  const put = (key, x, y) => setAt((now) => {
    const next = { ...now, [key]: { x: snap(x, 2, 30), y: snap(y, 2, 19) } };
    return triangle(next.A, next.B, next.C).area < 8 ? now : next;
  });
  const [A, B, C] = [px(at.A), px(at.B), px(at.C)];
  const center = { x: (A.x + B.x + C.x) / 3, y: (A.y + B.y + C.y) / 3 };
  const foot = drawn === "none" ? null : cevian(drawn, A, B, C);
  const corners = [["A", A, BLUE], ["B", B, ORANGE], ["C", C, GREEN]];
  const outward = (point, by) => {
    const far = Math.hypot(point.x - center.x, point.y - center.y);
    return { x: point.x + ((point.x - center.x) / far) * by, y: point.y + ((point.y - center.y) / far) * by };
  };
  const notes = {
    height: "$AD \\perp BC$" + (foot && (foot.part < 0 || foot.part > 1) ? "，垂足在 $BC$ 的延长线上" : ""),
    median: "$BD=DC$，两边的三角形面积相等",
    bisector: "$\\angle BAD=\\angle CAD" + equals(facts.angles[0] / 2) + "^\\circ$",
  };
  return (
    <Tool
      name="三角形"
      data={{ "data-angles": facts.angles.join(",") }}
      hint="拖动三个顶点，每次移动一小格。三个点快要共线时会停住。"
      facts={[
        "$\\angle A=" + facts.angles[0] + "^\\circ$",
        "$\\angle B=" + facts.angles[1] + "^\\circ$",
        "$\\angle C=" + facts.angles[2] + "^\\circ$",
        "$\\angle A+\\angle B+\\angle C=180^\\circ$",
        facts.byAngle + (facts.isosceles ? "，也是等腰三角形" : ""),
        foot ? notes[drawn] : "",
      ]}
      onReset={() => { setAt(CORNERS); setDrawn("none"); }}
      controls={<Pick value={drawn} onPick={setDrawn} options={[["none", "只看角"], ...Object.entries(FROM_A)]} />}
    >
      <Stage label="三角形 ABC">
        {(stage) => (
          <>
            <polygon points={[A, B, C].map((point) => point.x + "," + point.y).join(" ")} fill={BLUE} fillOpacity="0.06" stroke={INK} strokeWidth="4" strokeLinejoin="round" />
            {corners.map(([key, point, color], index) => {
              const others = corners.filter(([other]) => other !== key).map(([, other]) => bearing(point, other));
              const turn = (((others[1] - others[0]) % 360) + 360) % 360;
              return <Slice key={key} at={point} r={34} from={turn < 180 ? others[0] : others[1]} sweep={turn < 180 ? turn : 360 - turn} color={corners[index][2]} opacity={0.3} />;
            })}
            {foot ? (
              <>
                {foot.part < 0 ? <Line from={B} to={foot} color={SOFT} width={2} dash="6 6" /> : null}
                {foot.part > 1 ? <Line from={C} to={foot} color={SOFT} width={2} dash="6 6" /> : null}
                <Line from={A} to={foot} color={ORANGE} width={4} />
                <circle cx={foot.x} cy={foot.y} r="6" fill={ORANGE} />
                <Text x={foot.x} y={foot.y + 28} size={20} color={ORANGE} bold>D</Text>
              </>
            ) : null}
            {corners.map(([key, point, color]) => {
              const name = outward(point, 30);
              const cell = at[key];
              return (
                <g key={key}>
                  <Handle stage={stage} x={point.x} y={point.y} color={color} label={"顶点 " + key} value={"(" + cell.x + "," + cell.y + ")"} onDrag={(to) => put(key, to.x / CELL, to.y / CELL)} onNudge={(dx, dy) => put(key, cell.x + dx, cell.y - dy)} />
                  <Text x={name.x} y={name.y + 7} size={22} color={color} bold>{key}</Text>
                </g>
              );
            })}
          </>
        )}
      </Stage>
    </Tool>
  );
}

const LEGS = { a: 3, b: 4 };
const SIDE = 25;

export function Pythagoras() {
  const [legs, setLegs] = useState(LEGS);
  const { a, b } = legs;
  const put = (key) => (value) => setLegs((now) => ({ ...now, [key]: snap(value, 1, 6) }));
  const at = (x, y) => ({ x: 246 + x * SIDE, y: 308 - y * SIDE });
  const shape = (points, color) => <polygon points={points.map((point) => point.x + "," + point.y).join(" ")} fill={color} fillOpacity="0.18" stroke={color} strokeWidth="3" strokeLinejoin="round" />;
  const [C, B, A] = [at(0, 0), at(a, 0), at(0, b)];
  const sum = a * a + b * b;
  const middle = mid(A, at(a + b, a));
  return (
    <Tool
      name="勾股定理"
      data={{ "data-legs": a + "," + b }}
      hint="拖动 A、B 改变两条直角边。初值 a = 3、b = 4，范围 1 到 6。三个正方形的面积就是三边的平方。"
      facts={[
        "$a^2+b^2=c^2$",
        "$" + a + "^2+" + b + "^2=" + a * a + "+" + b * b + "=" + sum + "$",
        "$c=\\sqrt{" + sum + "}" + (Number.isInteger(Math.sqrt(sum)) ? "=" + Math.sqrt(sum) : equals(Math.sqrt(sum))) + "$",
      ]}
      onReset={() => setLegs(LEGS)}
      controls={
        <>
          <Slider label="a" value={a} min={1} max={6} onChange={put("a")} />
          <Slider label="b" value={b} min={1} max={6} onChange={put("b")} />
        </>
      }
    >
      <Stage height={466} label="直角三角形和三个正方形">
        {(stage) => (
          <>
            {shape([C, B, at(a, -a), at(0, -a)], BLUE)}
            {shape([C, A, at(-b, b), at(-b, 0)], ORANGE)}
            {shape([A, B, at(a + b, a), at(b, a + b)], GREEN)}
            <polygon points={[A, B, C].map((point) => point.x + "," + point.y).join(" ")} fill="#fff" stroke={INK} strokeWidth="4" strokeLinejoin="round" />
            <path d={"M" + (C.x + 12) + " " + C.y + "v-12h-12"} fill="none" stroke={INK} strokeWidth="2" />
            <Text x={at(a / 2, 0).x} y={at(0, -a / 2).y + 7} size={20} color={BLUE} bold>{a * a}</Text>
            <Text x={at(-b / 2, 0).x} y={at(0, b / 2).y + 7} size={20} color={ORANGE} bold>{b * b}</Text>
            <Text x={middle.x} y={middle.y + 7} size={20} color={GREEN} bold>{sum}</Text>
            <Handle stage={stage} reach={24} x={B.x} y={B.y} label="直角边 a" value={a} onDrag={(point) => put("a")((point.x - C.x) / SIDE)} onNudge={(dx) => put("a")(a + dx)} />
            <Handle stage={stage} reach={24} x={A.x} y={A.y} color={ORANGE} label="直角边 b" value={b} onDrag={(point) => put("b")((C.y - point.y) / SIDE)} onNudge={(_, dy) => put("b")(b + dy)} />
          </>
        )}
      </Stage>
    </Tool>
  );
}

const ROUND = { A: 210, B: 330, P: 80 };

export function CircleAngle() {
  const [at, setAt] = useState(ROUND);
  const facts = circleAngles(at.A, at.B, at.P);
  const put = (key, value) => setAt((now) => {
    const next = { ...now, [key]: ((Math.round(value) % 360) + 360) % 360 };
    return apart(next.A, next.B) < 15 || apart(next.A, next.P) < 15 || apart(next.B, next.P) < 15 ? now : next;
  });
  const spot = (degrees, r = 165) => polar(CENTER, r, degrees);
  const [A, B, P] = [spot(at.A), spot(at.B), spot(at.P)];
  const one = bearing(P, A);
  const turn = (((bearing(P, B) - one) % 360) + 360) % 360;
  return (
    <Tool
      name="圆周角与圆心角"
      data={{ "data-arc": facts.sweep }}
      hint="拖动圆上的 A、B、P。先只拖 P，看圆周角变不变。蓝色弧是两个角共同所对的弧。"
      facts={[
        "圆心角 $\\angle AOB=" + facts.sweep + "^\\circ$" + (facts.sweep > 180 ? "（优弧所对）" : ""),
        "圆周角 $\\angle APB=" + num(facts.inscribed) + "^\\circ$",
        "$\\angle APB=\\dfrac{1}{2}\\angle AOB$",
        facts.sweep === 180 ? "$AB$ 是直径，直径所对的圆周角是 $90^\\circ$" : "同弧所对的圆周角等于圆心角的一半",
      ]}
      onReset={() => setAt(ROUND)}
      controls={<Switch on={facts.sweep === 180} onClick={() => setAt({ A: 180, B: 0, P: 80 })}>让 AB 成为直径</Switch>}
    >
      <Stage label="圆 O">
        {(stage) => (
          <>
            <circle cx={CENTER.x} cy={CENTER.y} r="165" fill="#fff" stroke={INK} strokeWidth="4" />
            <polyline points={Array.from({ length: 73 }, (_, index) => spot(facts.from + (facts.sweep * index) / 72)).map((point) => point.x.toFixed(1) + "," + point.y.toFixed(1)).join(" ")} fill="none" stroke={BLUE} strokeWidth="8" />
            <Slice at={CENTER} r={38} from={facts.from} sweep={facts.sweep} color={BLUE} />
            <Slice at={P} r={48} from={turn < 180 ? one : one + turn} sweep={turn < 180 ? turn : 360 - turn} color={ORANGE} opacity={0.35} />
            <Line from={CENTER} to={A} color={BLUE} />
            <Line from={CENTER} to={B} color={BLUE} />
            <Line from={P} to={A} color={ORANGE} />
            <Line from={P} to={B} color={ORANGE} />
            <circle cx={CENTER.x} cy={CENTER.y} r="6" fill={INK} />
            <Text x={CENTER.x} y={CENTER.y - 14} size={20} bold>O</Text>
            {[["A", A, BLUE], ["B", B, BLUE], ["P", P, ORANGE]].map(([key, point, color]) => (
              <g key={key}>
                <Handle stage={stage} x={point.x} y={point.y} color={color} label={"点 " + key} value={at[key]} onDrag={(to) => put(key, bearing(CENTER, to))} onNudge={(dx, dy) => put(key, at[key] + (dy || -dx))} />
                <Text x={spot(at[key], 194).x} y={spot(at[key], 194).y + 7} size={22} color={color} bold>{key}</Text>
              </g>
            ))}
          </>
        )}
      </Stage>
    </Tool>
  );
}

export function TrigRatio() {
  const [angle, setAngle] = useState(30);
  const put = (value) => setAngle(snap(value, 10, 80));
  const A = { x: 110, y: 365 };
  const B = polar(A, 340, angle);
  const C = { x: B.x, y: A.y };
  const [sin, cos, tan] = ratios(angle);
  const above = polar(mid(A, B), 24, angle + 90);
  return (
    <Tool
      name="锐角三角函数"
      data={{ "data-angle": angle }}
      hint="拖动点 B 改变 ∠A。初值 30°，范围 10° 到 80°。斜边长度不变。"
      facts={[
        "$\\angle A=" + angle + "^\\circ$",
        "$\\sin A=\\dfrac{BC}{AB}" + sin + "$",
        "$\\cos A=\\dfrac{AC}{AB}" + cos + "$",
        "$\\tan A=\\dfrac{BC}{AC}" + tan + "$",
      ]}
      onReset={() => setAngle(30)}
      controls={
        <>
          <Slider label="∠A" value={angle} min={10} max={80} onChange={put} />
          <Pick value={angle} onPick={setAngle} options={[[30, "30°"], [45, "45°"], [60, "60°"]]} />
        </>
      }
    >
      <Stage label="直角三角形 ABC">
        {(stage) => (
          <>
            <Slice at={A} r={62} from={0} sweep={angle} color={BLUE} />
            <Line from={A} to={C} color={GREEN} width={5} />
            <Line from={C} to={B} color={ORANGE} width={5} />
            <Line from={A} to={B} width={5} />
            <path d={"M" + (C.x - 16) + " " + C.y + "v-16h16"} fill="none" stroke={INK} strokeWidth="2" />
            <Text x={(A.x + C.x) / 2} y={A.y + 32} size={20} color={GREEN} bold>邻边 AC</Text>
            <Text x={C.x + 14} y={(B.y + C.y) / 2 + 7} size={20} color={ORANGE} anchor="start" bold>对边 BC</Text>
            <Text x={above.x} y={above.y} size={20} anchor="end" bold>斜边 AB</Text>
            <Text x={A.x - 22} y={A.y + 8} size={22} bold>A</Text>
            <Text x={C.x + 18} y={C.y + 24} size={22} bold>C</Text>
            <Handle stage={stage} x={B.x} y={B.y} label="点 B" value={angle} onDrag={(point) => put(bearing(A, point))} onNudge={(dx, dy) => put(angle + (dy || -dx))} />
            <Text x={B.x + 24} y={B.y - 10} size={22} color={BLUE} bold>B</Text>
          </>
        )}
      </Stage>
    </Tool>
  );
}

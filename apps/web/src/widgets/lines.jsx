import { useState } from "react";
import { equals, num, signRule, snap, summary, wrap } from "./maths.js";
import { Arrow, BLUE, GREEN, GRID, Handle, INK, Line, ORANGE, Pick, RED, SOFT, Stage, Switch, Text, Tool } from "./stage.jsx";

const xOf = (value, min, max) => 32 + ((value - min) / (max - min)) * 576;
const valueOf = (x, min, max) => min + ((x - 32) / 576) * (max - min);

function Axis({ y, min, max, small, big }) {
  const ticks = [];
  for (let value = min; value <= max; value += small) ticks.push(value);
  return (
    <>
      <Arrow from={{ x: 8, y }} to={{ x: 634, y }} width={3} />
      {ticks.map((value) => (
        <g key={value}>
          <Line from={{ x: xOf(value, min, max), y: y - (value % big ? 5 : 9) }} to={{ x: xOf(value, min, max), y }} color={value % big ? SOFT : INK} width={2} />
          {value % big ? null : <Text x={xOf(value, min, max)} y={y + 24} size={17} bold={value === 0}>{value}</Text>}
        </g>
      ))}
    </>
  );
}

const LINE = { a: -3, b: 2 };

export function NumberLine() {
  const [at, setAt] = useState(LINE);
  const [show, setShow] = useState("abs");
  const { a, b } = at;
  const x = (value) => xOf(value, -10, 10);
  const put = (key) => (value) => setAt((now) => ({ ...now, [key]: snap(value, -10, 10, 0.5) }));
  const facts = {
    abs: ["$|a|=|" + num(a) + "|=" + num(Math.abs(a)) + "$", "$|b|=|" + num(b) + "|=" + num(Math.abs(b)) + "$"],
    opposite: ["$a=" + num(a) + "$，相反数 $-a=" + num(-a) + "$", "它们到原点的距离都是 $" + num(Math.abs(a)) + "$"],
    distance: ["$|a-b|=|" + num(a) + "-" + wrap(b) + "|=" + num(Math.abs(a - b)) + "$"],
    compare: ["$" + num(a) + (a < b ? "<" : a > b ? ">" : "=") + num(b) + "$", "数轴上右边的数总比左边的大"],
  };
  return (
    <Tool
      name="数轴与绝对值"
      wide
      data={{ "data-a": a, "data-b": b }}
      hint="拖动 a、b 两个点。初值 a = -3、b = 2，范围 -10 到 10，每次移动 0.5。"
      facts={facts[show]}
      onReset={() => { setAt(LINE); setShow("abs"); }}
      controls={<Pick value={show} onPick={setShow} options={[["abs", "绝对值"], ["opposite", "相反数"], ["distance", "两点距离"], ["compare", "比较大小"]]} />}
    >
      <Stage height={150} label="数轴">
        {(stage) => (
          <>
            <Axis y={98} min={-10} max={10} small={1} big={5} />
            {show === "abs" ? (
              <>
                <Line from={{ x: x(0), y: 82 }} to={{ x: x(a), y: 82 }} color={BLUE} width={7} />
                <Line from={{ x: x(0), y: 70 }} to={{ x: x(b), y: 70 }} color={ORANGE} width={7} />
              </>
            ) : null}
            {show === "opposite" ? (
              <>
                <Line from={{ x: x(-a), y: 82 }} to={{ x: x(a), y: 82 }} color={BLUE} width={5} dash="2 10" />
                <circle cx={x(-a)} cy="98" r="10" fill="#fff" stroke={BLUE} strokeWidth="4" />
                {a ? <Text x={x(-a)} y={58} size={22} color={BLUE}>−a</Text> : null}
              </>
            ) : null}
            {show === "distance" ? <Line from={{ x: x(a), y: 76 }} to={{ x: x(b), y: 76 }} color={GREEN} width={7} /> : null}
            {show === "opposite" ? null : (
              <>
                <Handle stage={stage} x={x(b)} y={98} color={ORANGE} label="点 b" value={b} onDrag={(point) => put("b")(valueOf(point.x, -10, 10))} onNudge={(dx) => put("b")(b + dx / 2)} />
                <Text x={x(b)} y={36} size={22} color={ORANGE} bold>b</Text>
              </>
            )}
            <Handle stage={stage} x={x(a)} y={98} label="点 a" value={a} onDrag={(point) => put("a")(valueOf(point.x, -10, 10))} onNudge={(dx) => put("a")(a + dx / 2)} />
            <Text x={x(a)} y={58} size={22} color={BLUE} bold>a</Text>
          </>
        )}
      </Stage>
    </Tool>
  );
}

const ADD = { a: 5, b: -8 };

export function NumberAdd() {
  const [at, setAt] = useState(ADD);
  const [minus, setMinus] = useState(false);
  const { a, b } = at;
  const move = minus ? -b : b;
  const total = a + move;
  const x = (value) => xOf(value, -20, 20);
  const put = (key, value) => setAt((now) => ({ ...now, [key]: snap(value, -10, 10) }));
  const putMove = (value) => put("b", minus ? -value : value);
  return (
    <Tool
      name="有理数加减"
      wide
      data={{ "data-total": total }}
      hint="拖动两个箭头的尖端。初值 a = 5、b = -8，范围都是 -10 到 10。向右是加正数，向左是加负数。"
      facts={
        minus
          ? ["$" + num(a) + "-" + wrap(b) + "=" + num(a) + "+" + wrap(-b) + "=" + num(total) + "$", "减去一个数，等于加上它的相反数"]
          : ["$" + num(a) + "+" + wrap(b) + "=" + num(total) + "$", signRule(a, b)]
      }
      onReset={() => { setAt(ADD); setMinus(false); }}
      controls={<Pick value={minus} onPick={setMinus} options={[[false, "加法"], [true, "减法"]]} />}
    >
      <Stage height={190} label="数轴上的加减">
        {(stage) => (
          <>
            <Axis y={140} min={-20} max={20} small={1} big={5} />
            <Line from={{ x: x(a), y: 40 }} to={{ x: x(a), y: 140 }} color={GRID} width={2} />
            <Line from={{ x: x(total), y: 40 }} to={{ x: x(total), y: 140 }} color={RED} width={2} dash="5 6" />
            <Arrow from={{ x: x(0), y: 96 }} to={{ x: x(a), y: 96 }} color={BLUE} width={6} head={18} />
            <Arrow from={{ x: x(a), y: 44 }} to={{ x: x(total), y: 44 }} color={ORANGE} width={6} head={18} />
            <circle cx={x(total)} cy="140" r="8" fill={RED} />
            <Handle stage={stage} reach={24} x={x(a)} y={96} label="第一个数 a" value={a} onDrag={(point) => put("a", valueOf(point.x, -20, 20))} onNudge={(dx) => put("a", a + dx)} />
            <Handle stage={stage} reach={24} x={x(total)} y={44} color={ORANGE} label="第二个数 b" value={b} onDrag={(point) => putMove(valueOf(point.x, -20, 20) - a)} onNudge={(dx) => putMove(move + dx)} />
            <Text x={(x(0) + x(a)) / 2} y={84} size={20} color={BLUE} bold>{num(a)}</Text>
            <Text x={(x(a) + x(total)) / 2} y={32} size={20} color={ORANGE} bold>{(move > 0 ? "+" : "") + num(move)}</Text>
          </>
        )}
      </Stage>
    </Tool>
  );
}

const DATA = [4, 6, 6, 9, 10];

export function DataCenter() {
  const [values, setValues] = useState(DATA);
  const [marks, setMarks] = useState(true);
  const facts = summary(values);
  const x = (value) => xOf(value, 0, 20);
  const put = (index, value) => setValues((now) => now.map((old, at) => (at === index ? snap(value, 0, 20) : old)));
  const level = values.map((value, index) => values.slice(0, index).filter((other) => other === value).length);
  return (
    <Tool
      name="平均数与中位数"
      wide
      data={{ "data-values": values.join(",") }}
      hint="拖动数据点。把一个点拖到很远，看平均数和中位数谁变得多。初值 4、6、6、9、10，范围 0 到 20。"
      facts={[
        "从小到大：$" + facts.sorted.join(",\\ ") + "$",
        "平均数 $" + equals(facts.mean).replace(/^=/, "") + "$",
        "中位数 $" + num(facts.median) + "$",
        facts.modes.length ? "众数 $" + facts.modes.join(",\\ ") + "$" : "没有重复的数，没有众数",
      ]}
      onReset={() => { setValues(DATA); setMarks(true); }}
      controls={<Switch on={marks} onClick={() => setMarks((now) => !now)}>标出平均数和中位数</Switch>}
    >
      <Stage height={240} label="五个数据">
        {(stage) => (
          <>
            <Axis y={160} min={0} max={20} small={1} big={5} />
            {marks ? (
              <>
                <Line from={{ x: x(facts.median), y: 20 }} to={{ x: x(facts.median), y: 160 }} color={ORANGE} width={3} dash="6 6" />
                <polygon points={[x(facts.mean), 192, x(facts.mean) - 13, 214, x(facts.mean) + 13, 214].join(" ")} fill={GREEN} />
                <Text x={x(facts.mean) + 20} y={213} size={18} color={GREEN} anchor="start" bold>平均数</Text>
                <Text x={x(facts.median) + 8} y={26} size={18} color={ORANGE} anchor="start" bold>中位数</Text>
              </>
            ) : null}
            {values.map((value, index) => (
              <Handle key={index} stage={stage} reach={15} x={x(value)} y={142 - level[index] * 25} label={"第 " + (index + 1) + " 个数据"} value={value} onDrag={(point) => put(index, valueOf(point.x, 0, 20))} onNudge={(dx) => put(index, value + dx)} />
            ))}
          </>
        )}
      </Stage>
    </Tool>
  );
}

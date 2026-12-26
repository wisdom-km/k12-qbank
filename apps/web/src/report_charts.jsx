/** Static SVG charts. Dimensions stay in style and attributes, never in built class names. */

const AXIS = [
  ["概念基础", "middle", "start"],
  ["运算准确", "start", "middle"],
  ["逻辑思维", "start", "middle"],
  ["解答规范", "middle", "end"],
  ["读题审题", "end", "middle"],
  ["综合应用", "end", "middle"],
];

function pointX(index, count) {
  if (count <= 1) return 360;
  return 60 + (index * 600) / (count - 1);
}

function pointY(pct) {
  const value = Math.max(0, Math.min(100, Number(pct) || 0));
  return 124 - value * 0.96;
}

function polar(index, radius) {
  const angle = ((-90 + index * 60) * Math.PI) / 180;
  return [160 + radius * Math.cos(angle), 125 + radius * Math.sin(angle)];
}

function pair(index, radius) {
  const [x, y] = polar(index, radius);
  return x.toFixed(1) + "," + y.toFixed(1);
}

export function ScoreTrend({ points, empty = "暂未录入该学科成绩，点击上方『录入阶段/学校成绩』即可生成趋势图" }) {
  if (!points.length) {
    return (
      <p className="font-body text-body-md text-light-on-surface-variant">
        {empty}
      </p>
    );
  }
  const marks = points.map((row, index) => {
    const school = row.source === "school";
    return {
      x: pointX(index, points.length),
      y: pointY(row.pct_score),
      fill: school ? "#1A7F37" : "#0066CC",
      text: school ? "#1A7F37" : "#414753",
      radius: school ? 6 : 5,
      label: String(row.title || "").slice(0, 8) + " " + Number(row.pct_score).toFixed(0),
    };
  });
  const line = marks.map((row) => row.x.toFixed(1) + "," + row.y.toFixed(1)).join(" ");
  return (
    <svg viewBox="0 0 720 175" className="w-full max-w-full h-40" role="img" aria-label="阶段测试成绩折线图">
      <line x1="40" y1="28" x2="690" y2="28" stroke="#D8D8DE" strokeDasharray="4 4" strokeWidth="1" />
      <line x1="40" y1="76" x2="690" y2="76" stroke="#D8D8DE" strokeDasharray="4 4" strokeWidth="1" />
      <line x1="40" y1="124" x2="690" y2="124" stroke="#D8D8DE" strokeDasharray="4 4" strokeWidth="1" />
      {marks.length > 1 ? (
        <polyline fill="none" stroke="#0066CC" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" points={line} />
      ) : null}
      {marks.map((row) => (
        <g key={row.x + "-" + row.y}>
          <circle cx={row.x} cy={row.y} r={row.radius} fill={row.fill} />
          <text x={row.x} y="152" textAnchor="middle" fill={row.text} fontSize="12">{row.label}</text>
        </g>
      ))}
    </svg>
  );
}

export function AbilityRadar({ dimensions }) {
  const rows = dimensions || [];
  const ready = rows.length === 6 && rows.every((row) => row.score !== null && row.score !== undefined);
  if (!ready && rows.length > 0) {
    return (
      <div className="w-full max-w-xs mx-auto flex flex-col gap-1" role="img" aria-label="学生综合能力证据">
        {rows.map((row) => {
          const missing = row.score === null || row.score === undefined;
          const samples = Number(row.sample_count) > 0 ? " 样本 " + row.sample_count : "";
          return (
            <p key={row.key || row.label} className="font-body text-body-md text-light-on-surface">
              {row.label} {missing ? "证据不足" : String(row.score)}{samples}
            </p>
          );
        })}
      </div>
    );
  }
  const rings = [78, 52, 26].map((radius) => [0, 1, 2, 3, 4, 5].map((index) => pair(index, radius)).join(" "));
  const polygon = ready ? rows.map((row, index) => pair(index, (Number(row.score) / 100) * 78)).join(" ") : "";
  return (
    <svg viewBox="0 0 320 250" className="w-full max-w-xs h-56 mx-auto" role="img" aria-label="学生综合能力六边形雷达图">
      <polygon points={rings[0]} fill="none" stroke="#D8D8DE" strokeWidth="1" />
      <polygon points={rings[1]} fill="none" stroke="#D8D8DE" strokeDasharray="3 3" strokeWidth="1" />
      <polygon points={rings[2]} fill="none" stroke="#D8D8DE" strokeDasharray="3 3" strokeWidth="1" />
      {[0, 1, 2, 3, 4, 5].map((index) => {
        const [x, y] = polar(index, 78);
        return <line key={index} x1="160" y1="125" x2={x} y2={y} stroke="#D8D8DE" strokeWidth="1" />;
      })}
      {ready ? <polygon points={polygon} fill="rgba(0, 102, 204, 0.16)" stroke="#0066CC" strokeWidth="2" /> : null}
      {ready ? rows.map((row, index) => {
        const weak = Number(row.score) < 70;
        const [x, y] = polar(index, (Number(row.score) / 100) * 78);
        const [labelX, labelY] = polar(index, 100);
        const anchor = AXIS[index][1];
        return (
          <g key={row.key}>
            <circle cx={x} cy={y} r={weak ? 4 : 3.5} fill={weak ? "#BA1A1A" : "#0066CC"} />
            <text x={labelX} y={labelY} textAnchor={anchor} fill={weak ? "#BA1A1A" : "#181C22"} fontSize="12" fontWeight="600">
              {row.label} {row.score}
            </text>
          </g>
        );
      }) : (
        <text x="160" y="125" textAnchor="middle" fill="#414753" fontSize="12">暂无完整能力分</text>
      )}
    </svg>
  );
}

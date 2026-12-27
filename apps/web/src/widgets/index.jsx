import { lazy, Suspense } from "react";

/** The keys match WIDGETS on the server. tests/test_n09_widgets.py compares the two lists. */
const from = (load, name) => lazy(() => load().then((module) => ({ default: module[name] })));
const lines = () => import("./lines.jsx");
const functions = () => import("./functions.jsx");
const geometry = () => import("./geometry.jsx");

const TOOLS = {
  number_line: ["数轴与绝对值", from(lines, "NumberLine")],
  number_add: ["有理数加减", from(lines, "NumberAdd")],
  coordinate_plane: ["平面直角坐标系", from(functions, "CoordinatePlane")],
  linear_function: ["一次函数", from(functions, "LinearFunction")],
  inverse_function: ["反比例函数", from(functions, "InverseFunction")],
  quadratic_function: ["二次函数", from(functions, "QuadraticFunction")],
  parallel_angles: ["平行线与角", from(geometry, "ParallelAngles")],
  triangle: ["三角形", from(geometry, "Triangle")],
  pythagoras: ["勾股定理", from(geometry, "Pythagoras")],
  circle_angle: ["圆周角与圆心角", from(geometry, "CircleAngle")],
  trig_ratio: ["锐角三角函数", from(geometry, "TrigRatio")],
  data_center: ["平均数与中位数", from(lines, "DataCenter")],
};

export const TOOL_LABELS = Object.entries(TOOLS).map(([key, [label]]) => ({ key, label }));

export function ClassroomTool({ name }) {
  const tool = TOOLS[name];
  if (!tool) return <p role="status" className="m-0">这个互动组件打不开，请刷新页面再试。</p>;
  const View = tool[1];
  return <Suspense fallback={<p role="status" className="m-0">正在打开</p>}><View /></Suspense>;
}

import { Link } from "react-router-dom";
import { segOff, segOn } from "./ui_tone.js";

const on = segOn + " inline-flex items-center justify-center whitespace-nowrap max-lg:flex-1 max-lg:px-gutter-sm";
const off = segOff + " inline-flex items-center justify-center whitespace-nowrap max-lg:flex-1 max-lg:px-gutter-sm";

/** One switch for every width: the class, one student, or knowledge points. */
export function AnalyticsTabs({ current, onStudent, onKnowledge }) {
  const look = (name) => ({ className: current === name ? on : off, "aria-current": current === name ? "page" : undefined });
  return (
    <nav aria-label="学情视图切换" className="flex w-full lg:w-fit p-1 rounded-lg bg-light-surface-container">
      <Link to="/analytics" {...look("class")}>班级学情</Link>
      {onStudent ? <button type="button" {...look("student")} onClick={onStudent}>学生个人视图</button> : <Link to="/students" {...look("student")}>学生个人视图</Link>}
      {onKnowledge ? <button type="button" {...look("knowledge")} onClick={onKnowledge}>知识点掌握</button> : <Link to="/analytics#knowledge-mastery" {...look("knowledge")}>知识点掌握</Link>}
    </nav>
  );
}

import { Link } from "react-router-dom";

const tabOn = "pb-gutter-xs border-b-2 border-light-primary font-title text-title-md text-light-primary whitespace-nowrap";
const tabOff = "pb-gutter-xs font-body text-body-md text-light-on-surface-variant hover:text-light-on-surface whitespace-nowrap";
const segOn = "py-1.5 rounded bg-light-surface-container-lowest text-light-primary text-center font-label text-label-md";
const segOff = "py-1.5 rounded text-light-on-surface-variant text-center font-label text-label-md";

export function AnalyticsTabs({ current, onStudent, onKnowledge }) {
  const classOn = current === "class";
  const studentOn = current === "student";
  const knowledgeOn = current === "knowledge";
  return (
    <nav aria-label="学情视图切换" className="flex items-center gap-gutter-lg">
      <Link to="/analytics" className={classOn ? tabOn : tabOff} aria-current={classOn ? "page" : undefined}>班级学情</Link>
      {onStudent ? (
        <button type="button" className={studentOn ? tabOn : tabOff} aria-current={studentOn ? "page" : undefined} onClick={onStudent}>学生个人视图</button>
      ) : (
        <Link to="/students" className={studentOn ? tabOn : tabOff} aria-current={studentOn ? "page" : undefined}>学生个人视图</Link>
      )}
      {onKnowledge ? (
        <button type="button" className={knowledgeOn ? tabOn : tabOff} aria-current={knowledgeOn ? "page" : undefined} onClick={onKnowledge}>知识点掌握</button>
      ) : (
        <Link to="/analytics#knowledge-mastery" className={knowledgeOn ? tabOn : tabOff} aria-current={knowledgeOn ? "page" : undefined}>知识点掌握</Link>
      )}
    </nav>
  );
}

export function AnalyticsSegments({ current }) {
  return (
    <div className="grid grid-cols-2 gap-gutter-xs bg-light-surface-container p-1 rounded-lg">
      <Link to="/analytics" className={current === "class" ? segOn : segOff} aria-current={current === "class" ? "page" : undefined}>班级整体视图</Link>
      <Link to="/students" className={current === "student" ? segOn : segOff} aria-current={current === "student" ? "page" : undefined}>学生个人视图</Link>
    </div>
  );
}

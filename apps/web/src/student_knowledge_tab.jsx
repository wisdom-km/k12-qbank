import { useEffect, useState } from "react";
import { MathRichText } from "./math_rich_text.jsx";
import { studentCall, subjectQuery } from "./student_portal_shared.js";
import { btnOutline, card, field } from "./ui_tone.js";

export function StudentKnowledgeTab({ subjectId }) {
  const [body, setBody] = useState(null);
  const [keyword, setKeyword] = useState("");
  const [openId, setOpenId] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    setBody(null);
    setKeyword("");
    setOpenId("");
    setError("");
    studentCall(subjectQuery(subjectId, "/api/student/knowledge"))
      .then((row) => {
        if (live && row && row.subject_id === subjectId) setBody(row);
      })
      .catch((reason) => {
        if (live) setError(reason.message || "知识学习暂时读不到");
      });
    return () => {
      live = false;
    };
  }, [subjectId]);

  const shown = body && body.subject_id === subjectId ? body : null;
  const needle = keyword.trim();
  const points = filterNames(shown ? shown.points : [], needle);
  const methods = filterNames(shown ? shown.methods : [], needle);
  const cards = filterCards(shown ? shown.cards : [], needle);

  return (
    <section className="flex flex-col gap-gutter-md min-w-0" aria-label="知识学习">
      <p className="font-body text-body-md">只读学习，不改变学籍与已授课进度。</p>
      {error ? <p className="font-body text-body-md text-light-error">{error}</p> : null}
      <label className="font-label text-label-md" htmlFor="student-knowledge-filter">
        关键字
        <input id="student-knowledge-filter" className={field + " mt-2"} value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="筛选知识点、方法或卡片" />
      </label>
      {!shown ? <p className="note">正在读取知识学习</p> : null}
      {shown ? (
        <>
          <NameList title="已核准知识点" rows={points} />
          <NameList title="已核准解题方法" rows={methods} />
          <div className="flex flex-col gap-gutter-sm min-w-0">
            <h2 className="font-title text-title-md">机构标准卡</h2>
            {cards.length === 0 ? <p className="font-body text-body-md">没有符合筛选的标准卡</p> : null}
            {cards.map((row) => (
              <article key={row.card_id} className={card}>
                <h3 className="font-title text-title-md">{row.title || "未命名卡片"}</h3>
                <button type="button" className={btnOutline} onClick={() => setOpenId((current) => (current === row.card_id ? "" : row.card_id))}>
                  {openId === row.card_id ? "收起卡片" : "展开卡片"}
                </button>
                {openId === row.card_id ? <CardBody sections={row.sections} /> : null}
              </article>
            ))}
          </div>
        </>
      ) : null}
    </section>
  );
}

function NameList({ title, rows }) {
  return (
    <div className={card}>
      <h2 className="font-title text-title-md">{title}</h2>
      {rows.length === 0 ? <p className="font-body text-body-md">没有符合筛选的条目</p> : null}
      <ul className="flex flex-col gap-1 m-0 pl-5 list-disc">
        {rows.map((row) => <li key={row.knowledge_point_id || row.method_id}>{row.display_name}</li>)}
      </ul>
    </div>
  );
}

function CardBody({ sections }) {
  const rows = Array.isArray(sections) ? sections : [];
  if (rows.length === 0) return <p className="font-body text-body-md">这张卡没有公开要点。</p>;
  return (
    <div className="flex flex-col gap-gutter-sm min-w-0">
      {rows.map((section, index) => (
        <div key={index} className="min-w-0">
          {section.heading ? <p className="font-label text-label-md text-light-on-surface-variant">{section.heading}</p> : null}
          {section.body ? <MathRichText text={String(section.body)} /> : null}
        </div>
      ))}
    </div>
  );
}

function filterNames(rows, needle) {
  const list = Array.isArray(rows) ? rows : [];
  if (!needle) return list;
  return list.filter((row) => String(row.display_name || "").includes(needle));
}

function filterCards(rows, needle) {
  const list = Array.isArray(rows) ? rows : [];
  if (!needle) return list;
  return list.filter((row) => {
    const blob = [row.title].concat((row.sections || []).flatMap((section) => [section.heading, section.body])).join("\n");
    return blob.includes(needle);
  });
}

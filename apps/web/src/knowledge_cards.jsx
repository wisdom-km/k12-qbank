import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { CARD_TYPES, knowledgeError, statusLabel, typeLabel } from "./knowledge_labels.js";
import { MathRichText } from "./math_rich_text.jsx";
import { btnDangerOutline, btnOutline, btnPrimary, card, chipOff, field, questionCard, questionCardOn } from "./ui_tone.js";

function blankSection() {
  return { heading: "", body: "" };
}

function previewText(sections) {
  return (sections || []).map((section) => {
    const heading = section.heading ? "## " + section.heading + "\n" : "";
    return heading + (section.body || "");
  }).join("\n\n");
}

function copySections(version) {
  const rows = version && Array.isArray(version.sections) ? version.sections : [];
  if (!rows.length) return [blankSection()];
  return rows.map((row) => ({ heading: row.heading || "", body: row.body || "" }));
}

export function CardDesk({ cards, role, subjectId, point, method, onChanged }) {
  const admin = role === "admin";
  const teacher = role === "teacher";
  const [cardId, setCardId] = useState("");
  const [detail, setDetail] = useState(null);
  const [historyNo, setHistoryNo] = useState(0);
  const [title, setTitle] = useState("");
  const [sections, setSections] = useState([blankSection()]);
  const [book, setBook] = useState("");
  const [page, setPage] = useState("");
  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState({ card_id: "", title: "", card_type: "concept" });
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const pointId = point ? point.point_id : "";
  const methodId = method ? method.method_id : "";

  useEffect(() => {
    setCardId("");
    setDetail(null);
    setCreating(false);
  }, [subjectId, pointId, methodId]);

  useEffect(() => {
    if (!cardId) {
      setDetail(null);
      return undefined;
    }
    let live = true;
    call("/api/knowledge/cards/" + encodeURIComponent(cardId))
      .then((body) => {
        if (!live) return;
        setDetail(body);
        setHistoryNo(0);
        const version = body && body.latest_version;
        setTitle((version && version.title) || (body.card && body.card.title) || "");
        setSections(copySections(version));
        setBook((version && version.source_book) || "");
        setPage((version && version.source_page) || "");
        setError("");
      })
      .catch((reason) => {
        if (live) setError(knowledgeError(reason));
      });
    return () => {
      live = false;
    };
  }, [cardId]);

  function shownVersion() {
    if (!detail) return null;
    if (!historyNo) return detail.latest_version;
    return (detail.versions || []).find((row) => row.version_no === historyNo) || detail.latest_version;
  }

  function openHistory(versionNo) {
    const version = (detail.versions || []).find((row) => row.version_no === versionNo) || detail.latest_version;
    setHistoryNo(versionNo);
    setTitle((version && version.title) || "");
    setSections(copySections(version));
    setBook((version && version.source_book) || "");
    setPage((version && version.source_page) || "");
    setNotice("");
    setError("");
  }

  const current = detail && detail.card;
  const version = shownVersion();
  const readOnly = Boolean(current && historyNo && historyNo !== current.latest_version_no);
  const orgCard = Boolean(current && current.scope === "org_standard");
  const ownPrivate = Boolean(current && current.scope === "teacher_private" && (admin || teacher));

  async function reloadDetail(nextId) {
    const body = await call("/api/knowledge/cards/" + encodeURIComponent(nextId));
    setDetail(body);
    setHistoryNo(0);
    const next = body.latest_version;
    setTitle((next && next.title) || body.card.title || "");
    setSections(copySections(next));
    setBook((next && next.source_book) || "");
    setPage((next && next.source_page) || "");
    onChanged();
    return body;
  }

  async function saveVersion(event) {
    event.preventDefault();
    if (!current || readOnly) return;
    setError("");
    setNotice("");
    try {
      const body = await call("/api/knowledge/cards/" + encodeURIComponent(current.card_id) + "/versions", {
        method: "POST",
        body: JSON.stringify({ title, sections, source_book: book, source_page: page, is_major_revision: false }),
      });
      if (!admin && orgCard) setNotice("已提交审核，不影响当前已发布版本");
      else setNotice("已保存为新版本");
      setDetail(body);
      setHistoryNo(0);
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function approve() {
    if (!version || !current) return;
    setError("");
    try {
      const body = await call(
        "/api/knowledge/cards/" + encodeURIComponent(current.card_id) + "/versions/" + version.version_no + "/approve",
        { method: "POST", body: "{}" },
      );
      setNotice(admin ? "已核准发布" : "已发布此版本");
      setDetail(body);
      setHistoryNo(0);
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function retire() {
    if (!current) return;
    setError("");
    try {
      await call("/api/knowledge/cards/" + encodeURIComponent(current.card_id) + "/retire", { method: "POST", body: "{}" });
      setNotice(admin ? "已停用卡片" : "已停用个人卡");
      await reloadDetail(current.card_id);
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function createCard(event) {
    event.preventDefault();
    setError("");
    const scope = admin ? "org_standard" : "teacher_private";
    try {
      const body = await call("/api/knowledge/cards", {
        method: "POST",
        body: JSON.stringify({
          card_id: draft.card_id.trim(),
          card_type: draft.card_type,
          subject_id: subjectId,
          title: draft.title.trim(),
          scope,
          point_ids: point ? [point.point_id] : [],
          method_id: method ? method.method_id : "",
          origin: "manual",
          sections: [blankSection()],
          source_book: "",
          source_page: "",
        }),
      });
      setCreating(false);
      setDraft({ card_id: "", title: "", card_type: "concept" });
      setCardId(body.card.card_id);
      setNotice(admin ? "已新建机构标准卡" : "已新建个人备课卡");
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  function updateSection(index, key, value) {
    setSections((currentRows) => currentRows.map((row, rowIndex) => (rowIndex === index ? { ...row, [key]: value } : row)));
  }

  const saveLabel = !admin && orgCard ? "提交修改建议" : "保存为新版本";

  return (
    <section className={card}>
      <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
        <h2 className="font-headline text-headline-md m-0">知识卡片</h2>
        {admin ? <button type="button" className={btnOutline} onClick={() => setCreating(true)}>新建机构标准卡</button> : null}
        {teacher ? <button type="button" className={btnOutline} onClick={() => setCreating(true)}>新建个人备课卡</button> : null}
      </div>
      {creating ? (
        <form className="flex flex-col gap-gutter-sm" onSubmit={createCard}>
          <label className="font-label text-label-md">卡片编号
            <input className={field} name="new-card-id" value={draft.card_id} onChange={(event) => setDraft({ ...draft, card_id: event.target.value })} />
          </label>
          <label className="font-label text-label-md">标题
            <input className={field} name="new-card-title" value={draft.title} onChange={(event) => setDraft({ ...draft, title: event.target.value })} />
          </label>
          <label className="font-label text-label-md">类型
            <select className={field} name="new-card-type" value={draft.card_type} onChange={(event) => setDraft({ ...draft, card_type: event.target.value })}>
              {CARD_TYPES.filter((row) => row[0]).map((row) => <option key={row[0]} value={row[0]}>{row[1]}</option>)}
            </select>
          </label>
          <button type="submit" className={btnPrimary}>{admin ? "创建机构标准卡" : "创建个人备课卡"}</button>
        </form>
      ) : null}
      <ul className="list-none p-0 m-0 flex flex-col gap-gutter-xs">
        {cards.map((row) => (
          <li key={row.card_id}>
            <button
              type="button"
              data-card-id={row.card_id}
              className={row.card_id === cardId ? questionCardOn : questionCard}
              onClick={() => setCardId(row.card_id)}
            >
              <span className="font-label text-label-lg text-left">{row.title}</span>
              <span className="font-label text-label-sm text-light-on-surface-variant text-left">
                {typeLabel(row.card_type)} · {row.scope === "teacher_private" ? "个人备课" : "机构标准"} · {statusLabel(row.status)}
              </span>
            </button>
          </li>
        ))}
        {cards.length === 0 ? <li className="font-body text-body-md text-light-on-surface-variant">还没有卡片</li> : null}
      </ul>
      {current && version ? (
        <form className="flex flex-col gap-gutter-sm" onSubmit={saveVersion}>
          <p className="font-label text-label-md m-0">
            v{version.version_no} · {statusLabel(version.review_status)}
            {version.created_at ? " · " + version.created_at : ""}
            {version.approved_by ? " · 核准 " + version.approved_by : ""}
          </p>
          <div className="flex flex-wrap gap-gutter-xs">
            {(detail.versions || []).map((row) => (
              <button key={row.version_no} type="button" className={chipOff} onClick={() => openHistory(row.version_no)}>
                v{row.version_no} {statusLabel(row.review_status)}
              </button>
            ))}
            <button type="button" className={chipOff} onClick={() => openHistory(0)}>返回当前版本</button>
          </div>
          <label className="font-label text-label-md">标题
            <input className={field} name="card-title" value={title} disabled={readOnly} onChange={(event) => setTitle(event.target.value)} />
          </label>
          {sections.map((section, index) => (
            <div key={index} className="flex flex-col gap-gutter-xs">
              <label className="font-label text-label-md">分块标题
                <input className={field} name={"section-heading-" + index} value={section.heading} disabled={readOnly} onChange={(event) => updateSection(index, "heading", event.target.value)} />
              </label>
              <label className="font-label text-label-md">分块正文
                <textarea className={field} name={"section-body-" + index} rows={5} value={section.body} disabled={readOnly} onChange={(event) => updateSection(index, "body", event.target.value)} />
              </label>
              {readOnly ? null : (
                <button type="button" className={btnOutline} onClick={() => setSections((rows) => rows.filter((_, rowIndex) => rowIndex !== index))}>删除分块</button>
              )}
            </div>
          ))}
          {readOnly ? null : <button type="button" className={btnOutline} onClick={() => setSections((rows) => rows.concat(blankSection()))}>增加分块</button>}
          <label className="font-label text-label-md">来源书目
            <input className={field} name="source-book" value={book} disabled={readOnly} onChange={(event) => setBook(event.target.value)} />
          </label>
          <label className="font-label text-label-md">页码
            <input className={field} name="source-page" value={page} disabled={readOnly} onChange={(event) => setPage(event.target.value)} />
          </label>
          <div>
            <p className="font-label text-label-md m-0">实时预览</p>
            <MathRichText text={previewText(sections)} />
          </div>
          <div className="flex flex-wrap gap-gutter-sm">
            {readOnly ? null : <button type="submit" className={btnPrimary}>{saveLabel}</button>}
            {admin ? <button type="button" className={btnOutline} onClick={approve}>核准此版本</button> : null}
            {teacher && ownPrivate ? <button type="button" className={btnOutline} onClick={approve}>发布此版本</button> : null}
            {admin ? <button type="button" className={btnDangerOutline} onClick={retire}>停用卡片</button> : null}
            {teacher && ownPrivate ? <button type="button" className={btnDangerOutline} onClick={retire}>停用个人卡</button> : null}
          </div>
        </form>
      ) : null}
      {notice ? <p className="font-body text-body-md m-0" role="status">{notice}</p> : null}
      {error ? <p className="font-body text-body-md text-light-error m-0" role="alert">{error}</p> : null}
    </section>
  );
}

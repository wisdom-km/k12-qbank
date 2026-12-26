import { useEffect, useMemo, useState } from "react";
import { call } from "./auth.js";
import { loadEnabledSubjects } from "./academic_subjects.js";
import { CardDesk } from "./knowledge_cards.jsx";
import { KnowledgeReviewWorkbench } from "./knowledge_review_workbench.jsx";
import { CARD_SCOPES, CARD_TYPES, filterForest, forest, knowledgeError, nodeTypeLabel, statusLabel } from "./knowledge_labels.js";
import { MethodPanel } from "./knowledge_method_panel.jsx";
import { NodePanel } from "./knowledge_node_panel.jsx";
import { KnowledgePackDesk } from "./knowledge_pack_desk.jsx";
import { PointPanel } from "./knowledge_point_panel.jsx";
import { btnOutline, btnPrimary, field, navOff, navOn, segOff, segOn } from "./ui_tone.js";

export function KnowledgeStudio({ role, showPack = false, csrfToken = "", embedded = false }) {
  const admin = role === "admin";
  const [subjects, setSubjects] = useState([]);
  const [subjectId, setSubjectId] = useState("math");
  const [query, setQuery] = useState("");
  const [view, setView] = useState("graph");
  const [points, setPoints] = useState([]);
  const [nodes, setNodes] = useState([]);
  const [methods, setMethods] = useState([]);
  const [cards, setCards] = useState([]);
  const [cardType, setCardType] = useState("");
  const [cardScope, setCardScope] = useState("");
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const [methodDraft, setMethodDraft] = useState(null);
  const [pointDraft, setPointDraft] = useState(null);
  const [nodeDraft, setNodeDraft] = useState(null);
  const [desk, setDesk] = useState("maintain");
  const [queue, setQueue] = useState([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let live = true;
    loadEnabledSubjects()
      .then((rows) => {
        if (!live) return;
        const list = rows && rows.length ? rows : [{ id: "math", label: "数学" }];
        setSubjects(list);
        setSubjectId((current) => (list.some((row) => row.id === current) ? current : list[0].id));
      })
      .catch(() => {
        if (live) setSubjects([{ id: "math", label: "数学" }]);
      });
    return () => {
      live = false;
    };
  }, []);

  const selectedKind = selected ? selected.kind : "";
  const selectedId = selected ? selected.id : "";
  const point = selectedKind === "point" ? points.find((row) => row.point_id === selectedId) || null : null;
  const node = selectedKind === "node" ? nodes.find((row) => row.node_id === selectedId) || null : null;
  const method = selectedKind === "method" ? methods.find((row) => row.method_id === selectedId) || null : null;

  useEffect(() => {
    if (!subjectId) return undefined;
    let live = true;
    const cardQuery = new URLSearchParams();
    cardQuery.set("subject_id", subjectId);
    if (cardType) cardQuery.set("card_type", cardType);
    if (cardScope) cardQuery.set("scope", cardScope);
    if (selectedKind === "point" && selectedId) cardQuery.set("point_id", selectedId);
    if (selectedKind === "method" && selectedId) cardQuery.set("method_id", selectedId);
    Promise.all([
      call("/api/knowledge/points?subject_id=" + encodeURIComponent(subjectId)),
      call("/api/knowledge/methods?subject_id=" + encodeURIComponent(subjectId)),
      call("/api/knowledge/textbook/tree?subject_id=" + encodeURIComponent(subjectId)),
      call("/api/knowledge/cards?" + cardQuery.toString()),
    ])
      .then(([pointBody, methodBody, treeBody, cardBody]) => {
        if (!live) return;
        setPoints(pointBody.points || []);
        setMethods(methodBody.methods || []);
        setNodes(treeBody.nodes || []);
        setCards(cardBody.cards || []);
        setLoaded(true);
        setError("");
      })
      .catch((reason) => {
        if (live) setError(knowledgeError(reason));
      });
    return () => {
      live = false;
    };
  }, [subjectId, cardType, cardScope, selectedKind, selectedId, tick]);

  useEffect(() => {
    if (!admin || !subjectId) return undefined;
    let live = true;
    call("/api/knowledge/review-queue?subject_id=" + encodeURIComponent(subjectId))
      .then((body) => {
        if (live) setQueue(body.items || []);
      })
      .catch((reason) => {
        if (live) setError(knowledgeError(reason));
      });
    return () => {
      live = false;
    };
  }, [admin, subjectId, tick]);

  const pointTree = useMemo(
    () => filterForest(forest(points, "point_id", "parent_id"), query, (row) => [row.name, row.chapter_name, row.point_id].join(" ")),
    [points, query],
  );
  const nodeTree = useMemo(
    () => filterForest(forest(nodes, "node_id", "parent_id"), query, (row) => [row.title, row.node_id].join(" ")),
    [nodes, query],
  );
  const visibleMethods = methods.filter((row) => {
    const needle = query.trim().toLowerCase();
    if (!needle) return true;
    return String(row.display_name || "").toLowerCase().includes(needle);
  });

  function changed() {
    setTick((value) => value + 1);
  }

  async function createPoint(event) {
    event.preventDefault();
    setError("");
    try {
      await call("/api/knowledge/points", {
        method: "POST",
        body: JSON.stringify({
          point_id: pointDraft.id.trim(),
          subject_id: subjectId,
          name: pointDraft.name.trim(),
          grade_band: "junior",
          parent_id: point ? point.point_id : "",
          prerequisite_ids: [],
          chapter_name: point ? point.chapter_name || "" : "",
        }),
      });
      setPointDraft(null);
      changed();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function createNode(event) {
    event.preventDefault();
    setError("");
    try {
      await call("/api/knowledge/textbook/nodes", {
        method: "POST",
        body: JSON.stringify({
          node_id: nodeDraft.id.trim(),
          subject_id: subjectId,
          edition: node ? node.edition || "" : "",
          volume: node ? node.volume || "" : "",
          parent_id: node ? node.node_id : "",
          node_type: nodeDraft.node_type,
          title: nodeDraft.title.trim(),
          sort_order: Number(nodeDraft.sort_order) || 0,
          status: "approved",
        }),
      });
      setNodeDraft(null);
      changed();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function createMethod(event) {
    event.preventDefault();
    setError("");
    try {
      await call("/api/knowledge/methods", {
        method: "POST",
        body: JSON.stringify({
          method_id: methodDraft.id.trim(),
          subject_id: subjectId,
          display_name: methodDraft.name.trim(),
        }),
      });
      setMethodDraft(null);
      changed();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  const shell = embedded
    ? "min-w-0 max-w-full overflow-x-hidden flex flex-col gap-gutter-md"
    : "min-w-0 max-w-full overflow-x-hidden p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-md";

  return (
    <div className={shell} data-knowledge-studio={role || "signed-in"}>
      {embedded ? null : <h1 className="font-headline text-headline-lg m-0">知识库</h1>}
      <div className="flex flex-col gap-gutter-sm min-w-0">
        <div className="flex flex-wrap gap-gutter-sm items-end">
          <label className="font-label text-label-md min-w-0">学科
            <select className={field + " !w-28"} name="knowledge-subject" value={subjectId} onChange={(event) => { setSubjectId(event.target.value); setSelected(null); }}>
              {subjects.map((row) => <option key={row.id} value={row.id}>{row.label}</option>)}
            </select>
          </label>
          <label className="font-label text-label-md min-w-0 flex-1">检索
            <input className={field} name="knowledge-query" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="知识点、章节或课时" />
          </label>
        </div>
        <p className="font-body text-body-md text-light-on-surface-variant m-0">
          {admin ? "这里改的是全机构共用的标准库。" : "标准库由管理员维护，您可以加自己的备课卡。"}
        </p>
        {admin ? (
          <div className="flex flex-wrap gap-gutter-xs" role="group" aria-label="知识库工作台">
            <button type="button" className={desk === "maintain" ? segOn : segOff} onClick={() => setDesk("maintain")}>标准库维护</button>
            <button type="button" className={desk === "review" ? segOn : segOff} onClick={() => setDesk("review")} data-review-entry="1">
              待核验草稿箱 ({queue.length})
            </button>
          </div>
        ) : null}
      </div>
      {error ? <p className="font-body text-body-md text-light-error m-0" role="alert">{error}</p> : null}
      {loaded && !error && points.length + nodes.length + methods.length === 0 ? (
        <section className="rounded-lg border border-light-outline-variant bg-light-surface-container-lowest p-gutter-lg flex flex-col gap-gutter-xs" aria-label="知识库还是空的">
          <h2 className="font-title text-title-lg m-0">这个学科还没有知识点</h2>
          <p className="font-body text-body-md text-light-on-surface-variant m-0">{admin ? "先在下面导入知识包，一次带进知识点、教材目录和标准卡。也可以逐个新增。" : "请管理员在「知识库与知识包」里导入。题目标上知识点以后，错题和学情才能按知识点统计。"}</p>
        </section>
      ) : null}
      {admin && desk === "review" ? (
        <KnowledgeReviewWorkbench subjectId={subjectId} items={queue} points={points} methods={methods} onChanged={changed} />
      ) : null}
      {admin && desk === "review" ? null : (
      <div className="grid grid-cols-1 xl:grid-cols-[320px_minmax(0,1fr)] gap-gutter-md min-w-0">
        <aside className="min-w-0 flex flex-col gap-gutter-md">
          <div className="flex flex-wrap gap-gutter-xs">
            <button type="button" className={view === "graph" ? segOn : segOff} onClick={() => setView("graph")}>学科知识图谱</button>
            <button type="button" className={view === "textbook" ? segOn : segOff} onClick={() => setView("textbook")}>教材目录树</button>
          </div>
          {view === "graph" ? (
            <div className="flex flex-col gap-gutter-xs min-w-0">
              <PointNodes nodes={pointTree} depth={0} selected={point && point.point_id} onSelect={(id) => setSelected({ kind: "point", id })} />
              {pointTree.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant m-0">还没有知识点</p> : null}
              {admin && pointDraft ? (
                <form className="flex flex-col gap-gutter-xs" onSubmit={createPoint}>
                  <input className={field} name="new-point-id" value={pointDraft.id} placeholder="知识点编号" onChange={(event) => setPointDraft({ ...pointDraft, id: event.target.value })} />
                  <input className={field} name="new-point-name" value={pointDraft.name} placeholder="知识点名称" onChange={(event) => setPointDraft({ ...pointDraft, name: event.target.value })} />
                  <button type="submit" className={btnPrimary}>创建知识点</button>
                </form>
              ) : null}
              {admin && !pointDraft ? (
                <button type="button" className={btnOutline} onClick={() => setPointDraft({ id: "", name: "" })}>+ 新增知识点</button>
              ) : null}
            </div>
          ) : (
            <div className="flex flex-col gap-gutter-xs min-w-0">
              <NodeNodes nodes={nodeTree} depth={0} selected={node && node.node_id} onSelect={(id) => setSelected({ kind: "node", id })} />
              {nodeTree.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant m-0">还没有教材目录</p> : null}
              {admin && nodeDraft ? (
                <form className="flex flex-col gap-gutter-xs" onSubmit={createNode}>
                  <input className={field} name="new-node-id" value={nodeDraft.id} placeholder="节点编号" onChange={(event) => setNodeDraft({ ...nodeDraft, id: event.target.value })} />
                  <input className={field} name="new-node-title" value={nodeDraft.title} placeholder="节点标题" onChange={(event) => setNodeDraft({ ...nodeDraft, title: event.target.value })} />
                  <button type="submit" className={btnPrimary}>创建目录节点</button>
                </form>
              ) : null}
              {admin && !nodeDraft ? (
                <button type="button" className={btnOutline} onClick={() => setNodeDraft({ id: "", title: "", node_type: "lesson", sort_order: "0" })}>+ 新增目录节点</button>
              ) : null}
            </div>
          )}
          <div className="flex flex-col gap-gutter-xs min-w-0">
            <h2 className="font-title text-title-md m-0">解题方法</h2>
            {visibleMethods.length === 0 ? <p className="font-body text-body-md text-light-on-surface-variant m-0">还没有解题方法</p> : null}
            {visibleMethods.map((row) => (
              <button
                key={row.method_id}
                type="button"
                data-method-id={row.method_id}
                className={method && method.method_id === row.method_id ? navOn : navOff}
                onClick={() => setSelected({ kind: "method", id: row.method_id })}
              >
                <span className="min-w-0 text-left">
                  <span className="block truncate">{row.display_name}</span>
                  <span className="block font-label text-label-sm">{statusLabel(row.status)}</span>
                </span>
              </button>
            ))}
            {admin && methodDraft ? (
              <form className="flex flex-col gap-gutter-xs" onSubmit={createMethod}>
                <input className={field} name="new-method-id" value={methodDraft.id} placeholder="方法编号" onChange={(event) => setMethodDraft({ ...methodDraft, id: event.target.value })} />
                <input className={field} name="new-method-name" value={methodDraft.name} placeholder="方法名称" onChange={(event) => setMethodDraft({ ...methodDraft, name: event.target.value })} />
                <button type="submit" className={btnPrimary}>保存解题方法</button>
              </form>
            ) : null}
            {admin && !methodDraft ? (
              <button type="button" className={btnOutline} onClick={() => setMethodDraft({ id: "", name: "" })}>+ 新增解题方法</button>
            ) : null}
          </div>
        </aside>
        <div className="min-w-0 flex flex-col gap-gutter-md">
          {point ? <PointPanel point={point} points={points} subjectId={subjectId} admin={admin} onChanged={changed} /> : null}
          {node ? <NodePanel node={node} nodes={nodes} points={points} subjectId={subjectId} admin={admin} onChanged={changed} /> : null}
          {method ? <MethodPanel method={method} subjectId={subjectId} admin={admin} onChanged={changed} /> : null}
          <div className="flex flex-wrap gap-gutter-sm">
            <label className="font-label text-label-md">卡片类型
              <select className={field + " !w-36"} name="card-type" value={cardType} onChange={(event) => setCardType(event.target.value)}>
                {CARD_TYPES.map((row) => <option key={row[0] || "all"} value={row[0]}>{row[1]}</option>)}
              </select>
            </label>
            <label className="font-label text-label-md">作用域
              <select className={field + " !w-36"} name="card-scope" value={cardScope} onChange={(event) => setCardScope(event.target.value)}>
                {CARD_SCOPES.map((row) => <option key={row[0] || "all-scope"} value={row[0]}>{row[1]}</option>)}
              </select>
            </label>
          </div>
          <CardDesk cards={cards} role={role} subjectId={subjectId} point={point} method={method} onChanged={changed} />
          {showPack && admin ? <KnowledgePackDesk subjectId={subjectId} csrfToken={csrfToken} onImported={changed} /> : null}
        </div>
      </div>
      )}
    </div>
  );
}

function PointNodes({ nodes, depth, selected, onSelect }) {
  return nodes.map((node) => (
    <div key={node.row.point_id} className="min-w-0">
      <button
        type="button"
        data-point-id={node.row.point_id}
        className={selected === node.row.point_id ? navOn : navOff}
        style={{ paddingLeft: 8 + depth * 12 }}
        onClick={() => onSelect(node.row.point_id)}
      >
        <span className="min-w-0 text-left">
          <span className="block truncate">{node.row.name}</span>
          <span className="block font-label text-label-sm">
            {[node.row.chapter_name, statusLabel(node.row.status)].filter(Boolean).join(" · ")}
            {node.row.merged_into_id ? " · 合并去向 " + node.row.merged_into_id : ""}
          </span>
          {node.row.prerequisite_ids && node.row.prerequisite_ids.length ? (
            <span className="block font-label text-label-sm">先修 {node.row.prerequisite_ids.join("、")}</span>
          ) : null}
        </span>
      </button>
      {node.children.length ? <PointNodes nodes={node.children} depth={depth + 1} selected={selected} onSelect={onSelect} /> : null}
    </div>
  ));
}

function NodeNodes({ nodes, depth, selected, onSelect }) {
  return nodes.map((node) => (
    <div key={node.row.node_id} className="min-w-0">
      <button
        type="button"
        data-node-id={node.row.node_id}
        className={selected === node.row.node_id ? navOn : navOff}
        style={{ paddingLeft: 8 + depth * 12 }}
        onClick={() => onSelect(node.row.node_id)}
      >
        <span className="min-w-0 text-left">
          <span className="block truncate">{node.row.title}</span>
          <span className="block font-label text-label-sm">
            {nodeTypeLabel(node.row.node_type)}
            {node.row.node_type === "lesson" ? " · 知识点 " + ((node.row.point_ids || []).length) : ""}
          </span>
        </span>
      </button>
      {node.children.length ? <NodeNodes nodes={node.children} depth={depth + 1} selected={selected} onSelect={onSelect} /> : null}
    </div>
  ));
}

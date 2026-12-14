import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { NODE_TYPES, knowledgeError, nodeTypeLabel, statusLabel } from "./knowledge_labels.js";
import { btnDangerOutline, btnOutline, btnPrimary, card, field } from "./ui_tone.js";

export function NodePanel({ node, nodes, points, subjectId, admin, onChanged }) {
  const [title, setTitle] = useState(node.title || "");
  const [nodeType, setNodeType] = useState(node.node_type || "lesson");
  const [parentId, setParentId] = useState(node.parent_id || "");
  const [edition, setEdition] = useState(node.edition || "");
  const [volume, setVolume] = useState(node.volume || "");
  const [sortOrder, setSortOrder] = useState(String(node.sort_order || 0));
  const [linked, setLinked] = useState(node.point_ids || []);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    setTitle(node.title || "");
    setNodeType(node.node_type || "lesson");
    setParentId(node.parent_id || "");
    setEdition(node.edition || "");
    setVolume(node.volume || "");
    setSortOrder(String(node.sort_order || 0));
    setLinked(node.point_ids || []);
    setError("");
    setNotice("");
  }, [node]);

  function bodyOf(next) {
    return {
      node_id: next.node_id,
      subject_id: subjectId,
      edition: next.edition,
      volume: next.volume,
      parent_id: next.parent_id,
      node_type: next.node_type,
      title: next.title,
      sort_order: Number(next.sort_order) || 0,
      status: next.status || "approved",
    };
  }

  async function save(event) {
    event.preventDefault();
    setError("");
    try {
      await call("/api/knowledge/textbook/nodes/" + encodeURIComponent(node.node_id), {
        method: "PUT",
        body: JSON.stringify(bodyOf({
          node_id: node.node_id,
          edition,
          volume,
          parent_id: parentId,
          node_type: nodeType,
          title,
          sort_order: sortOrder,
          status: node.status,
        })),
      });
      setNotice("已保存目录节点");
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function savePoints() {
    setError("");
    try {
      await call("/api/knowledge/textbook/nodes/" + encodeURIComponent(node.node_id) + "/points", {
        method: "PUT",
        body: JSON.stringify({ point_ids: linked }),
      });
      setNotice("已更新课时知识点");
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function remove() {
    setError("");
    try {
      await call("/api/knowledge/textbook/nodes/" + encodeURIComponent(node.node_id), { method: "DELETE" });
      setNotice("已删除目录节点");
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  function togglePoint(pointId) {
    setLinked((current) => (current.includes(pointId) ? current.filter((item) => item !== pointId) : current.concat(pointId)));
  }

  const parents = nodes.filter((row) => row.node_id !== node.node_id);

  return (
    <section className={card}>
      <h2 className="font-headline text-headline-md m-0">{node.title}</h2>
      <p className="font-label text-label-md text-light-on-surface-variant m-0">
        {nodeTypeLabel(node.node_type)} · {statusLabel(node.status)} · 排序 {node.sort_order || 0}
      </p>
      <p className="font-body text-body-md m-0">{[node.edition, node.volume].filter(Boolean).join(" · ") || "未填写版本册次"}</p>
      {node.node_type === "lesson" ? <p className="font-body text-body-md m-0">已挂知识点 {linked.length}</p> : null}
      {admin ? (
        <form className="flex flex-col gap-gutter-sm" onSubmit={save}>
          <label className="font-label text-label-md">标题
            <input className={field} name="node-title" value={title} onChange={(event) => setTitle(event.target.value)} />
          </label>
          <label className="font-label text-label-md">节点类型
            <select className={field} name="node-type" value={nodeType} onChange={(event) => setNodeType(event.target.value)}>
              {NODE_TYPES.map((row) => <option key={row[0]} value={row[0]}>{row[1]}</option>)}
            </select>
          </label>
          <label className="font-label text-label-md">父节点
            <select className={field} name="node-parent" value={parentId} onChange={(event) => setParentId(event.target.value)}>
              <option value="">无</option>
              {parents.map((row) => <option key={row.node_id} value={row.node_id}>{row.title}</option>)}
            </select>
          </label>
          <label className="font-label text-label-md">版本
            <input className={field} name="node-edition" value={edition} onChange={(event) => setEdition(event.target.value)} />
          </label>
          <label className="font-label text-label-md">册次
            <input className={field} name="node-volume" value={volume} onChange={(event) => setVolume(event.target.value)} />
          </label>
          <label className="font-label text-label-md">排序
            <input className={field} name="node-sort" value={sortOrder} onChange={(event) => setSortOrder(event.target.value)} />
          </label>
          <div className="flex flex-wrap gap-gutter-sm">
            <button type="submit" className={btnPrimary}>保存节点</button>
            <button type="button" className={btnDangerOutline} onClick={remove}>删除节点</button>
          </div>
          <fieldset className="border-0 p-0 m-0 flex flex-col gap-gutter-xs">
            <legend className="font-label text-label-md">绑定知识点</legend>
            {points.map((row) => (
              <label key={row.point_id} className="inline-flex items-center gap-gutter-xs font-body text-body-md">
                <input
                  type="checkbox"
                  name="node-point"
                  value={row.point_id}
                  checked={linked.includes(row.point_id)}
                  onChange={() => togglePoint(row.point_id)}
                />
                {row.name}
              </label>
            ))}
            <button type="button" className={btnOutline} onClick={savePoints}>保存课时知识点</button>
          </fieldset>
        </form>
      ) : (
        <ul className="list-none p-0 m-0">
          {linked.map((pointId) => {
            const found = points.find((row) => row.point_id === pointId);
            return <li key={pointId} className="font-body text-body-md">{found ? found.name : pointId}</li>;
          })}
        </ul>
      )}
      {notice ? <p className="font-body text-body-md m-0" role="status">{notice}</p> : null}
      {error ? <p className="font-body text-body-md text-light-error m-0" role="alert">{error}</p> : null}
    </section>
  );
}

import { useEffect, useState } from "react";
import { call } from "./auth.js";
import { knowledgeError, statusLabel } from "./knowledge_labels.js";
import { btnDangerOutline, btnOutline, btnPrimary, card, field } from "./ui_tone.js";

export function MethodPanel({ method, subjectId, admin, onChanged }) {
  const [name, setName] = useState(method.display_name || "");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    setName(method.display_name || "");
    setError("");
    setNotice("");
  }, [method]);

  if (!admin) {
    return (
      <section className={card}>
        <h2 className="font-headline text-headline-md m-0">{method.display_name}</h2>
        <p className="font-label text-label-md text-light-on-surface-variant m-0">{statusLabel(method.status)}</p>
      </section>
    );
  }

  async function save(event) {
    event.preventDefault();
    setError("");
    try {
      await call("/api/knowledge/methods/" + encodeURIComponent(method.method_id), {
        method: "PUT",
        body: JSON.stringify({ method_id: method.method_id, subject_id: subjectId, display_name: name }),
      });
      setNotice("已保存解题方法");
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function retire() {
    setError("");
    try {
      await call("/api/knowledge/methods/" + encodeURIComponent(method.method_id) + "/retire", { method: "POST", body: "{}" });
      setNotice("已停用解题方法");
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  async function remove() {
    setError("");
    try {
      await call("/api/knowledge/methods/" + encodeURIComponent(method.method_id), { method: "DELETE" });
      setNotice("已删除解题方法");
      onChanged();
    } catch (reason) {
      setError(knowledgeError(reason));
    }
  }

  return (
    <section className={card}>
      <h2 className="font-headline text-headline-md m-0">{method.display_name}</h2>
      <p className="font-label text-label-md text-light-on-surface-variant m-0">{statusLabel(method.status)} · 版本 {method.current_version || 1}</p>
      <form className="flex flex-col gap-gutter-sm" onSubmit={save}>
        <label className="font-label text-label-md">方法名称
          <input className={field} name="method-name" value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <div className="flex flex-wrap gap-gutter-sm">
          <button type="submit" className={btnPrimary}>保存方法</button>
          <button type="button" className={btnOutline} onClick={retire}>停用方法</button>
          <button type="button" className={btnDangerOutline} onClick={remove}>删除方法</button>
        </div>
      </form>
      {notice ? <p className="font-body text-body-md m-0" role="status">{notice}</p> : null}
      {error ? <p className="font-body text-body-md text-light-error m-0" role="alert">{error}</p> : null}
    </section>
  );
}

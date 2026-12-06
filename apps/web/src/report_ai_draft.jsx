import { useState } from "react";
import IconRobot from "@tabler/icons-react/dist/esm/icons/IconRobot.mjs";
import { call } from "./auth.js";
import { btnOutline } from "./ui_tone.js";

export function AiDraftButton({ studentId, subjectId, scope, termKey, onDraft, className = btnOutline }) {
  const [busy, setBusy] = useState(false);
  const [guide, setGuide] = useState("");

  async function generate() {
    setBusy(true);
    setGuide("");
    try {
      const body = await call("/api/practice/students/" + studentId + "/report/ai-draft", {
        method: "POST",
        body: JSON.stringify({
          subject_id: subjectId,
          scope,
          term_key: scope === "term" ? termKey : "",
        }),
      });
      onDraft(body || {});
    } catch (reason) {
      const message = reason && reason.message ? reason.message : "生成失败";
      setGuide(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" className={className} onClick={generate} disabled={busy} aria-busy={busy}>
        <IconRobot className="icon" stroke={1.75} aria-hidden="true" />
        {busy ? "正在生成草稿" : "AI 生成评语草稿"}
      </button>
      {guide ? (
        <p role="alert" className="w-full font-body text-body-md text-light-on-surface bg-light-primary-container/40 border border-light-outline-variant rounded p-gutter-sm">
          {guide}
        </p>
      ) : null}
    </>
  );
}

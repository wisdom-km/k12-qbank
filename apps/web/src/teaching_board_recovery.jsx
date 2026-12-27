import { useEffect, useState } from "react";
import { btnOutline } from "./ui_tone.js";

const PANEL = "bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md min-w-0 flex flex-col gap-gutter-sm";
const KEPT = {
  draft: "暂存",
  kept: "已保留",
  added_to_plan: "已加入本课",
  cleared: "已清除",
};

export function TeachingBoardRecovery({ sessionId, call }) {
  const [board, setBoard] = useState(null);
  const [share, setShare] = useState(null);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    if (!sessionId) {
      setBoard(null);
      return undefined;
    }
    let live = true;
    setShare(null);
    setProblem("");
    call("/api/practice/teaching/sessions/" + sessionId + "/board")
      .then((body) => {
        if (!live) return;
        setBoard(body && Array.isArray(body.strokes) ? body : null);
      })
      .catch(() => {
        if (live) setBoard(null);
      });
    return () => {
      live = false;
    };
  }, [sessionId, call]);

  if (!visible(board)) return null;
  const count = Number.isFinite(board.stroke_count) ? board.stroke_count : board.strokes.length;
  const base = "/api/practice/teaching/sessions/" + sessionId + "/board/resolve";

  async function resolve(action) {
    setProblem("");
    try {
      const body = await call(base, { method: "POST", body: JSON.stringify({ action }) });
      setBoard(body);
      setShare(action === "share_preview" ? body : null);
    } catch (reason) {
      setProblem(reason.message || "请求被拒绝");
    }
  }

  return (
    <section id="board-recovery" className={PANEL}>
      <h2 className="font-title text-title-md m-0">课后板书恢复</h2>
      <p className="font-body text-body-md m-0">板书默认不进入机构共享库</p>
      <p id="board-recovery-status" className="font-body text-body-md m-0">
        {(KEPT[board.status] || board.status) + " · " + count + " 笔"}
      </p>
      <p id="board-recovery-note" className="font-body text-body-md m-0">{board.board_note || "（无板书文字）"}</p>
      <div className="flex flex-wrap gap-gutter-sm">
        <button type="button" id="board-keep" className={btnOutline} onClick={() => resolve("keep")}>保留</button>
        <button type="button" id="board-add-plan" className={btnOutline} onClick={() => resolve("add_to_plan")}>加入本课步骤</button>
        <button type="button" id="board-share" className={btnOutline} onClick={() => resolve("share_preview")}>预览分享</button>
        <button type="button" id="board-clear" className={btnOutline} onClick={() => { if (window.confirm("清除后不能找回这节课的板书。确定清除吗？")) resolve("clear"); }}>清除</button>
      </div>
      {share ? (
        <p id="board-share-result" className="font-body text-body-md m-0">
          {(share.preview || "") + " " + (share.notice || "")}
        </p>
      ) : null}
      {problem ? <p className="font-body text-body-md m-0">{problem}</p> : null}
    </section>
  );
}

function visible(board) {
  if (!board) return false;
  if (board.status !== "draft" && board.status !== "kept" && board.status !== "added_to_plan") return false;
  const ink = Array.isArray(board.strokes) && board.strokes.length > 0;
  const note = typeof board.board_note === "string" && board.board_note.trim().length > 0;
  return ink || note;
}

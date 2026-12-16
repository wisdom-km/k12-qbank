import { useEffect, useRef, useState } from "react";
import { btnOutline, btnPrimary, field } from "./ui_tone.js";

const WHITE = "absolute inset-0 z-30 bg-white text-black p-gutter-sm flex flex-col gap-gutter-sm min-w-0";
const CLEAR = "absolute inset-0 z-30 min-w-0";
const PEN = { tool: "pen", color: "#111827", width: 3 };

export function useTeachingBoard(sessionId, call, active) {
  const [tool, setTool] = useState("pen");
  const [surface, setSurface] = useState("off");
  const [strokes, setStrokes] = useState([]);
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const dirty = useRef(false);
  const drawing = useRef(null);
  const svgRef = useRef(null);
  const strokesRef = useRef([]);
  const noteRef = useRef("");
  const url = "/api/practice/teaching/sessions/" + sessionId + "/board";

  useEffect(() => {
    strokesRef.current = strokes;
    noteRef.current = note;
  }, [strokes, note]);

  useEffect(() => {
    if (!active || !sessionId) return undefined;
    let live = true;
    call(url)
      .then((body) => {
        if (!live || dirty.current || !body || !Array.isArray(body.strokes)) return;
        setStrokes(body.strokes);
        setNote(typeof body.board_note === "string" ? body.board_note : "");
        setProblem("");
      })
      .catch((reason) => {
        if (live) setProblem((reason && reason.message) || "板书读取失败");
      });
    return () => {
      live = false;
    };
  }, [active, sessionId, call, url]);

  useEffect(() => {
    if (!dirty.current) return undefined;
    const handle = setTimeout(() => {
      persist(call, url, strokesRef.current, noteRef.current, dirty, setStrokes, setNote, setProblem);
    }, 400);
    return () => clearTimeout(handle);
  }, [strokes, note, call, url]);

  function changeNote(value) {
    dirty.current = true;
    setNote(String(value || "").slice(0, 1000));
  }

  function save() {
    persist(call, url, strokesRef.current, noteRef.current, dirty, setStrokes, setNote, setProblem);
  }

  function clear() {
    dirty.current = false;
    drawing.current = null;
    setStrokes([]);
    setNote("");
    persist(call, url, [], "", dirty, setStrokes, setNote, setProblem);
  }

  function locate(event) {
    const node = svgRef.current;
    if (!node) return null;
    const box = node.getBoundingClientRect();
    if (!box.width || !box.height) return null;
    const x = ((event.clientX - box.left) / box.width) * 1000;
    const y = ((event.clientY - box.top) / box.height) * 600;
    if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
    return { x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10 };
  }

  function pointerDown(event) {
    const point = locate(event);
    if (!point) return;
    drawing.current = { tool, points: [point] };
    try {
      if (event.currentTarget.setPointerCapture) event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      drawing.current = { tool, points: [point] };
    }
    if (tool === "eraser") eraseAt(point);
  }

  function pointerMove(event) {
    if (!drawing.current) return;
    const point = locate(event);
    if (!point) return;
    if (drawing.current.tool === "eraser") {
      eraseAt(point);
      return;
    }
    if (drawing.current.points.length >= 500) return;
    drawing.current.points.push(point);
  }

  function pointerUp() {
    const draft = drawing.current;
    drawing.current = null;
    if (!draft || draft.tool !== "pen" || !draft.points.length) return;
    dirty.current = true;
    setStrokes((current) => {
      if (current.length >= 200) return current;
      return current.concat([{ ...PEN, points: draft.points }]);
    });
  }

  function eraseAt(point) {
    dirty.current = true;
    setStrokes((current) => current.filter((stroke) => !hits(stroke, point)));
  }

  return {
    active,
    tool,
    surface,
    strokes,
    note,
    problem,
    svgRef,
    changeNote,
    save,
    clear,
    pointerDown,
    pointerMove,
    pointerUp,
    usePen() {
      setTool("pen");
      setSurface((current) => (current === "off" ? "overlay" : current));
    },
    useEraser() {
      setTool("eraser");
      setSurface((current) => (current === "off" ? "overlay" : current));
    },
    toggleBoard() {
      setSurface((current) => (current === "board" ? "off" : "board"));
    },
  };
}

export function TeachingBoardTools({ board }) {
  if (!board.active) return null;
  const penOn = board.tool === "pen" && board.surface !== "off";
  const eraserOn = board.tool === "eraser" && board.surface !== "off";
  return (
    <>
      <button type="button" id="present-pen" className={penOn ? btnPrimary : btnOutline} onClick={board.usePen}>画笔</button>
      <button type="button" id="present-eraser" className={eraserOn ? btnPrimary : btnOutline} onClick={board.useEraser}>橡皮</button>
      <button type="button" id="present-whiteboard" className={board.surface === "board" ? btnPrimary : btnOutline} onClick={board.toggleBoard}>临时白板</button>
      <button type="button" id="present-board-save" className={btnOutline} onClick={board.save}>暂存板书</button>
      <button type="button" id="present-board-clear" className={btnOutline} onClick={board.clear}>清空白板</button>
      {board.problem ? <p id="board-problem" className="font-body text-body-md m-0">{board.problem}</p> : null}
    </>
  );
}

export function TeachingBoardLayer({ board }) {
  if (!board.active || board.surface === "off") return null;
  const white = board.surface === "board";
  return (
    <div className={white ? WHITE : CLEAR}>
      {white ? (
        <label className="font-label text-label-sm min-w-0">
          临时白板
          <textarea id="board-note" className={field} maxLength={1000} value={board.note} onChange={(event) => board.changeNote(event.target.value)} />
        </label>
      ) : null}
      <svg
        id="board-surface"
        ref={board.svgRef}
        viewBox="0 0 1000 600"
        className="w-full h-full min-h-40 touch-none"
        onPointerDown={board.pointerDown}
        onPointerMove={board.pointerMove}
        onPointerUp={board.pointerUp}
        onPointerCancel={board.pointerUp}
      >
        {board.strokes.filter((stroke) => stroke && stroke.tool === "pen").map((stroke, index) => (
          <polyline
            key={"stroke-" + index}
            points={(stroke.points || []).map((point) => point.x + "," + point.y).join(" ")}
            fill="none"
            stroke={stroke.color || "#111827"}
            strokeWidth={stroke.width || 3}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        ))}
      </svg>
    </div>
  );
}

function hits(stroke, point) {
  const points = stroke && stroke.points ? stroke.points : [];
  return points.some((item) => {
    const dx = Number(item.x) - point.x;
    const dy = Number(item.y) - point.y;
    return dx * dx + dy * dy <= 576;
  });
}

function persist(call, url, nextStrokes, nextNote, dirty, setStrokes, setNote, setProblem) {
  call(url, {
    method: "PUT",
    body: JSON.stringify({ strokes: nextStrokes, board_note: nextNote }),
  }).then((body) => {
    dirty.current = false;
    setProblem("");
    if (!body || !Array.isArray(body.strokes)) return;
    setStrokes(body.strokes);
    setNote(typeof body.board_note === "string" ? body.board_note : "");
  }).catch((reason) => {
    dirty.current = false;
    setProblem((reason && reason.message) || "板书暂存失败");
  });
}

import { useEffect, useRef, useState } from "react";
import { reasonText } from "./error_text.js";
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
  const [wet, setWet] = useState(null);
  const dirty = useRef(false);
  const version = useRef(0);
  const sending = useRef(false);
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
      persist();
    }, 400);
    return () => clearTimeout(handle);
  }, [strokes, note, call, url]);

  function touch() {
    dirty.current = true;
    version.current += 1;
  }

  /** One request at a time. Ink drawn while it is on the way is kept and sent next. */
  async function persist() {
    if (sending.current) return;
    sending.current = true;
    const sent = version.current;
    try {
      const body = await call(url, {
        method: "PUT",
        body: JSON.stringify({ strokes: strokesRef.current, board_note: noteRef.current }),
      });
      setProblem("");
      if (version.current === sent) {
        dirty.current = false;
        if (body && Array.isArray(body.strokes)) {
          setStrokes(body.strokes);
          setNote(typeof body.board_note === "string" ? body.board_note : "");
        }
      }
    } catch (reason) {
      setProblem(reasonText(reason, "板书没有保存") + "，笔迹还在，请点「暂存板书」重试");
      return;
    } finally {
      sending.current = false;
    }
    if (version.current !== sent) persist();
  }

  function changeNote(value) {
    touch();
    setNote(String(value || "").slice(0, 1000));
  }

  function save() {
    persist();
  }

  function clear() {
    if ((strokesRef.current.length || noteRef.current) && !window.confirm("清空后不能恢复，确定清空板书？")) return;
    touch();
    drawing.current = null;
    setWet(null);
    setStrokes([]);
    setNote("");
    strokesRef.current = [];
    noteRef.current = "";
    persist();
  }

  function locate(event) {
    const node = svgRef.current;
    if (!node) return null;
    /** The drawing keeps its 5:3 shape inside a wider screen, so the browser's own matrix is the only exact map. */
    const matrix = typeof node.getScreenCTM === "function" && typeof DOMPoint === "function" ? node.getScreenCTM() : null;
    if (matrix) return within(new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse()));
    const box = node.getBoundingClientRect();
    if (!box.width || !box.height) return null;
    const x = ((event.clientX - box.left) / box.width) * 1000;
    const y = ((event.clientY - box.top) / box.height) * 600;
    return within({ x, y });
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
    else setWet([point]);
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
    setWet(drawing.current.points.slice());
  }

  function pointerUp() {
    const draft = drawing.current;
    drawing.current = null;
    setWet(null);
    if (!draft || draft.tool !== "pen" || !draft.points.length) return;
    touch();
    setStrokes((current) => {
      if (current.length >= 200) return current;
      return current.concat([{ ...PEN, points: draft.points }]);
    });
  }

  function eraseAt(point) {
    touch();
    setStrokes((current) => current.filter((stroke) => !hits(stroke, point)));
  }

  return {
    active,
    tool,
    surface,
    strokes,
    wet,
    note,
    problem,
    svgRef,
    changeNote,
    save,
    clear,
    pointerDown,
    pointerMove,
    pointerUp,
    /** The ink covers the slide, so a second press puts it away and the slide can be dragged again. Nothing is erased. */
    usePen() {
      setTool("pen");
      setSurface((current) => (current === "off" ? "overlay" : current === "overlay" && tool === "pen" ? "off" : current));
    },
    putAway() {
      setSurface((current) => (current === "overlay" ? "off" : current));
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
      <button type="button" id="present-pen" className={penOn ? btnPrimary : btnOutline} onClick={board.usePen}>{penOn && board.surface === "overlay" ? "收起画笔" : "画笔"}</button>
      <button type="button" id="present-whiteboard" className={board.surface === "board" ? btnPrimary : btnOutline} onClick={board.toggleBoard}>临时白板</button>
      {board.surface !== "off" ? (
        <>
          <button type="button" id="present-eraser" className={eraserOn ? btnPrimary : btnOutline} onClick={board.useEraser}>橡皮</button>
          <button type="button" id="present-board-save" className={btnOutline} onClick={board.save}>暂存板书</button>
          <button type="button" id="present-board-clear" className={btnOutline} onClick={board.clear}>清空白板</button>
        </>
      ) : null}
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
        {board.wet ? <polyline points={board.wet.map((point) => point.x + "," + point.y).join(" ")} fill="none" stroke={PEN.color} strokeWidth={PEN.width} strokeLinecap="round" strokeLinejoin="round" /> : null}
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

function within(point) {
  if (!Number.isFinite(point.x) || !Number.isFinite(point.y)) return null;
  if (point.x < 0 || point.x > 1000 || point.y < 0 || point.y > 600) return null;
  return { x: Math.round(point.x * 10) / 10, y: Math.round(point.y * 10) / 10 };
}

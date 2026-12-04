import { useEffect, useReducer, useRef, useState, useSyncExternalStore } from "react";
import { call, getSession } from "./auth.js";
import { attemptBlock, canHandOut, confirmReady, showConflictReload } from "./confirm_gate.js";
import { groupCatalog, lessonChoiceIds } from "./lesson_groups.js";
import { getTeacherView, subscribeTeacherView } from "./nav_state.js";
import { createPaperActions, layoutIssueText } from "./paper_loop.js";
import { IntakePanel } from "./intake_panel.jsx";
import { initialPaperState, paperReducer } from "./paper_state.js";
import { filterItems, questionTypes, studentLabel } from "./student_label.js";
import { btnOutline, btnOutlineWide, btnPrimary, btnSoft, btnWide, field, questionCard, questionCardOn, segOff, segOn } from "./ui_tone.js";

const REVIEW_VERSION_ID = "rev-1";

export function TeacherPage() {
  const [state, dispatch] = useReducer(paperReducer, initialPaperState);
  const stateRef = useRef(state);
  stateRef.current = state;
  const actions = useRef(null);
  if (actions.current === null) {
    const set = (key) => (value) => dispatch({ type: "set", key, value });
    actions.current = createPaperActions({
      call,
      reviewVersionId: REVIEW_VERSION_ID,
      get: () => stateRef.current,
      setSession: set("session"),
      setItems: set("items"),
      setChosen: set("chosen"),
      setItem: set("item"),
      setStudentId: set("studentId"),
      setSelectedStudentIds: set("selectedStudentIds"),
      setPaper: set("paper"),
      setPapers: set("papers"),
      setBatchPapers: set("batchPapers"),
      setAttempt: set("attempt"),
      setConfirmation: set("confirmation"),
      setSavedPayload: set("savedPayload"),
      setMessage: set("message"),
      setError: set("error"),
      setErrorCode: set("errorCode"),
      setIssuing: set("issuing"),
    });
  }
  const loop = actions.current;
  const set = (key) => (value) => dispatch({ type: "set", key, value });
  const setItem = set("item");
  const setStudentId = set("studentId");
  const setSelectedStudentIds = set("selectedStudentIds");
  const setDecision = set("decision");
  const setOperationKey = set("operationKey");
  const setError = set("error");
  const setErrorCode = set("errorCode");
  const setMessage = set("message");

  useEffect(() => {
    loop.load().catch((reason) => setError(reason.message));
  }, [loop]);

  useEffect(() => {
    let live = true;
    call("/api/students")
      .then((body) => {
        if (!live) return;
        const rows = body && Array.isArray(body.students) ? body.students : [];
        setStudentRows(rows);
      })
      .catch((reason) => {
        if (!live) return;
        setStudentRows([]);
        void reason;
      });
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    return () => {
      releaseBundle(bundleUrlRef);
    };
  }, []);

  useEffect(() => {
    let live = true;
    call("/api/layout/templates")
      .then((body) => {
        if (!live) return;
        const rows = Array.isArray(body.templates) ? body.templates : [];
        setTemplates(rows);
        const current = rows.find((row) => row.is_default);
        if (current) dispatch({ type: "set", key: "templateId", value: current.template_id });
        setTemplateNote("");
      })
      .catch((reason) => {
        if (!live) return;
        setTemplateNote(reason && reason.message ? String(reason.message) : "版式模板列表没有载入");
      });
    return () => {
      live = false;
    };
  }, []);

  async function run(action) {
    setError("");
    setErrorCode("");
    setMessage("");
    try {
      await action();
    } catch (reason) {
      setErrorCode(reason.code || "");
      setError(reason.code ? reason.code + "：" + reason.message : reason.message);
    }
  }

  function replaceBundle(url) {
    releaseBundle(bundleUrlRef);
    bundleUrlRef.current = url;
    setBundleUrl(url);
  }

  async function openBundle() {
    const ids = (stateRef.current.batchPapers || []).map((row) => row.paper_id).filter(Boolean);
    if (!ids.length) return;
    const current = getSession();
    const csrf = current && current.csrf_token ? current.csrf_token : "";
    setError("");
    setErrorCode("");
    try {
      const response = await fetch("/api/practice/papers/print-bundle", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/pdf",
          "X-K12-CSRF": csrf,
        },
        body: JSON.stringify({ paper_ids: ids }),
      });
      if (!response.ok) {
        const text = await response.text();
        throw new Error(readBundleError(text));
      }
      const blob = await response.blob();
      replaceBundle(URL.createObjectURL(blob));
    } catch (reason) {
      setError(reason && reason.message ? reason.message : "合并打印失败");
    }
  }

  function publish() {
    return run(async () => {
      const next = await call("/api/catalog/" + state.item.question_version_id + "/publish", {
        method: "POST",
        body: "{}",
      });
      setItem(next);
      set("items")((rows) =>
        rows.map((row) =>
          row.question_version_id === next.question_version_id
            ? {
                ...row,
                stem: next.stem,
                answer_text: next.answer_text,
                question_approved: next.question_approved,
                answer_approved: next.answer_approved,
                retired: next.retired,
              }
            : row,
        ),
      );
      setMessage("已核准并发布");
    });
  }

  const [openLessons, setOpenLessons] = useState(() => new Set(["loose"]));
  const [templates, setTemplates] = useState([]);
  const [templateNote, setTemplateNote] = useState("");
  const [studentRows, setStudentRows] = useState([]);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [typeFilter, setTypeFilter] = useState("");
  const view = useSyncExternalStore(subscribeTeacherView, getTeacherView, getTeacherView);
  const [bundleUrl, setBundleUrl] = useState("");
  const bundleUrlRef = useRef("");
  const batchKeyRef = useRef("");
  const { session, items, chosen, item, studentId, paper, papers, attempt, decision, operationKey, templateId } = state;
  const { selectedStudentIds, batchPapers } = state;
  const batchKey = (batchPapers || []).map((row) => row.paper_id).join("\n");
  useEffect(() => {
    if (batchKeyRef.current === batchKey) return;
    batchKeyRef.current = batchKey;
    if (!bundleUrlRef.current) return;
    releaseBundle(bundleUrlRef);
    setBundleUrl("");
  }, [batchKey]);
  const { confirmation, savedPayload, message, error, errorCode, issuing } = state;
  const approved = Boolean(item && item.question_approved && item.answer_approved && !item.retired);
  const waitingReason = paper && paper.status === "待渲染" && (paper.render_code || paper.render_message);
  const blocked = attemptBlock(errorCode);
  const layoutNotice = layoutIssueText(errorCode, error);
  const filtered = filterItems(items, query, statusFilter, typeFilter);
  const grouped = groupCatalog(filtered);
  const types = questionTypes(items);
  const showVerify = view === "overview" || view === "compose";
  const showIssue = view === "overview" || view === "compose";
  const showIntake = view === "overview" || view === "intake";

  return (
    <main className="p-gutter-lg flex flex-col gap-gutter-lg bg-light-surface">
      <header className="flex flex-col gap-gutter-sm sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-headline text-headline-lg">有理数出卷</h1>
          <p className="font-body text-body-md text-light-on-surface-variant">按课时核验并勾选题目，可为一名或多名学生生成独立纸卷。</p>
        </div>
        {session && <p className="font-label text-label-md text-light-on-surface-variant">当前老师：{session.actor_teacher_id}</p>}
      </header>
      {error && <p className="font-body text-body-md text-light-error">{error}</p>}
      {message && <p className="font-body text-body-md text-success">{message}</p>}

      <div className={showVerify && showIssue ? "grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_380px] gap-gutter-lg" : "flex flex-col gap-gutter-lg"}>
      {showVerify && (
      <section className="min-w-0 flex flex-col gap-gutter-md">
        <h2 className="font-headline text-headline-md">核验与选题</h2>
        <div className="flex flex-col gap-gutter-sm">
          <label>
            搜索
            <span className="relative block w-full">
              <input
                className="w-full pl-9 pr-gutter-md py-gutter-sm rounded-md bg-light-surface-container-low border border-light-outline-variant font-body text-body-md text-light-on-surface"
                name="catalog-query"
                aria-label="搜索题干或题号"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </span>
          </label>
          <div className="bg-light-surface-container p-gutter-xs rounded-md flex flex-wrap gap-gutter-xs" role="group" aria-label="核验状态">
            <button type="button" className={statusFilter === "all" ? segOn : segOff} aria-pressed={statusFilter === "all"} onClick={() => setStatusFilter("all")}>全部</button>
            <button type="button" className={statusFilter === "ready" ? segOn : segOff} aria-pressed={statusFilter === "ready"} onClick={() => setStatusFilter("ready")}>可出卷</button>
            <button type="button" className={statusFilter === "pending" ? segOn : segOff} aria-pressed={statusFilter === "pending"} onClick={() => setStatusFilter("pending")}>待核验</button>
          </div>
          <label>
            题型
            <select className={field} name="catalog-type" aria-label="题型" value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
              <option value="">全部题型</option>
              {types.map((kind) => (
                <option key={kind} value={kind}>{kind}</option>
              ))}
            </select>
          </label>
        </div>
        {filtered.length > 0 && (
          <div className="catalog-tree">
            {grouped.books.map((book) => (
              <section key={book.bookId} className="lesson-book">
                <h3>{book.bookId}</h3>
                {book.chapters.map((chapter) => (
                  <div key={book.bookId + chapter.title}>
                    {chapter.title && <h4>{chapter.title}</h4>}
                    {chapter.sections.map((section) => (
                      <div key={book.bookId + chapter.title + section.title}>
                        {section.title && <p className="note">{section.title}</p>}
                        {section.lessons.map((lesson) => {
                          const key = book.bookId + ":" + lesson.order;
                          return (
                            <LessonBlock
                              key={key}
                              title={"课时 " + lesson.order + " " + lesson.title}
                              count={lessonChoiceIds(lesson.items).length}
                              open={openLessons.has(key)}
                              onToggle={() => toggleLesson(setOpenLessons, key)}
                              onSelect={() => selectLesson(set, chosen, lesson.items)}
                              rows={lesson.items}
                              chosen={chosen}
                              onOpen={(id) => loop.selectQuestion(id)}
                              onToggleRow={(id) => toggleChosen(set, chosen, id)}
                            />
                          );
                        })}
                      </div>
                    ))}
                  </div>
                ))}
              </section>
            ))}
            {grouped.loose.length > 0 && (
              <LessonBlock
                title="未归类"
                count={lessonChoiceIds(grouped.loose).length}
                open={openLessons.has("loose")}
                onToggle={() => toggleLesson(setOpenLessons, "loose")}
                onSelect={() => selectLesson(set, chosen, grouped.loose)}
                rows={grouped.loose}
                chosen={chosen}
                onOpen={(id) => loop.selectQuestion(id)}
                onToggleRow={(id) => toggleChosen(set, chosen, id)}
              />
            )}
          </div>
        )}
        {item && (
          <>
            <dl>
              <dt>题干</dt>
              <dd className="formula">{item.stem}</dd>
              <dt>答案</dt>
              <dd className="formula">{item.answer_text}</dd>
              <dt>题目核验</dt>
              <dd>{item.question_approved ? "已核验" : "未核验"}</dd>
              <dt>答案核验</dt>
              <dd>{item.answer_approved ? "已核验" : "未核验"}</dd>
              <dt>停用</dt>
              <dd>{item.retired ? "已停用" : "未停用"}</dd>
            </dl>
            <button type="button" className={btnPrimary} onClick={publish} disabled={approved || item.retired}>
              核准并发布
            </button>
          </>
        )}
      </section>
      )}

      {showIssue && (
      <section className="xl:sticky xl:top-6 bg-light-surface-container-low border border-light-outline-variant rounded-lg p-gutter-md flex flex-col gap-gutter-sm h-fit">
        <h2 className="font-headline text-headline-md">出卷</h2>
        <label>
          版式模板
          <select
            className={field}
            name="layout-template"
            value={templateId || "builtin-default"}
            onChange={(event) => dispatch({ type: "set", key: "templateId", value: event.target.value })}
          >
            {(templates.length ? templates : [{ template_id: "builtin-default", name: "系统默认 A4", is_default: true }]).map((row) => (
              <option key={row.template_id} value={row.template_id}>
                {row.name}
                {row.is_default ? "（当前默认）" : ""}
              </option>
            ))}
          </select>
        </label>
        {templateNote && <p className="note">{templateNote}</p>}
        <label>
          学生
          <select className={field} value={studentId} onChange={(event) => setStudentId(event.target.value)}>
            {(session ? session.student_ids : []).map((value) => (
              <option key={value} value={value}>
                {studentLabel(value, studentRows)}
              </option>
            ))}
          </select>
        </label>
        <div className="student-picks">
          <div className="student-pick-actions">
            <button
              type="button"
              className={btnOutline}
              onClick={() => setSelectedStudentIds(session ? session.student_ids.slice() : [])}
            >
              全选
            </button>
            <button type="button" className={btnOutline} onClick={() => setSelectedStudentIds([])}>
              清空
            </button>
            <span>已选 {selectedStudentIds.length} 名学生</span>
          </div>
          <ul>
            {(session ? session.student_ids : []).map((value) => (
              <li key={value}>
                <label>
                  <input
                    type="checkbox"
                    checked={selectedStudentIds.includes(value)}
                    onChange={() => toggleStudent(setSelectedStudentIds, selectedStudentIds, value)}
                  />
                  {studentLabel(value, studentRows)}
                </label>
              </li>
            ))}
          </ul>
        </div>
        <button type="button" className={btnWide} onClick={() => loop.issue()} disabled={!(approved || chosen.length >= 2)}>
          {selectedStudentIds.length >= 2 ? "批量出卷（" + selectedStudentIds.length + " 名学生）" : "出卷"}
        </button>
        {batchPapers.length > 0 && (
          <div className="batch-result">
            <div className="batch-actions">
              <button type="button" className={btnSoft} onClick={openBundle}>
                合并打开打印 PDF（共 {batchPapers.length} 份）
              </button>
              <button type="button" className={btnSoft} onClick={() => loop.handOutAll()}>
                全部正式发放
              </button>
            </div>
            <p className="font-label text-label-sm text-light-on-surface-variant">打印请选实际大小（100%），勿缩放到纸张，以免影响扫码</p>
            {bundleUrl && (
              <div className="bundle-preview">
                <p>
                  <a href={bundleUrl} target="_blank" rel="noreferrer">
                    新标签页打开合并 PDF
                  </a>
                </p>
                <iframe className="w-full max-w-full min-h-[28rem] border border-light-outline-variant rounded bg-light-surface-container-lowest mt-gutter-sm" title="批量打印预览" src={bundleUrl} />
              </div>
            )}
            <ul>
              {batchPapers.map((row) => (
                <li key={row.paper_id} className="batch-card">
                  <span>{studentLabel(row.student_id, studentRows, row.printed_external_id)}</span>
                  <span className="code">#{String(row.paper_id || "").slice(0, 8)}</span>
                  <span className="paper-uuid">{row.paper_id}</span>
                  <span className="pill">{row.status}</span>
                  <span>{row.page_count} 页</span>
                  {row.file_id && (
                    <a href={"/api/practice/files/" + row.file_id} target="_blank" rel="noreferrer">
                      打开 PDF
                    </a>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
        {layoutNotice && <p className="error">{layoutNotice}</p>}
        {paper && (
          <dl>
            <dt>卷号</dt>
            <dd>{paper.paper_id}</dd>
            <dt>状态</dt>
            <dd>{paper.status}</dd>
            <dt>学号</dt>
            <dd>{studentLabel(paper.student_id, studentRows, paper.printed_external_id)}</dd>
            <dt>文件</dt>
            <dd>{paper.file_id || "还没有"}</dd>
          </dl>
        )}
        {waitingReason && (
          <p className="error">
            {paper.render_code}：{paper.render_message}
          </p>
        )}
        {paper && paper.file_id && (
          <p>
            <a href={"/api/practice/files/" + paper.file_id} target="_blank" rel="noreferrer">
              打开 PDF
            </a>
          </p>
        )}
        {canHandOut(paper, issuing) && (
          <button type="button" className={btnPrimary} onClick={() => loop.handOut()}>
            正式发放
          </button>
        )}
        {papers.length > 0 && (
          <ul className="paper-list">
            {papers.map((row) => (
              <li key={row.paper_id}>
                <button type="button" className={btnOutlineWide} onClick={() => loop.choosePaper(row)}>
                  <span>{studentLabel(row.student_id, studentRows, row.printed_external_id)}</span>
                  <span className="code">#{String(row.paper_id || "").slice(0, 8)}</span>
                  <span className="pill">{row.status}</span>
                  <span className="paper-uuid">{row.paper_id}</span>
                  {row.source_paper_id ? <span>再练自 {row.source_paper_id}</span> : null}
                </button>
              </li>
            ))}
          </ul>
        )}
        {batchPapers.length === 0 ? (
          <p className="font-label text-label-sm text-light-on-surface-variant">打印请选实际大小（100%），勿缩放到纸张，以免影响扫码</p>
        ) : null}
      </section>
      )}
      </div>

      {showIntake && (
      <IntakePanel papers={papers} students={studentRows} call={call} onPapersChanged={() => loop.load().catch((reason) => setError(reason.message))} />
      )}

      {view === "overview" && !(session && session.legacy_confirm_enabled === false) && (
      <section>
        <h2>确认</h2>
        {attempt && (
          <dl>
            <dt>合成作答</dt>
            <dd className="formula">{attempt.answer_text}</dd>
            <dt>作答编号</dt>
            <dd>{attempt.fixture_answer_id}</dd>
            <dt>小问</dt>
            <dd>{attempt.sub_question_id}</dd>
            <dt>复核</dt>
            <dd>{attempt.review_version_id}</dd>
          </dl>
        )}
        <label>
          决定
          <select className={field} value={decision} onChange={(event) => setDecision(event.target.value)}>
            <option value="adopt">采纳</option>
            <option value="revise">修改</option>
            <option value="reject">驳回</option>
          </select>
        </label>
        <label>
          操作键
          <input className={field} value={operationKey} onChange={(event) => setOperationKey(event.target.value)} />
        </label>
        {blocked && <p className="error">{blocked.notice}</p>}
        <button
          type="button"
          className={btnPrimary}
          onClick={() => loop.confirm()}
          disabled={!confirmReady(paper, attempt) || Boolean(blocked) || issuing}
        >
          确认
        </button>
        <button type="button" className={btnOutline} onClick={() => loop.retry()} disabled={!savedPayload}>
          同键重试
        </button>
        {showConflictReload(errorCode) && paper && (
          <button type="button" className={btnOutline} onClick={() => loop.choosePaper(paper)}>
            重新查看当前作答
          </button>
        )}
        {blocked && paper && (
          <button type="button" className={btnOutline} onClick={() => loop.choosePaper(paper)}>
            {blocked.nextStep}
          </button>
        )}
        {confirmation && (
          <p className="ok">
            确认号 {confirmation.confirmation_id}，正式记录 {confirmation.count} 条
          </p>
        )}
      </section>
      )}
    </main>
  );
}

function LessonBlock({ title, count, open, onToggle, onSelect, rows, chosen, onOpen, onToggleRow }) {
  return (
    <div className="lesson-block">
      <div className="lesson-actions">
        <button type="button" className={btnOutline} onClick={onToggle}>
          {open ? "收起" : "展开"} {title}
        </button>
        <button type="button" className={btnOutline} onClick={onSelect}>
          选中本课时全部可出卷的题
        </button>
        <span>{count} 道可出卷</span>
      </div>
      {open && (
        <ul className="catalog-rows">
          {rows.map((row) => {
            const ready = row.question_approved && row.answer_approved && !row.retired;
            return (
              <li key={row.question_version_id}>
                <article className={chosen.includes(row.question_version_id) ? questionCardOn : questionCard}>
                <button type="button" className="text-left font-body text-body-md" onClick={() => onOpen(row.question_version_id)}>
                  {row.question_version_id} · {ready ? "已核验" : "未核验"}
                  {row.stem ? " · " + row.stem.slice(0, 24) : ""}
                </button>
                {ready && (
                  <label>
                    <input
                      type="checkbox"
                      checked={chosen.includes(row.question_version_id)}
                      onChange={() => onToggleRow(row.question_version_id)}
                    />
                    纳入本卷
                  </label>
                )}
                </article>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function toggleLesson(setOpen, key) {
  setOpen((current) => {
    const next = new Set(current);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    return next;
  });
}

function selectLesson(set, chosen, rows) {
  const ids = lessonChoiceIds(rows);
  set("chosen")(Array.from(new Set(chosen.concat(ids))));
}

function toggleChosen(set, chosen, id) {
  set("chosen")(chosen.includes(id) ? chosen.filter((item) => item !== id) : chosen.concat(id));
}

function toggleStudent(setSelected, selected, id) {
  setSelected(selected.includes(id) ? selected.filter((item) => item !== id) : selected.concat(id));
}

function releaseBundle(bundleUrlRef) {
  if (!bundleUrlRef.current) return;
  URL.revokeObjectURL(bundleUrlRef.current);
  bundleUrlRef.current = "";
}

function readBundleError(text) {
  if (!text) return "合并打印失败";
  try {
    const parsed = JSON.parse(text);
    if (parsed && parsed.message) {
      return parsed.code ? parsed.code + "：" + parsed.message : parsed.message;
    }
  } catch (reason) {
    void reason;
  }
  return text;
}

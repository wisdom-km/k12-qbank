import { useEffect, useReducer, useRef, useState } from "react";
import { call, getSession } from "./auth.js";
import {
  adoptDraftOwner,
  clearComposeDraft,
  filterComposeDraft,
  hasComposeDraft,
  readComposeDraft,
  saveComposeDraft,
  visibleDraftStudents,
} from "./compose_draft.js";
import { attemptBlock, canHandOut, confirmReady, showConflictReload } from "./confirm_gate.js";
import { errorText, reasonText } from "./error_text.js";
import { BasketQueue } from "./basket_queue.jsx";
import { CatalogFilterBar, QuestionMarks } from "./catalog_filter_bar.jsx";
import { catalogQuery, chapterOptions, filtersActive } from "./catalog_search.js";
import { Icon } from "./icons.jsx";
import { groupCatalog, lessonChoiceIds } from "./lesson_groups.js";
import { formatMathText } from "./math_text.js";
import { focusAdminView } from "./nav_state.js";
import { QuestionDesk } from "./question_desk.jsx";
import { createPaperActions, layoutIssueText } from "./paper_loop.js";
import { initialPaperState, paperReducer } from "./paper_state.js";
import { PersonalizedComposePanel } from "./personalized_compose_panel.jsx";
import { filterItems, studentLabel } from "./student_label.js";
import { TaggingDesk } from "./tagging_desk.jsx";
import { isComplete } from "./tagging_state.js";
import { btnOutline, btnPrimary, btnSoft, btnText, btnWide, field, questionCard, questionCardOn, segOff, segOn } from "./ui_tone.js";

const REVIEW_VERSION_ID = "rev-1";

const RECENT_PAPERS = 12;

function isAdmin() {
  const session = getSession();
  return Boolean(session && session.role === "admin");
}

export function TeacherPage() {
  const [state, dispatch] = useReducer(paperReducer, initialPaperState);
  const stateRef = useRef(state);
  stateRef.current = state;
  const draftFinish = useRef(() => {});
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
      setBatchOperationKey: set("batchOperationKey"),
      setBatchIntent: set("batchIntent"),
      setBatchPhase: set("batchPhase"),
      setBatchStudentIds: set("batchStudentIds"),
      setAttempt: set("attempt"),
      setConfirmation: set("confirmation"),
      setSavedPayload: set("savedPayload"),
      setMessage: set("message"),
      setError: set("error"),
      setErrorCode: set("errorCode"),
      setIssuing: set("issuing"),
      onIssueFinished: (phase) => draftFinish.current(phase),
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

  const [loadPhase, setLoadPhase] = useState("loading");
  const [loadNotice, setLoadNotice] = useState("");
  const [loadRequestId, setLoadRequestId] = useState("");
  const [reloadTick, setReloadTick] = useState(0);
  const [tagging, setTagging] = useState(() => new URLSearchParams(window.location.search).get("view") === "tagging");

  function showTagging(open) {
    window.history.replaceState(null, "", open ? "/?view=tagging" : "/");
    setTagging(open);
    window.scrollTo(0, 0);
    if (!open) setReloadTick((value) => value + 1);
  }

  useEffect(() => {
    let live = true;
    setLoadPhase("loading");
    setLoadNotice("");
    setLoadRequestId("");
    loop.load().then(() => {
      if (!live) return;
      setLoadPhase("ready");
    }).catch((reason) => {
      if (!live) return;
      setLoadPhase("error");
      setLoadNotice(teacherFacingError(reason, "无法连接到服务，请检查网络或本地证书后重试"));
      setLoadRequestId(reason && reason.request_id ? String(reason.request_id) : "");
    });
    return () => {
      live = false;
    };
  }, [loop, reloadTick]);

  useEffect(() => {
    const focus = new URLSearchParams(window.location.search).get("focus") || "";
    const ids = focus.split(",").map((value) => value.trim()).filter(Boolean);
    if (ids.length) dispatch({ type: "set", key: "chosen", value: ids });
  }, []);

  useEffect(() => {
    let live = true;
    call("/api/students")
      .then((body) => {
        if (!live) return;
        const rows = body && Array.isArray(body.students) ? body.students : [];
        setStudentRows(rows);
        setStudentsReady(true);
      })
      .catch((reason) => {
        if (!live) return;
        setStudentRows([]);
        setStudentsReady(true);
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
    call("/api/knowledge/points")
      .then((body) => {
        if (live) setPoints((body && body.points) || []);
      })
      .catch(() => {
        if (live) setPoints([]);
      });
    return () => {
      live = false;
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
        if (current && !hasComposeDraft(window.sessionStorage)) {
          dispatch({ type: "set", key: "templateId", value: current.template_id });
        }
        setTemplateNote("");
      })
      .catch((reason) => {
        if (!live) return;
        setTemplateNote(teacherFacingError(reason, "版式模板列表没有载入"));
      });
    return () => {
      live = false;
    };
  }, [reloadTick]);

  async function run(action) {
    setError("");
    setErrorCode("");
    setMessage("");
    try {
      await action();
    } catch (reason) {
      setErrorCode(reason.code || "");
      setError(reasonText(reason));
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
  const [studentQuery, setStudentQuery] = useState("");
  const [allPapers, setAllPapers] = useState(false);
  const [studentRows, setStudentRows] = useState([]);
  const [studentsReady, setStudentsReady] = useState(false);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [typeFilter, setTypeFilter] = useState("");
  const [pointId, setPointId] = useState(() => new URLSearchParams(window.location.search).get("point_id") || "");
  const [chapterFilter, setChapterFilter] = useState("");
  const [difficultyFilter, setDifficultyFilter] = useState("");
  const [points, setPoints] = useState([]);
  const [bank, setBank] = useState([]);
  const [inspector, setInspector] = useState("basket");
  const [bundleUrl, setBundleUrl] = useState("");
  const bundleUrlRef = useRef("");
  const batchKeyRef = useRef("");
  const filterReady = useRef(false);
  const urlPointApplied = useRef(false);
  const { session, items, chosen, item, studentId, paper, papers, attempt, decision, operationKey, templateId, paperTitle, selectedStudentIds } = state;
  const [draftNote, setDraftNote] = useState("");
  const draftReady = useRef(false);
  const draftUser = session ? session.user_id || session.username || "" : "";
  draftFinish.current = (phase) => {
    if (phase !== "single" && phase !== "done") return;
    const account = stateRef.current.session;
    const accountId = account ? account.user_id || account.username || "" : "";
    if (accountId) clearComposeDraft(window.sessionStorage, accountId);
    dispatch({ type: "set", key: "chosen", value: [] });
    dispatch({ type: "set", key: "selectedStudentIds", value: [] });
    dispatch({ type: "set", key: "paperTitle", value: "" });
    setDraftNote("");
  };
  useEffect(() => {
    if (loadPhase !== "ready" || !studentsReady || !draftUser || draftReady.current) return undefined;
    adoptDraftOwner(window.sessionStorage, draftUser);
    const focus = new URLSearchParams(window.location.search).get("focus") || "";
    if (!focus.trim()) {
      const stored = readComposeDraft(window.sessionStorage, draftUser);
      if (stored) {
        const restored = filterComposeDraft(stored, items, visibleDraftStudents(session, studentRows));
        if (restored.chosen.length) dispatch({ type: "set", key: "chosen", value: restored.chosen });
        if (restored.selectedStudentIds.length) {
          dispatch({ type: "set", key: "selectedStudentIds", value: restored.selectedStudentIds });
        }
        if (restored.paperTitle) dispatch({ type: "set", key: "paperTitle", value: restored.paperTitle });
        if (restored.templateId) dispatch({ type: "set", key: "templateId", value: restored.templateId });
        if (restored.note) setDraftNote(restored.note);
      }
    }
    draftReady.current = true;
    return undefined;
  }, [loadPhase, studentsReady, draftUser, items, studentRows, session]);
  useEffect(() => {
    if (!draftReady.current || !draftUser) return undefined;
    const empty = !chosen.length && !selectedStudentIds.length && !(paperTitle || "").trim();
    if (empty) clearComposeDraft(window.sessionStorage, draftUser);
    else saveComposeDraft(window.sessionStorage, draftUser, { chosen, selectedStudentIds, paperTitle, templateId });
    return undefined;
  }, [draftUser, chosen, selectedStudentIds, paperTitle, templateId]);
  useEffect(() => {
    if (!filtersActive({ pointId, chapter: chapterFilter, questionType: typeFilter, difficulty: difficultyFilter })) {
      setBank(items);
    }
  }, [items, pointId, chapterFilter, typeFilter, difficultyFilter]);
  useEffect(() => {
    if (!filterReady.current) {
      filterReady.current = true;
      return undefined;
    }
    let live = true;
    const path = catalogQuery({
      pointId,
      chapter: chapterFilter,
      questionType: typeFilter,
      difficulty: difficultyFilter,
    });
    call(path)
      .then((body) => {
        if (live) set("items")((body && body.items) || []);
      })
      .catch((reason) => {
        if (live) setError((reason && reason.message) || "题库筛选失败");
      });
    return () => {
      live = false;
    };
  }, [pointId, chapterFilter, typeFilter, difficultyFilter]);
  useEffect(() => {
    if (loadPhase !== "ready" || urlPointApplied.current) return undefined;
    urlPointApplied.current = true;
    if (!pointId) return undefined;
    let live = true;
    call(catalogQuery({
      pointId,
      chapter: chapterFilter,
      questionType: typeFilter,
      difficulty: difficultyFilter,
    }))
      .then((body) => {
        if (live) set("items")((body && body.items) || []);
      })
      .catch((reason) => {
        if (live) setError((reason && reason.message) || "题库筛选失败");
      });
    return () => {
      live = false;
    };
  }, [loadPhase, pointId, chapterFilter, typeFilter, difficultyFilter]);
  const { batchPapers, batchPhase } = state;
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
  const readyCount = filterItems(items, "", "ready", "").length;
  const pendingCount = filterItems(items, "", "pending", "").length;
  const openTags = items.filter((row) => !row.retired && !isComplete(row)).length;
  const showLegacy = Boolean(session && session.legacy_confirm_enabled !== false);
  const writesLocked = loadPhase !== "ready";
  const searching = Boolean(query.trim()) || statusFilter === "pending" || filtersActive({ pointId, chapter: chapterFilter, questionType: typeFilter, difficulty: difficultyFilter });
  const questionReady = approved || chosen.length >= 1;
  const rooms = Array.from(new Set(studentRows.map((row) => (row && row.class_name) || "").filter(Boolean))).sort();
  const needle = studentQuery.trim();
  const shownStudentIds = (session ? session.student_ids : []).filter((id) => {
    if (!needle) return true;
    const row = studentRows.find((item) => item && item.student_id === id);
    return (studentLabel(id, studentRows) + " " + ((row && row.class_name) || "")).includes(needle);
  });

  function pickRoom(room) {
    const visible = new Set(session ? session.student_ids : []);
    const ids = studentRows.filter((row) => row && row.class_name === room && visible.has(row.student_id)).map((row) => row.student_id);
    setSelectedStudentIds(Array.from(new Set([...selectedStudentIds, ...ids])));
  }

  function openQuestion(row) {
    loop.selectQuestion(row.question_version_id);
    const ready = row.question_approved && row.answer_approved && !row.retired;
    if (!ready) setInspector("verify");
  }

  if (tagging) return <TaggingDesk onBack={() => showTagging(false)} />;

  return (
    <main className="w-full min-h-screen bg-light-surface">
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_380px] min-h-screen">
      <section className="min-w-0 p-gutter-lg flex flex-col gap-gutter-md">
        <header className="flex flex-col gap-gutter-sm sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="font-headline text-headline-lg">题库与组卷</h1>
            <p className="font-body text-body-md text-light-on-surface-variant">选题，选学生，出卷。每人一份，各有各的二维码。</p>
          </div>
          {session && <p className="sr-only">当前老师：{session.actor_teacher_id}</p>}
        </header>
        {loadPhase === "loading" ? <p className="font-body text-body-md text-light-on-surface-variant">正在载入题库</p> : null}
        {loadPhase === "error" ? (
          <div role="alert" className="flex flex-col items-start gap-gutter-sm">
            <p className="font-body text-body-md text-light-error">{loadNotice}</p>
            {loadRequestId ? <p className="font-mono text-mono-sm text-light-on-surface-variant">请求编号 {loadRequestId}</p> : null}
            <button type="button" className={btnOutline} onClick={() => setReloadTick((value) => value + 1)}>重新加载</button>
          </div>
        ) : null}
        {error && <p className="font-body text-body-md text-light-error">{error}</p>}
        {message && <p className="font-body text-body-md text-success">{message}</p>}
        <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
          {loadPhase === "ready" ? (
          <div className="bg-light-surface-container-high p-gutter-xs rounded-md flex flex-wrap gap-gutter-xs" role="group" aria-label="核验状态">
            <button type="button" className={statusFilter === "all" ? segOn : segOff} aria-pressed={statusFilter === "all"} onClick={() => setStatusFilter("all")}>全部 ({items.length})</button>
            <button type="button" className={statusFilter === "ready" ? segOn : segOff} aria-pressed={statusFilter === "ready"} onClick={() => setStatusFilter("ready")}>可出卷 ({readyCount})</button>
            <button type="button" className={statusFilter === "pending" ? segOn : segOff} aria-pressed={statusFilter === "pending"} onClick={() => setStatusFilter("pending")}>待核验 ({pendingCount})</button>
          </div>
          ) : null}
        </div>
        {loadPhase === "ready" && openTags ? (
          <div className="rounded-lg bg-light-on-primary-container p-gutter-md flex flex-wrap items-center justify-between gap-gutter-sm">
            <p className="m-0 font-body text-body-md">有 {openTags} 道题还没标全知识点、难度和能力，错题分析和自动选题用不上它们。</p>
            <button type="button" className={btnOutline} onClick={() => showTagging(true)}><Icon name="tag" />批量标注</button>
          </div>
        ) : null}
        {loadPhase === "ready" ? (
          <PersonalizedComposePanel
            students={studentRows}
            initialPicked={selectedStudentIds}
            points={points}
            subjectId={(items[0] && items[0].subject_id) || "math"}
            call={call}
            reviewVersionId={REVIEW_VERSION_ID}
            templateId={templateId || "builtin-default"}
          />
        ) : null}
        <label className="relative block min-w-0">
          <span className="sr-only">搜索</span>
          <span className="absolute left-3 top-1/2 -translate-y-1/2 text-light-on-surface-variant pointer-events-none">
            <Icon name="search" />
          </span>
          <input
            className="w-full max-w-full pl-10 pr-gutter-md py-gutter-sm rounded-md bg-light-surface-container-low border border-light-outline-variant font-body text-body-md text-light-on-surface"
            name="catalog-query"
            aria-label="搜索题干或题号"
            placeholder="搜索题干或题号…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <CatalogFilterBar
          points={points}
          chapters={chapterOptions(bank.length ? bank : items)}
          pointId={pointId}
          chapter={chapterFilter}
          questionType={typeFilter}
          difficulty={difficultyFilter}
          onPoint={setPointId}
          onChapter={setChapterFilter}
          onType={setTypeFilter}
          onDifficulty={setDifficultyFilter}
          onReset={() => {
            setPointId("");
            setChapterFilter("");
            setTypeFilter("");
            setDifficultyFilter("");
          }}
        />
        {loadPhase === "ready" && filtered.length === 0 ? (
          <div className="rounded-lg border border-light-outline-variant bg-light-surface-container-lowest p-gutter-lg flex flex-col items-start gap-gutter-sm">
            <p className="m-0 font-body text-body-md text-light-on-surface-variant">{items.length || searching ? "没有符合条件的题，换个条件试试。" : isAdmin() ? "题库还是空的。先导入教材题目，再来核验和组卷。" : "题库还是空的。请管理员先导入整书，再来核验和组卷。"}</p>
            {!items.length && !searching && isAdmin() ? <a className={btnPrimary} href="/admin" onClick={() => focusAdminView("import")}>导入教材题目</a> : null}
          </div>
        ) : null}
        {filtered.length > 0 && (
          <div className="catalog-tree flex flex-col gap-gutter-md">
            {grouped.books.map((book) => (
              <section key={book.bookId} className="lesson-book">
                <h2 className="sr-only">{book.bookId}</h2>
                {book.chapters.map((chapter) => (
                  <div key={book.bookId + chapter.title}>
                    {chapter.title && <h3 className="font-title text-title-md pb-gutter-xs">{chapter.title}</h3>}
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
                              open={searching || openLessons.has(key)}
                              onToggle={() => toggleLesson(setOpenLessons, key)}
                              onSelect={() => selectLesson(set, chosen, lesson.items)}
                              rows={lesson.items}
                              chosen={chosen}
                              onOpen={openQuestion}
                              onToggleRow={(id) => toggleChosen(set, chosen, id)}
                              points={points}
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
                open={searching || openLessons.has("loose")}
                onToggle={() => toggleLesson(setOpenLessons, "loose")}
                onSelect={() => selectLesson(set, chosen, grouped.loose)}
                rows={grouped.loose}
                chosen={chosen}
                onOpen={openQuestion}
                onToggleRow={(id) => toggleChosen(set, chosen, id)}
                points={points}
              />
            )}
          </div>
        )}
      </section>
      <aside id="compose-basket" className="scroll-mt-20 lg:sticky lg:top-0 lg:max-h-screen lg:overflow-y-auto bg-light-surface-container-low lg:border-l border-light-outline-variant p-gutter-lg flex flex-col gap-gutter-md">
        <div className="grid grid-cols-2 gap-gutter-xs bg-light-surface-container-high p-gutter-xs rounded-md" role="tablist" aria-label="检查器模式">
          <button type="button" role="tab" aria-selected={inspector === "basket"} className={inspector === "basket" ? segOn : segOff} onClick={() => setInspector("basket")}>{loadPhase === "ready" ? "组卷篮 (" + chosen.length + " 题)" : "组卷篮"}</button>
          <button type="button" role="tab" aria-selected={inspector === "verify"} className={inspector === "verify" ? segOn : segOff} onClick={() => setInspector("verify")}>原题核验</button>
        </div>
        {inspector === "verify" ? (
          <QuestionDesk
            item={item}
            onPublish={publish}
            onPointCreated={(point) => {
              if (!point || !point.point_id) return;
              setPoints((rows) => (rows.some((row) => row.point_id === point.point_id) ? rows : rows.concat(point)));
            }}
            onChanged={(next, previousId) => {
              setItem(next);
              set("items")((rows) => rows.map((row) => (
                row.question_version_id === next.question_version_id || row.question_version_id === previousId
                  ? { ...row, ...next }
                  : row
              )));
              if (previousId && previousId !== next.question_version_id) {
                set("chosen")((ids) => ids.map((id) => (id === previousId ? next.question_version_id : id)));
              }
            }}
          />
        ) : (
      <div className="flex flex-col gap-gutter-lg">
        <section className="flex flex-col gap-gutter-xs" aria-label="选好的题">
          <div className="flex items-center justify-between gap-gutter-sm min-h-11">
            <h2 className="font-title text-title-md">已选 {chosen.length} 题</h2>
            {chosen.length ? <button type="button" className={btnText} onClick={() => set("chosen")([])}>清空选题</button> : null}
          </div>
          {draftNote ? <p className="font-body text-body-md text-light-on-surface-variant" role="status">{draftNote}</p> : null}
          {chosen.length > 0 ? (
            <BasketQueue
              chosen={chosen}
              items={items}
              onChange={(next) => set("chosen")(next)}
              onRemove={(id) => toggleChosen(set, chosen, id)}
            />
          ) : <p className="font-body text-body-md text-light-on-surface-variant">{approved ? "组卷篮是空的，会用当前打开的这一道题出卷。" : "在左边点「选入」，题目会按顺序排在这里。"}</p>}
        </section>
        <section className="flex flex-col gap-gutter-xs" aria-label="发给谁">
          <div className="flex items-center justify-between gap-gutter-sm min-h-11">
            <h2 className="font-title text-title-md">已选 {selectedStudentIds.length} 名学生</h2>
            {selectedStudentIds.length ? <button type="button" className={btnText} onClick={() => setSelectedStudentIds([])}>清空</button> : null}
          </div>
          <div className="flex flex-wrap items-center gap-gutter-xs">
            <button
              type="button"
              className={btnOutline}
              onClick={() => setSelectedStudentIds(Array.from(new Set([...(studentQuery.trim() ? selectedStudentIds : []), ...shownStudentIds])))}
            >
              全选
            </button>
            {rooms.length > 1 ? rooms.map((room) => (
              <button key={room} type="button" className={btnOutline} onClick={() => pickRoom(room)}>{room}</button>
            )) : null}
          </div>
          {(session ? session.student_ids : []).length > 8 ? (
            <input type="search" className={field} aria-label="搜索学生" placeholder="搜学号、姓名或班级" value={studentQuery} onChange={(event) => setStudentQuery(event.target.value)} />
          ) : null}
          <ul className="list-none p-0 m-0 max-h-72 overflow-y-auto rounded-md border border-light-outline-variant bg-light-surface-container-lowest divide-y divide-light-outline-variant">
            {shownStudentIds.map((value) => (
              <li key={value}>
                <label className="flex items-center gap-gutter-sm min-h-11 px-gutter-sm cursor-pointer font-body text-body-md">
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
        </section>
        <section className="flex flex-col gap-gutter-sm" aria-label="出卷">
          <label className="font-label text-label-md">
            纸卷名称
            <input className={field} aria-label="纸卷名称" placeholder="例如：有理数周练 3" value={paperTitle || ""} onChange={(event) => set("paperTitle")(event.target.value)} />
          </label>
          <details>
            <summary className="min-h-11 py-gutter-sm font-label text-label-md text-light-on-surface-variant">版式：{templateName(templates, templateId)}</summary>
            <select
              className={field}
              name="layout-template"
              aria-label="版式模板"
              value={templateId || "builtin-default"}
              onChange={(event) => dispatch({ type: "set", key: "templateId", value: event.target.value })}
            >
              {(templates.length ? templates : [BUILTIN]).map((row) => (
                <option key={row.template_id} value={row.template_id}>
                  {row.name}
                  {row.is_default ? "（当前默认）" : ""}
                </option>
              ))}
            </select>
          </details>
          {templateNote && <p className="note">{templateNote}</p>}
          <button type="button" className={btnWide} onClick={() => loop.issue()} disabled={writesLocked || issuing || !questionReady || !selectedStudentIds.length}>
            {issuing ? "正在出卷" : selectedStudentIds.length >= 2 ? "批量出卷（" + selectedStudentIds.length + " 名学生）" : "出卷"}
          </button>
          {!issuing && !writesLocked && questionReady && !selectedStudentIds.length ? <p className="font-body text-body-sm text-light-on-surface-variant">勾选学生后就能出卷。</p> : null}
        </section>
        {(batchPhase === "partial" || batchPhase === "unknown" || batchPapers.length > 0) && (
          <div className="batch-result flex flex-col gap-gutter-sm">
            <div className="batch-actions flex flex-wrap items-center gap-gutter-sm">
              {batchPhase === "partial" ? (
                <button type="button" className={btnSoft} onClick={() => loop.retryFailed()} disabled={writesLocked}>只补发失败学生</button>
              ) : null}
              {batchPhase === "unknown" ? (
                <button type="button" className={btnSoft} onClick={() => loop.queryBatch()} disabled={writesLocked}>查询出卷状态</button>
              ) : null}
              {batchPapers.length > 0 ? (
                <button type="button" className={btnSoft} onClick={openBundle} disabled={writesLocked}>
                  合并打开打印 PDF（共 {batchPapers.length} 份）
                </button>
              ) : null}
              {batchPapers.length > 0 ? (
                <button type="button" className={btnSoft} onClick={() => loop.handOutAll()} disabled={writesLocked}>
                  全部正式发放
                </button>
              ) : null}
            </div>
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
            <ul className="flex flex-col gap-gutter-sm list-none p-0 m-0">
              {batchPapers.map((row) => (
                <li key={row.paper_id} className="w-full text-left flex flex-col gap-1 p-gutter-sm rounded-md border border-light-outline-variant bg-light-surface-container-lowest">
                  <span className="flex items-center justify-between gap-2">
                    <span className="truncate">{studentLabel(row.student_id, studentRows, row.printed_external_id)}</span>
                    <span className={paperStatusClass(row.status)}>{row.status}</span>
                  </span>
                  <span className="font-mono text-mono-sm text-light-on-surface-variant">#{String(row.paper_id || "").slice(0, 8)} · {row.page_count} 页</span>
                  <span className="sr-only">{row.paper_id}</span>
                  {row.file_id && (
                    <a className={btnSoft} href={"/api/practice/files/" + row.file_id} target="_blank" rel="noreferrer">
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
          <article className="bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-md grid grid-cols-2 gap-gutter-sm">
            <p className="font-label text-label-sm text-light-on-surface-variant">卷号<span className="block font-mono text-mono-sm text-light-on-surface truncate">{String(paper.paper_id || "").slice(0, 8)}</span></p>
            <p className="font-label text-label-sm text-light-on-surface-variant">状态<span className="block"><span className={paperStatusClass(paper.status)}>{paper.status}</span></span></p>
            <p className="font-label text-label-sm text-light-on-surface-variant">学号<span className="block font-body text-body-md text-light-on-surface truncate">{studentLabel(paper.student_id, studentRows, paper.printed_external_id)}</span></p>
            <p className="font-label text-label-sm text-light-on-surface-variant">文件<span className="block font-body text-body-md text-light-on-surface">{paper.file_id ? "已生成" : "还没有"}</span></p>
            <span className="sr-only">{paper.paper_id}</span>
          </article>
        )}
        {waitingReason && (
          <p className="error">
            {paper.render_code}：{paper.render_message}
          </p>
        )}
        {paper && paper.file_id && (
          <a className={btnSoft} href={"/api/practice/files/" + paper.file_id} target="_blank" rel="noreferrer">
            打开 PDF
          </a>
        )}
        {canHandOut(paper, issuing) && (
          <button type="button" className={btnPrimary} onClick={() => loop.handOut()} disabled={writesLocked}>
            正式发放
          </button>
        )}
        <p className="font-body text-body-sm text-light-on-surface-variant">打印请选实际大小（100%），不要缩放，否则扫不出二维码。卷上只印学号，不印姓名。</p>
        {papers.length > 0 && (
          <details className="border-t border-light-outline-variant pt-gutter-xs">
          <summary className="min-h-11 py-gutter-sm font-label text-label-lg">最近出的卷（{papers.length}）</summary>
          <ul className="flex flex-col gap-gutter-xs list-none p-0 m-0">
            {(allPapers ? papers : papers.slice(0, RECENT_PAPERS)).map((row) => (
              <li key={row.paper_id}>
                <button type="button" className="w-full text-left flex flex-col gap-1 p-gutter-sm rounded-md border border-light-outline-variant bg-light-surface-container-lowest hover:bg-light-surface-container" onClick={() => loop.choosePaper(row)}>
                  <span className="flex items-center justify-between gap-2">
                    <span className="truncate">{studentLabel(row.student_id, studentRows, row.printed_external_id)}</span>
                    <span className={paperStatusClass(row.status)}>{row.status}</span>
                  </span>
                  <span className="font-mono text-mono-sm text-light-on-surface-variant">#{String(row.paper_id || "").slice(0, 8)}{row.source_paper_id ? " · 再练自 #" + String(row.source_paper_id).slice(0, 8) : ""}</span>
                  <span className="sr-only">{row.paper_id}</span>
                </button>
              </li>
            ))}
          </ul>
          {papers.length > RECENT_PAPERS ? <button type="button" className={btnText} onClick={() => setAllPapers((value) => !value)}>{allPapers ? "只看最近 " + RECENT_PAPERS + " 份" : "显示全部 " + papers.length + " 份"}</button> : null}
          </details>
        )}
      </div>
        )}
      </aside>
      </div>

      {chosen.length ? (
        <a href="#compose-basket" className="lg:hidden fixed inset-x-gutter-md bottom-20 z-10 inline-flex items-center justify-center min-h-12 rounded-full shadow-md bg-light-primary text-light-on-primary font-label text-label-lg" onClick={() => setInspector("basket")}>已选 {chosen.length} 题，去出卷</a>
      ) : null}

      {showLegacy && (
      <details className="p-gutter-lg border-t border-light-outline-variant">
        <summary className="font-label text-label-md text-light-on-surface-variant">开发环境用，正式环境不显示</summary>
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
          disabled={writesLocked || !confirmReady(paper, attempt) || Boolean(blocked) || issuing}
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
      </details>
      )}
    </main>
  );
}

function LessonBlock({ title, count, open, onToggle, onSelect, rows, chosen, onOpen, onToggleRow, points }) {
  const picked = rows.filter((row) => chosen.includes(row.question_version_id)).length;
  return (
    <div className="lesson-block border-b border-light-outline-variant">
      <div className="flex items-center justify-between gap-gutter-sm">
        <button type="button" className="min-w-0 flex-1 flex items-center gap-gutter-sm min-h-12 text-left" aria-expanded={open} onClick={onToggle}>
          <span className={(open ? "" : "-rotate-90 ") + "inline-flex shrink-0 text-light-on-surface-variant transition-transform duration-state-change"} aria-hidden="true"><Icon name="chevron" /></span>
          <span className="min-w-0">
            <span className="block truncate font-title text-title-sm">{title}</span>
            <span className="block font-body text-body-sm text-light-on-surface-variant tabular-nums">{count} 道可出卷{picked ? " · 已选 " + picked : ""}</span>
          </span>
        </button>
        {count > 0 ? <button type="button" className={btnText + " shrink-0"} aria-label={"全选本课时可出卷题：" + title} onClick={onSelect}>全选本课时</button> : null}
      </div>
      {open && (
        <ul className="flex flex-col gap-gutter-xs list-none p-0 m-0 pb-gutter-md">
          {rows.map((row) => {
            const ready = row.question_approved && row.answer_approved && !row.retired;
            const on = chosen.includes(row.question_version_id);
            return (
              <li key={row.question_version_id}>
                <article className={(on ? questionCardOn : questionCard) + " sm:flex-row sm:items-center sm:justify-between"} title={row.question_version_id}>
                  <button type="button" className="min-w-0 flex-1 min-h-11 text-left font-body text-body-lg break-words" onClick={() => onOpen(row)}>
                    {formatMathText(row.stem || row.question_version_id)}
                    <span className="flex flex-wrap items-center gap-gutter-xs pt-gutter-xs font-body text-body-sm text-light-on-surface-variant">
                      {ready ? null : <span className={pendingPill}>待核验</span>}
                      <QuestionMarks row={row} points={points} />
                    </span>
                  </button>
                  {ready ? (
                    <label className={(on ? "bg-light-primary text-light-on-primary border-light-primary" : "bg-light-surface-container-lowest text-light-primary border-light-outline-variant") + " self-start sm:self-center inline-flex items-center justify-center min-h-11 min-w-20 px-gutter-sm rounded border font-label text-label-lg whitespace-nowrap shrink-0 cursor-pointer focus-within:outline focus-within:outline-2 focus-within:outline-offset-2"}>
                      <input className="sr-only" type="checkbox" checked={on} onChange={() => onToggleRow(row.question_version_id)} />
                      {on ? "已选入" : "选入"}
                    </label>
                  ) : (
                    <button type="button" className={btnOutline + " shrink-0"} onClick={() => onOpen(row)}>去核验</button>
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

const BUILTIN = { template_id: "builtin-default", name: "系统默认 A4", is_default: true };

function templateName(templates, templateId) {
  const row = templates.find((item) => item.template_id === (templateId || "builtin-default"));
  return row ? row.name : BUILTIN.name;
}

const pendingPill = "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-warning-container text-on-warning-container font-label text-label-sm whitespace-nowrap";

function paperStatusClass(status) {
  if (status === "已发放") return "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-warning-container text-on-warning-container font-label text-label-sm whitespace-nowrap shrink-0";
  if (status === "可打印") return "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-on-primary-container text-light-primary font-label text-label-sm whitespace-nowrap shrink-0";
  return "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full bg-light-surface-container text-light-on-surface-variant font-label text-label-sm whitespace-nowrap shrink-0";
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

function teacherFacingError(reason, fallback) {
  const raw = reason && reason.message ? String(reason.message) : "";
  if (!raw || (reason && reason.code === "network") || /failed to fetch|load failed|networkerror/i.test(raw)) return fallback;
  return raw;
}

function readBundleError(text) {
  if (!text) return "合并打印失败";
  try {
    const parsed = JSON.parse(text);
    if (parsed && parsed.message) {
      return errorText(parsed.code, parsed.message, 0);
    }
  } catch (reason) {
    void reason;
  }
  return text;
}

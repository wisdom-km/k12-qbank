"""Delete one student's rows on the caller's connection. No new transaction.

Most tables that name a student have no foreign key, so a missing DELETE fails silently.
tests/practice/test_n01_purge_pg.py reads information_schema and fails when a new table is left out.
"""

from __future__ import annotations


def purge_student_sql(conn: object, student_id: str) -> list[str]:
    """Remove papers, photos, scores, the login, and the student row. Return file ids whose bytes can go."""
    papers = conn.execute(  # type: ignore[attr-defined]
        "SELECT paper_id, file_id FROM papers WHERE student_id = %s",
        (student_id,),
    ).fetchall()
    paper_ids = [str(row[0]) for row in papers]
    file_ids = [str(row[1]) for row in papers if row[1]]
    intake_ids: list[str] = []
    if paper_ids:
        intakes = conn.execute(  # type: ignore[attr-defined]
            "SELECT intake_id, file_id FROM intake_page WHERE paper_id = ANY(%s)",
            (paper_ids,),
        ).fetchall()
        intake_ids = [str(row[0]) for row in intakes]
        file_ids.extend(str(row[1]) for row in intakes if row[1])
        if intake_ids:
            conn.execute(  # type: ignore[attr-defined]
                """
                DELETE FROM ai_suggestion
                WHERE run_id IN (SELECT run_id FROM ai_run WHERE intake_id = ANY(%s))
                """,
                (intake_ids,),
            )
        conn.execute(  # type: ignore[attr-defined]
            "DELETE FROM ai_suggestion WHERE paper_id = ANY(%s)",
            (paper_ids,),
        )
        if intake_ids:
            conn.execute(  # type: ignore[attr-defined]
                "DELETE FROM ai_run WHERE intake_id = ANY(%s)",
                (intake_ids,),
            )
        conn.execute("DELETE FROM teacher_decision WHERE paper_id = ANY(%s)", (paper_ids,))  # type: ignore[attr-defined]
        conn.execute("DELETE FROM intake_page WHERE paper_id = ANY(%s)", (paper_ids,))  # type: ignore[attr-defined]
        conn.execute("DELETE FROM practice_item_box WHERE paper_id = ANY(%s)", (paper_ids,))  # type: ignore[attr-defined]
        conn.execute("DELETE FROM practice_item WHERE paper_id = ANY(%s)", (paper_ids,))  # type: ignore[attr-defined]
        conn.execute("DELETE FROM confirmations WHERE paper_id = ANY(%s)", (paper_ids,))  # type: ignore[attr-defined]
        conn.execute(  # type: ignore[attr-defined]
            "DELETE FROM attempts WHERE paper_id = ANY(%s) OR student_id = %s",
            (paper_ids, student_id),
        )
        conn.execute("DELETE FROM paper_pages WHERE paper_id = ANY(%s)", (paper_ids,))  # type: ignore[attr-defined]
        conn.execute("DELETE FROM papers WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    else:
        conn.execute("DELETE FROM attempts WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    evidence_ids = _purge_teaching(conn, student_id)
    _purge_mistakes(conn, student_id)
    _purge_portal(conn, student_id)
    for table in ("student_mastery_records", "report_publications", "paper_issue_batch_item", "student_create_key"):
        conn.execute(f"DELETE FROM {table} WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    _purge_import_summary(conn, student_id)
    conn.execute("DELETE FROM student_exam_scores WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    conn.execute("DELETE FROM student_report_reviews WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    conn.execute("DELETE FROM parent_share_links WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    conn.execute("DELETE FROM teacher_grants WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    conn.execute("DELETE FROM student_subjects WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    conn.execute("DELETE FROM student_enrollment_events WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    conn.execute("DELETE FROM students WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    dropped: list[str] = []
    for file_id in _unique(file_ids):
        removed = conn.execute(  # type: ignore[attr-defined]
            """
            DELETE FROM files
            WHERE file_id = %s
              AND NOT EXISTS (SELECT 1 FROM papers WHERE papers.file_id = files.file_id)
              AND NOT EXISTS (SELECT 1 FROM intake_page WHERE intake_page.file_id = files.file_id)
            """,
            (file_id,),
        )
        if getattr(removed, "rowcount", 0):
            dropped.append(file_id)
    return dropped + evidence_ids


def _purge_teaching(conn: object, student_id: str) -> list[str]:
    """Classroom photos have no files row. Their ids come only from the response."""
    rows = conn.execute(  # type: ignore[attr-defined]
        "SELECT evidence_file_id FROM classroom_responses WHERE student_id = %s AND evidence_file_id <> ''",
        (student_id,),
    ).fetchall()
    conn.execute("DELETE FROM classroom_responses WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    conn.execute("DELETE FROM teaching_attendance WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    conn.execute(  # type: ignore[attr-defined]
        "UPDATE teaching_courses SET student_ids = array_remove(student_ids, %s) WHERE %s = ANY(student_ids)",
        (student_id, student_id),
    )
    conn.execute(  # type: ignore[attr-defined]
        """
        UPDATE classroom_activities
        SET target_student_ids = array_remove(target_student_ids, %s)
        WHERE %s = ANY(target_student_ids)
        """,
        (student_id, student_id),
    )
    return _unique([str(row[0]) for row in rows])


def _purge_mistakes(conn: object, student_id: str) -> None:
    conn.execute(  # type: ignore[attr-defined]
        "DELETE FROM mistake_events WHERE mistake_id IN (SELECT mistake_id FROM mistake_records WHERE student_id = %s)",
        (student_id,),
    )
    conn.execute("DELETE FROM mistake_records WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]


def _purge_portal(conn: object, student_id: str) -> None:
    """The login goes with the student. A left-over user row could still sign in."""
    for table in ("student_review_events", "student_review_cards", "student_portal_grants"):
        conn.execute(f"DELETE FROM {table} WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    link = conn.execute(  # type: ignore[attr-defined]
        "DELETE FROM student_account_links WHERE student_id = %s RETURNING user_id",
        (student_id,),
    ).fetchone()
    if link is None:
        return
    conn.execute("DELETE FROM sessions WHERE user_id = %s", (link[0],))  # type: ignore[attr-defined]
    conn.execute("DELETE FROM users WHERE user_id = %s AND role = 'student'", (link[0],))  # type: ignore[attr-defined]


def _purge_import_summary(conn: object, student_id: str) -> None:
    """A stored import result repeats the names it created. It only serves a retry, so the row can go."""
    conn.execute(  # type: ignore[attr-defined]
        """
        DELETE FROM roster_import_apply AS saved
        USING students
        WHERE students.student_id = %s
          AND (
            strpos(saved.summary_json, to_json(students.student_id)::text) > 0
            OR strpos(saved.summary_json, to_json(students.external_id)::text) > 0
          )
        """,
        (student_id,),
    )


def _unique(values: list[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen

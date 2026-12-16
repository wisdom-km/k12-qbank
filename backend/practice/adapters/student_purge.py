"""Delete one student's practice rows on the caller's connection. No new transaction."""

from __future__ import annotations


def purge_student_sql(conn: object, student_id: str) -> list[str]:
    """Remove papers, photos, scores, and the student row. Return file ids whose bytes can go."""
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
    conn.execute("DELETE FROM classroom_responses WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
    conn.execute("DELETE FROM teaching_attendance WHERE student_id = %s", (student_id,))  # type: ignore[attr-defined]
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
    return dropped


def _unique(values: list[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen

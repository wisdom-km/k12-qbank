"""V001 is discovered, and the domain does not contain SQL."""

from __future__ import annotations

import unittest
from pathlib import Path

from backend.bootstrap.migrate import discover, sql_statements

ROOT = Path(__file__).resolve().parents[2]


class MigrationFilesTest(unittest.TestCase):
    def test_v001_has_up_and_down(self) -> None:
        found = discover(ROOT)
        self.assertEqual(
            [item.version for item in found],
            [
                "V001",
                "V002",
                "V003",
                "V004",
                "V005",
                "V006",
                "V007",
                "V008",
                "V009",
                "V010",
                "V011",
                "V012",
                "V013",
                "V014",
                "V015",
                "V016",
                "V017",
                "V018",
                "V019",
                "V020",
                "V021",
                "V022",
                "V023",
                "V024",
                "V025",
                "V026",
                "V027",
                "V028",
                "V029",
                "V030",
                "V031",
                "V032",
                "V033",
                "V034",
                "V035",
                "V036",
                "V037",
                "V038",
                "V039",
                "V040",
                "V041",
            ],
        )
        self.assertTrue(found[0].down.is_file())
        up = "\n".join(sql_statements(found[0].up.read_text(encoding="utf-8")))
        down = "\n".join(sql_statements(found[0].down.read_text(encoding="utf-8")))
        for name in ("users", "sessions", "students", "teacher_grants", "login_attempts", "audit_events"):
            self.assertIn(name, up)
            self.assertIn(name, down)
        self.assertIn("teacher_grants_one_active", up)
        self.assertIn("jsonb", up.lower())
        self.assertNotIn("schema_migrations", up)
        self.assertTrue(found[1].down.is_file())
        up2 = "\n".join(sql_statements(found[1].up.read_text(encoding="utf-8")))
        down2 = "\n".join(sql_statements(found[1].down.read_text(encoding="utf-8")))
        for name in ("approvals", "papers", "paper_pages", "attempts", "confirmations", "files"):
            self.assertIn(name, up2)
            self.assertIn(name, down2)
        self.assertIn("confirmations_slot_key", up2)
        self.assertNotIn("CREATE TABLE question_option", up2)
        self.assertNotIn("CREATE TABLE answer_version", up2)
        self.assertNotIn("knowledge_point", up2)
        self.assertNotIn("schema_migrations", up2)
        self.assertTrue(found[2].down.is_file())
        up3 = found[2].up.read_text(encoding="utf-8")
        down3 = found[2].down.read_text(encoding="utf-8")
        self.assertIn("must_change_password", up3)
        self.assertIn("DROP COLUMN must_change_password", down3)
        self.assertTrue(found[3].down.is_file())
        up4 = found[3].up.read_text(encoding="utf-8")
        down4 = found[3].down.read_text(encoding="utf-8")
        self.assertIn("CREATE TABLE questions", up4)
        self.assertIn("CREATE TABLE answers", up4)
        self.assertIn("DROP TABLE IF EXISTS answers", down4)
        self.assertIn("DROP TABLE IF EXISTS questions", down4)
        self.assertNotIn("schema_migrations", up4)
        self.assertTrue(found[4].down.is_file())
        up5 = found[4].up.read_text(encoding="utf-8")
        down5 = found[4].down.read_text(encoding="utf-8")
        for name in (
            "question_option",
            "sub_question",
            "question_asset",
            "answer_part",
            "answer_asset",
        ):
            self.assertIn(f"CREATE TABLE {name}", up5)
            self.assertIn(f"DROP TABLE IF EXISTS {name}", down5)
        self.assertIn("ALTER TABLE approvals ADD COLUMN type", up5)
        self.assertIn("DROP COLUMN IF EXISTS type", down5)
        self.assertNotIn("CREATE TABLE figure_geometry", up5)
        self.assertNotIn("CREATE TABLE answer_decision", up5)
        self.assertNotIn("schema_migrations", up5)
        self.assertNotIn("ALTER TABLE questions", up5)
        self.assertNotIn("ALTER TABLE answers", up5)
        self.assertTrue(found[5].down.is_file())
        up6 = found[5].up.read_text(encoding="utf-8")
        down6 = found[5].down.read_text(encoding="utf-8")
        self.assertIn("CREATE TABLE practice_item", up6)
        self.assertIn("order_no", up6)
        self.assertIn("DROP TABLE IF EXISTS practice_item", down6)
        self.assertNotIn("CREATE TABLE publication", up6)
        self.assertNotIn("ALTER TABLE papers", up6)
        self.assertNotIn("ALTER TABLE paper_pages", up6)
        self.assertNotIn("ALTER TABLE confirmations", up6)
        self.assertNotIn("schema_migrations", up6)
        self.assertTrue(found[6].down.is_file())
        up7 = found[6].up.read_text(encoding="utf-8")
        down7 = found[6].down.read_text(encoding="utf-8")
        self.assertIn("CREATE TABLE publication", up7)
        self.assertIn("AND NOT retired", up7)
        self.assertNotIn("CREATE TABLE publication_asset", up7)
        self.assertNotIn("ALTER TABLE papers", up7)
        self.assertNotIn("ALTER TABLE paper_pages", up7)
        self.assertNotIn("ALTER TABLE confirmations", up7)
        self.assertNotIn("ALTER TABLE practice_item", up7)
        self.assertNotIn("ALTER TABLE approvals", up7)
        insert = up7.split("INSERT INTO publication", 1)[1]
        self.assertNotIn("layout_template_id", insert)
        self.assertIn("DELETE FROM publication", down7)
        self.assertIn("DROP TABLE publication", down7)
        self.assertNotIn("schema_migrations", up7)
        self.assertTrue(found[7].down.is_file())
        up8 = found[7].up.read_text(encoding="utf-8")
        down8 = found[7].down.read_text(encoding="utf-8")
        self.assertIn("CREATE TABLE publication_asset", up8)
        self.assertIn("REFERENCES publication (publication_id)", up8)
        self.assertIn("pubasset-[0-9a-f]{16}", up8)
        self.assertIn("pubfile-[0-9a-f]{16}", up8)
        self.assertIn("UNIQUE (publication_id, checksum)", up8)
        up8_sql = "\n".join(sql_statements(up8))
        self.assertNotIn("pg_advisory", up8_sql)
        self.assertNotIn("schema_migrations", up8_sql)
        self.assertNotIn("ALTER TABLE papers", up8)
        self.assertNotIn("ALTER TABLE paper_pages", up8)
        self.assertNotIn("ALTER TABLE confirmations", up8)
        self.assertNotIn("ALTER TABLE practice_item", up8)
        self.assertNotIn("ALTER TABLE approvals", up8)
        self.assertNotIn("ALTER TABLE publication ", up8)
        down8_sql = "\n".join(sql_statements(down8))
        self.assertIn("DELETE FROM publication_asset", down8_sql)
        self.assertIn("DROP TABLE publication_asset", down8_sql)
        self.assertNotIn("DROP TABLE publication;", down8_sql)
        self.assertNotIn("schema_migrations", down8_sql)
        self.assertTrue(found[8].down.is_file())
        up9 = found[8].up.read_text(encoding="utf-8")
        down9 = found[8].down.read_text(encoding="utf-8")
        up9_sql = "\n".join(sql_statements(up9))
        down9_parts = sql_statements(down9)
        down9_sql = "\n".join(down9_parts)
        self.assertIn("DROP CONSTRAINT IF EXISTS publication_binding_unique", up9_sql)
        self.assertIn("CREATE UNIQUE INDEX IF NOT EXISTS publication_one_active", up9_sql)
        self.assertIn("ON publication (question_version_id, answer_version_id)", up9_sql)
        self.assertIn("WHERE status = 'active'", up9_sql)
        self.assertNotIn("pg_advisory", up9_sql)
        self.assertNotIn("schema_migrations", up9_sql)
        self.assertNotIn("UPDATE ", up9_sql)
        self.assertNotIn("DELETE ", up9_sql)
        self.assertEqual(len(down9_parts), 3)
        self.assertIn("DROP INDEX IF EXISTS publication_one_active", down9_sql)
        self.assertIn("RAISE EXCEPTION", down9_parts[1])
        self.assertIn("publication_binding_unique cannot be restored", down9_parts[1])
        self.assertIn("ADD CONSTRAINT publication_binding_unique", down9_sql)
        self.assertIn("UNIQUE (question_version_id, answer_version_id, status)", down9_sql)
        self.assertNotIn("schema_migrations", down9_sql)
        self.assertTrue(found[9].down.is_file())
        up10 = found[9].up.read_text(encoding="utf-8")
        down10 = found[9].down.read_text(encoding="utf-8")
        up10_sql = "\n".join(sql_statements(up10))
        down10_sql = "\n".join(sql_statements(down10))
        self.assertIn("ADD COLUMN external_id text", up10_sql)
        self.assertIn("students_external_id_key", up10_sql)
        self.assertIn("UNIQUE (external_id)", up10_sql)
        self.assertIn("synth-", up10_sql)
        self.assertIn("ALTER COLUMN name DROP NOT NULL", up10_sql)
        self.assertNotIn("pg_advisory", up10_sql)
        self.assertNotIn("schema_migrations", up10_sql)
        self.assertIn("Stored external_id values are discarded", down10)
        self.assertIn("SET name = ''", down10_sql)
        self.assertIn("ALTER COLUMN name SET NOT NULL", down10_sql)
        self.assertIn("DROP COLUMN IF EXISTS external_id", down10_sql)
        self.assertNotIn("pg_advisory", down10_sql)
        self.assertNotIn("schema_migrations", down10_sql)
        self.assertTrue(found[10].down.is_file())
        up11 = found[10].up.read_text(encoding="utf-8")
        down11 = found[10].down.read_text(encoding="utf-8")
        up11_sql = "\n".join(sql_statements(up11))
        down11_sql = "\n".join(sql_statements(down11))
        self.assertIn("ADD COLUMN qr_printed boolean", up11_sql)
        self.assertIn("ADD COLUMN printed_external_id text", up11_sql)
        self.assertIn("ADD COLUMN stem_text text", up11_sql)
        self.assertIn("ADD COLUMN answer_text text", up11_sql)
        self.assertNotIn("pg_advisory", up11_sql)
        self.assertNotIn("schema_migrations", up11_sql)
        self.assertIn("DROP COLUMN IF EXISTS answer_text", down11_sql)
        self.assertIn("DROP COLUMN IF EXISTS stem_text", down11_sql)
        self.assertIn("DROP COLUMN IF EXISTS printed_external_id", down11_sql)
        self.assertIn("DROP COLUMN IF EXISTS qr_printed", down11_sql)
        self.assertNotIn("pg_advisory", down11_sql)
        self.assertNotIn("schema_migrations", down11_sql)
        self.assertTrue(found[11].down.is_file())
        up12 = found[11].up.read_text(encoding="utf-8")
        down12 = found[11].down.read_text(encoding="utf-8")
        up12_sql = "\n".join(sql_statements(up12))
        down12_sql = "\n".join(sql_statements(down12))
        self.assertIn("ADD COLUMN slots_per_page integer NOT NULL DEFAULT 1", up12_sql)
        self.assertIn("ADD COLUMN page_no integer NOT NULL DEFAULT 1", up12_sql)
        self.assertIn("ADD COLUMN slot_no integer NOT NULL DEFAULT 1", up12_sql)
        self.assertIn("ADD COLUMN slot_span integer NOT NULL DEFAULT 1", up12_sql)
        self.assertIn("ADD COLUMN option_text text NOT NULL DEFAULT ''", up12_sql)
        self.assertNotIn("UPDATE ", up12_sql)
        self.assertNotIn("pg_advisory", up12_sql)
        self.assertNotIn("schema_migrations", up12_sql)
        self.assertIn("DROP COLUMN IF EXISTS slots_per_page", down12_sql)
        self.assertIn("DROP COLUMN IF EXISTS option_text", down12_sql)
        self.assertNotIn("pg_advisory", down12_sql)
        self.assertNotIn("schema_migrations", down12_sql)
        self.assertTrue(found[12].down.is_file())
        up13 = found[12].up.read_text(encoding="utf-8")
        down13 = found[12].down.read_text(encoding="utf-8")
        up13_sql = "\n".join(sql_statements(up13))
        down13_sql = "\n".join(sql_statements(down13))
        self.assertIn("ADD COLUMN answer_space text", up13_sql)
        self.assertIn("approvals_answer_space_value", up13_sql)
        self.assertIn("ADD COLUMN layout_kind text NOT NULL DEFAULT 'slots'", up13_sql)
        self.assertIn("ADD COLUMN layout_params text", up13_sql)
        self.assertIn("ADD COLUMN placed_lines text", up13_sql)
        self.assertIn("CREATE TABLE practice_item_box", up13_sql)
        self.assertIn("ON DELETE CASCADE", up13_sql)
        self.assertNotIn("UPDATE ", up13_sql)
        self.assertNotIn("pg_advisory", up13_sql)
        self.assertNotIn("schema_migrations", up13_sql)
        self.assertIn("DROP TABLE IF EXISTS practice_item_box", down13_sql)
        self.assertIn("DROP CONSTRAINT IF EXISTS papers_layout_kind_value", down13_sql)
        self.assertIn("DROP CONSTRAINT IF EXISTS approvals_answer_space_value", down13_sql)
        self.assertIn("DROP COLUMN IF EXISTS answer_space", down13_sql)
        self.assertIn("DROP COLUMN IF EXISTS layout_kind", down13_sql)
        self.assertIn("DROP COLUMN IF EXISTS placed_lines", down13_sql)
        self.assertNotIn("UPDATE ", down13_sql)
        self.assertNotIn("pg_advisory", down13_sql)
        self.assertNotIn("schema_migrations", down13_sql)
        self.assertTrue(found[13].down.is_file())
        up14 = found[13].up.read_text(encoding="utf-8")
        down14 = found[13].down.read_text(encoding="utf-8")
        up14_sql = "\n".join(sql_statements(up14))
        down14_sql = "\n".join(sql_statements(down14))
        self.assertIn("CREATE TABLE intake_page", up14_sql)
        self.assertIn("files_purpose_known", up14_sql)
        self.assertIn("purpose IN ('page', 'intake')", up14_sql)
        self.assertIn("ADD COLUMN issued_on date", up14_sql)
        self.assertIn("intake_page_current", up14_sql)
        self.assertIn("superseded_at IS NULL", up14_sql)
        self.assertNotIn("UPDATE ", up14_sql)
        self.assertNotIn("pg_advisory", up14_sql)
        self.assertNotIn("schema_migrations", up14_sql)
        self.assertIn("DROP TABLE IF EXISTS intake_page", down14_sql)
        self.assertIn("DROP CONSTRAINT IF EXISTS files_purpose_known", down14_sql)
        self.assertIn("DROP COLUMN IF EXISTS issued_on", down14_sql)
        self.assertNotIn("UPDATE ", down14_sql)
        self.assertNotIn("pg_advisory", down14_sql)
        self.assertNotIn("schema_migrations", down14_sql)
        up17 = found[16].up.read_text(encoding="utf-8")
        down17 = found[16].down.read_text(encoding="utf-8")
        up17_sql = "\n".join(sql_statements(up17))
        down17_sql = "\n".join(sql_statements(down17))
        self.assertIn("CREATE TABLE teacher_decision", up17_sql)
        self.assertIn("teacher_decision_current", up17_sql)
        self.assertIn("voided_at IS NULL", up17_sql)
        self.assertNotIn("UPDATE ", up17_sql)
        self.assertNotIn("schema_migrations", up17_sql)
        self.assertIn("DROP TABLE IF EXISTS teacher_decision", down17_sql)
        self.assertNotIn("UPDATE ", down17_sql)
        self.assertNotIn("pg_advisory", down17_sql)
        self.assertNotIn("schema_migrations", down17_sql)
        up18 = found[17].up.read_text(encoding="utf-8")
        down18 = found[17].down.read_text(encoding="utf-8")
        up18_sql = "\n".join(sql_statements(up18))
        down18_sql = "\n".join(sql_statements(down18))
        self.assertIn("CREATE TABLE book", up18_sql)
        self.assertIn("CREATE TABLE book_lesson", up18_sql)
        self.assertIn("ADD COLUMN book_id", up18_sql)
        self.assertIn("ADD COLUMN pdf_page", up18_sql)
        self.assertNotIn("UPDATE ", up18_sql)
        self.assertNotIn("pg_advisory", up18_sql)
        self.assertNotIn("schema_migrations", up18_sql)
        self.assertIn("DROP TABLE IF EXISTS book_lesson", down18_sql)
        self.assertIn("DROP TABLE IF EXISTS book", down18_sql)
        self.assertIn("DROP COLUMN IF EXISTS book_id", down18_sql)
        self.assertIn("DROP COLUMN IF EXISTS pdf_page", down18_sql)
        self.assertNotIn("UPDATE ", down18_sql)
        self.assertNotIn("pg_advisory", down18_sql)
        self.assertNotIn("schema_migrations", down18_sql)
        sample = "DO $$\nBEGIN\n    RAISE EXCEPTION 'keep; this';\nEND\n$$;\nSELECT 1;\n"
        parts = sql_statements(sample)
        self.assertEqual(len(parts), 2)
        self.assertIn("keep; this", parts[0])
        self.assertEqual(parts[1], "SELECT 1")

    def test_domain_and_application_do_not_import_the_driver(self) -> None:
        base = ROOT / "backend" / "identity"
        for folder in ("domain", "application"):
            for path in (base / folder).rglob("*.py"):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("psycopg", text)
                self.assertNotIn("INSERT ", text)
                self.assertNotIn("SELECT ", text)

    def test_v019_adds_a_nullable_source_without_a_lock(self) -> None:
        found = discover(ROOT)
        item = next(row for row in found if row.version == "V019")
        up = "\n".join(sql_statements(item.up.read_text(encoding="utf-8")))
        down = "\n".join(sql_statements(item.down.read_text(encoding="utf-8")))
        self.assertIn("ADD COLUMN source_paper_id text NULL", up)
        self.assertNotIn("REFERENCES", up)
        self.assertNotIn("schema_migrations", up)
        self.assertNotIn("pg_advisory", up)
        self.assertIn("DROP COLUMN IF EXISTS source_paper_id", down)
        self.assertNotIn("schema_migrations", down)

    def test_v020_adds_nullable_archived_at_without_a_lock(self) -> None:
        found = discover(ROOT)
        item = next(row for row in found if row.version == "V020")
        up = "\n".join(sql_statements(item.up.read_text(encoding="utf-8")))
        down = "\n".join(sql_statements(item.down.read_text(encoding="utf-8")))
        self.assertIn("ADD COLUMN archived_at timestamptz NULL", up)
        self.assertNotIn("REFERENCES", up)
        self.assertNotIn("UPDATE ", up)
        self.assertNotIn("schema_migrations", up)
        self.assertNotIn("pg_advisory", up)
        self.assertIn("DROP COLUMN IF EXISTS archived_at", down)
        self.assertNotIn("schema_migrations", down)

    def test_v021_creates_layout_tables_without_a_foreign_key(self) -> None:
        found = discover(ROOT)
        item = next(row for row in found if row.version == "V021")
        up = "\n".join(sql_statements(item.up.read_text(encoding="utf-8")))
        down = item.down.read_text(encoding="utf-8")
        self.assertIn("CREATE TABLE paper_layout_template", up)
        self.assertIn("CREATE TABLE question_layout_override", up)
        self.assertIn("paper_layout_template_one_default", up)
        self.assertIn("WHERE is_default", up)
        self.assertNotIn("REFERENCES", up)
        self.assertNotIn("schema_migrations", up)
        self.assertNotIn("pg_advisory", up)
        self.assertLess(down.find("question_layout_override"), down.find("paper_layout_template"))
        self.assertIn("DROP TABLE IF EXISTS question_layout_override", down)
        self.assertIn("DROP TABLE IF EXISTS paper_layout_template", down)
        self.assertNotIn("schema_migrations", down)

    def test_v022_adds_nullable_answer_style_without_a_lock(self) -> None:
        found = discover(ROOT)
        item = next(row for row in found if row.version == "V022")
        up = "\n".join(sql_statements(item.up.read_text(encoding="utf-8")))
        down = "\n".join(sql_statements(item.down.read_text(encoding="utf-8")))
        self.assertIn("ADD COLUMN answer_style text NULL", up)
        self.assertIn("answer_style IN ('auto', 'inline', 'box')", up)
        self.assertNotIn("REFERENCES", up)
        self.assertNotIn("UPDATE ", up)
        self.assertNotIn("schema_migrations", up)
        self.assertNotIn("pg_advisory", up)
        self.assertIn("DROP COLUMN IF EXISTS answer_style", down)
        self.assertNotIn("schema_migrations", down)

    def test_v023_creates_one_institution_row_without_a_lock(self) -> None:
        found = discover(ROOT)
        item = next(row for row in found if row.version == "V023")
        up = "\n".join(sql_statements(item.up.read_text(encoding="utf-8")))
        down = "\n".join(sql_statements(item.down.read_text(encoding="utf-8")))
        self.assertIn("CREATE TABLE IF NOT EXISTS institution_settings", up)
        self.assertIn("CHECK (id = 1)", up)
        self.assertIn("image/webp", up)
        self.assertNotIn("REFERENCES", up)
        self.assertNotIn("schema_migrations", up)
        self.assertNotIn("pg_advisory", up)
        self.assertIn("DROP TABLE IF EXISTS institution_settings", down)
        self.assertNotIn("schema_migrations", down)

    def test_v024_adds_optional_class_name_without_a_lock(self) -> None:
        found = discover(ROOT)
        item = next(row for row in found if row.version == "V024")
        up = "\n".join(sql_statements(item.up.read_text(encoding="utf-8")))
        down = "\n".join(sql_statements(item.down.read_text(encoding="utf-8")))
        self.assertIn("ADD COLUMN IF NOT EXISTS class_name text NOT NULL DEFAULT ''", up)
        self.assertNotIn("REFERENCES", up)
        self.assertNotIn("schema_migrations", up)
        self.assertNotIn("pg_advisory", up)
        self.assertIn("DROP COLUMN IF EXISTS class_name", down)
        self.assertNotIn("schema_migrations", down)

    def test_v025_creates_score_and_review_tables_without_a_lock(self) -> None:
        found = discover(ROOT)
        item = next(row for row in found if row.version == "V025")
        up = "\n".join(sql_statements(item.up.read_text(encoding="utf-8")))
        down = "\n".join(sql_statements(item.down.read_text(encoding="utf-8")))
        self.assertIn("CREATE TABLE IF NOT EXISTS student_exam_scores", up)
        self.assertIn("CREATE TABLE IF NOT EXISTS student_report_reviews", up)
        self.assertIn("PRIMARY KEY (student_id, subject_id)", up)
        self.assertIn("source IN ('institution', 'school')", up)
        self.assertNotIn("REFERENCES", up)
        self.assertNotIn("schema_migrations", up)
        self.assertNotIn("pg_advisory", up)
        self.assertIn("DROP TABLE IF EXISTS student_report_reviews", down)
        self.assertIn("DROP TABLE IF EXISTS student_exam_scores", down)
        self.assertNotIn("schema_migrations", down)

    def test_v026_creates_ai_slots_without_a_lock(self) -> None:
        found = discover(ROOT)
        item = next(row for row in found if row.version == "V026")
        up = "\n".join(sql_statements(item.up.read_text(encoding="utf-8")))
        down = "\n".join(sql_statements(item.down.read_text(encoding="utf-8")))
        self.assertIn("CREATE TABLE IF NOT EXISTS ai_slot_configs", up)
        self.assertIn("vision_grading", up)
        self.assertIn("tutor_chat", up)
        self.assertIn("api_key_ciphertext", up)
        self.assertNotIn("REFERENCES", up)
        self.assertNotIn("schema_migrations", up)
        self.assertNotIn("pg_advisory", up)
        self.assertIn("DROP TABLE IF EXISTS ai_slot_configs", down)
        self.assertNotIn("schema_migrations", down)

    def test_v027_adds_enrollment_and_snapshots_without_a_lock(self) -> None:
        found = discover(ROOT)
        item = next(row for row in found if row.version == "V027")
        up = "\n".join(sql_statements(item.up.read_text(encoding="utf-8")))
        down = "\n".join(sql_statements(item.down.read_text(encoding="utf-8")))
        self.assertIn("enabled_subjects", up)
        self.assertIn("max_grade_code IN (6, 9, 12)", up)
        self.assertIn("student_roster_scope IN ('none', 'own', 'school')", up)
        self.assertIn("CREATE TABLE student_subjects", up)
        self.assertIn("CREATE TABLE student_enrollment_events", up)
        self.assertIn("paper_title", up)
        self.assertIn("grade_snapshot", up)
        self.assertNotIn("REFERENCES", up)
        self.assertNotIn("schema_migrations", up)
        self.assertNotIn("pg_advisory", up)
        self.assertIn("DROP TABLE IF EXISTS student_enrollment_events", down)
        self.assertIn("DROP TABLE IF EXISTS student_subjects", down)
        self.assertIn("DROP COLUMN IF EXISTS paper_title", down)
        self.assertNotIn("schema_migrations", down)

    def test_v039_creates_student_portal_tables_without_a_foreign_key(self) -> None:
        found = discover(ROOT)
        item = next(row for row in found if row.version == "V039")
        up = "\n".join(sql_statements(item.up.read_text(encoding="utf-8")))
        down = "\n".join(sql_statements(item.down.read_text(encoding="utf-8")))
        for name in (
            "student_account_links",
            "student_portal_grants",
            "student_review_cards",
            "student_review_events",
        ):
            self.assertIn(name, up)
            self.assertIn(name, down)
        self.assertIn("'student'", up)
        self.assertNotIn("REFERENCES", up)
        self.assertNotIn("schema_migrations", up)
        self.assertNotIn("schema_migrations", down)

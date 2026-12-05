import { useState } from "react";
import { StudentList } from "./admin_people.jsx";
import { StudentCreateForm } from "./student_create_form.jsx";
import { btnOutline, btnPrimary, card } from "./ui_tone.js";

export function AdminRoster({ activeRows, archivedRows, onCreate, onArchive, onSave, onReactivate, onEvents }) {
  const [tab, setTab] = useState("active");
  const rows = tab === "archived" ? archivedRows : activeRows;

  return (
    <section className={card}>
      <h2 className="font-headline text-headline-md">学生</h2>
      <StudentCreateForm onCreate={onCreate} submitLabel="创建学生" />
      <div className="flex flex-wrap gap-gutter-sm" role="tablist" aria-label="学生学籍">
        <button type="button" className={tab === "active" ? btnPrimary : btnOutline} aria-pressed={tab === "active"} onClick={() => setTab("active")}>在读</button>
        <button type="button" className={tab === "archived" ? btnPrimary : btnOutline} aria-pressed={tab === "archived"} onClick={() => setTab("archived")}>已休学归档</button>
      </div>
      <StudentList
        rows={rows || []}
        archived={tab === "archived"}
        onArchive={onArchive}
        onSave={onSave}
        onReactivate={onReactivate}
        onEvents={onEvents}
      />
    </section>
  );
}

import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AdminStudentAccounts } from "../src/admin_student_accounts.jsx";

const students = Array.from({ length: 23 }, (_, index) => ({
  student_id: "s" + index,
  external_id: "n03-" + index,
  name: "合成" + index,
  grade_label: "七年级",
  class_name: index < 22 ? "1班" : "2班",
}));
let accounts;
let sent;
let failAt;
let root;

function reply(status, body) {
  return { ok: status < 300, status, headers: { get: () => null }, text: async () => JSON.stringify(body) };
}

async function settle(ready) {
  for (let turn = 0; turn < 50; turn += 1) {
    if (ready()) return;
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 5));
    });
  }
  throw new Error(document.body.textContent);
}

async function choose(value) {
  const node = document.querySelector("[name=account-group]");
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set.call(node, value);
    node.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

const click = (selector) => act(async () => document.querySelector(selector).click());

describe("student accounts for a class", () => {
  beforeEach(async () => {
    accounts = [{ student_id: "s0", username: "n03-0", status: "active" }];
    sent = [];
    failAt = 0;
    vi.stubGlobal("confirm", vi.fn(() => true));
    vi.stubGlobal("fetch", vi.fn(async (path, options) => {
      if (String(path) === "/api/admin/student-accounts") return reply(200, { accounts });
      if (String(path) !== "/api/admin/student-accounts/batch") return reply(200, {});
      const body = JSON.parse(options.body);
      sent.push(body);
      if (sent.length === failAt) return reply(500, { code: "internal", message: "服务器出错" });
      const rows = body.student_ids.map((id) => ({ student_id: id, result: "issued", username: "n03-" + id.slice(1), password: "pw-" + id }));
      accounts = accounts.concat(rows.map((row) => ({ student_id: row.student_id, username: row.username, status: "active" })));
      return reply(200, { rows });
    }));
    const host = document.createElement("div");
    document.body.appendChild(host);
    root = createRoot(host);
    await act(async () => root.render(<AdminStudentAccounts students={students} />));
    await settle(() => document.querySelector("[name=account-group]"));
  });

  afterEach(() => {
    act(() => root.unmount());
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("picks the students without a login when a class is chosen, and issues them in small requests", async () => {
    expect(document.getElementById("accounts-issue").disabled).toBe(true);
    await choose("七年级 1班");
    expect(document.getElementById("accounts-issue").textContent).toContain("给 21 名学生发账号");
    expect(document.querySelector('[data-account-student="s0"]').checked).toBe(false);
    await click("#accounts-issue");
    await settle(() => document.querySelector(".print-sheet"));
    expect(sent.map((body) => [body.mode, body.student_ids.length])).toEqual([["issue", 20], ["issue", 1]]);
    const sheet = document.querySelector(".print-sheet");
    expect(sheet.querySelectorAll(".print-slip").length).toBe(21);
    expect(sheet.textContent).toContain("pw-s1");
    expect(sheet.textContent).toContain("只能在本机打开");
  });

  it("forgets the passwords once the sheet is closed, and asks first", async () => {
    await choose("七年级 2班");
    await click("#accounts-issue");
    await settle(() => document.querySelector(".print-sheet"));
    const close = () => [...document.querySelectorAll(".print-sheet button")].find((node) => node.textContent === "关闭").click();
    window.confirm.mockReturnValueOnce(false);
    await act(async () => close());
    expect(document.body.textContent).toContain("pw-s22");
    await act(async () => close());
    expect(document.body.textContent).not.toContain("pw-s22");
    expect(document.body.classList.contains("has-print-sheet")).toBe(false);
    expect(document.body.textContent).toContain("都有账号了");
  });

  it("keeps the finished passwords when a later request fails", async () => {
    failAt = 2;
    await choose("七年级 1班");
    await click("#accounts-issue");
    await settle(() => document.querySelector(".print-sheet"));
    expect(document.querySelectorAll(".print-slip").length).toBe(20);
    expect(document.querySelector('[role="alert"]').textContent).toContain("可以再发一次");
  });

  it("asks before replacing passwords", async () => {
    await click('[data-account-student="s0"]');
    window.confirm.mockReturnValueOnce(false);
    await click("#accounts-reset");
    expect(sent).toEqual([]);
    await click("#accounts-reset");
    await settle(() => sent.length === 1);
    expect(sent[0]).toEqual({ student_ids: ["s0"], mode: "reset" });
  });
});

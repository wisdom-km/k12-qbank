import { createRoot } from "react-dom/client";
import { act } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { UpkeepBanner, UpkeepCard } from "../src/upkeep.jsx";

const fine = { last_backup_at: "2026-12-26T02:00:00+00:00", days_since_backup: 1, remind_backup: false, free_bytes: 113 * 1024 ** 3, low_space: false, low_free_bytes: null };
let root;

async function show(node) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  await act(async () => root.render(node));
  await act(async () => new Promise((resolve) => setTimeout(resolve, 5)));
  return host;
}

describe("backup and disk reminder", () => {
  afterEach(async () => {
    if (root) await act(async () => root.unmount());
    root = null;
    document.body.innerHTML = "";
  });

  it("stays away while everything is fine", async () => {
    const host = await show(<UpkeepBanner call={async () => fine} onOpen={() => {}} />);
    expect(host.textContent).toBe("");
  });

  it("says what is wrong and opens the instructions", async () => {
    const onOpen = vi.fn();
    const row = { ...fine, days_since_backup: 9, remind_backup: true, low_space: true, low_free_bytes: 6 * 1024 ** 3 };
    const host = await show(<UpkeepBanner call={async () => row} onOpen={onOpen} />);
    expect(host.textContent).toContain("已经 9 天没有备份了");
    expect(host.textContent).toContain("只剩 6");
    await act(async () => host.querySelector("[data-upkeep-open]").click());
    expect(onOpen).toHaveBeenCalledTimes(1);
  });

  it("tells a first backup from a late one", async () => {
    const host = await show(<UpkeepBanner call={async () => ({ ...fine, last_backup_at: null, days_since_backup: null, remind_backup: true })} />);
    expect(host.textContent).toContain("还没有做过备份");
  });

  it("shows how to back up, and never invents a number", async () => {
    const host = await show(<UpkeepCard call={async () => ({ ...fine, last_backup_at: null, days_since_backup: null, free_bytes: null })} />);
    expect(host.textContent).toContain("backup_trial.cmd");
    expect(host.textContent).toContain("还没有记录");
    expect(host.textContent).toContain("备份一次后显示");
    await act(async () => root.unmount());
    const failed = await show(<UpkeepCard call={async () => { throw new Error("down"); }} />);
    expect(failed.querySelector("[role=alert]")).not.toBeNull();
  });
});

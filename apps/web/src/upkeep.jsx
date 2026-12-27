/** Backup and disk space. The banner stays away until something needs doing. */

import { useEffect, useState } from "react";
import { call as apiCall } from "./auth.js";
import { formatBeijingTime, formatBytes } from "./time_format.js";
import { btnOutline, card } from "./ui_tone.js";

function useUpkeep(call) {
  const [state, setState] = useState({ row: null, failed: false });
  useEffect(() => {
    let live = true;
    call("/api/admin/upkeep").then(
      (body) => live && setState({ row: body && typeof body.remind_backup === "boolean" ? body : null, failed: false }),
      () => live && setState({ row: null, failed: true }),
    );
    return () => {
      live = false;
    };
  }, [call]);
  return state;
}

export function upkeepMessages(row) {
  const lines = [];
  if (row.low_space) lines.push("电脑空间快不够了，只剩 " + formatBytes(row.low_free_bytes) + "。空间用完后，照片和卷面会存不进去。");
  if (row.remind_backup) lines.push(row.last_backup_at ? "已经 " + row.days_since_backup + " 天没有备份了。" : "还没有做过备份。电脑坏了，学生的卷和成绩就找不回来。");
  return lines;
}

export function UpkeepBanner({ call = apiCall, onOpen }) {
  const { row } = useUpkeep(call);
  const lines = row ? upkeepMessages(row) : [];
  if (!lines.length) return null;
  return (
    <section className={card} role="status" aria-label="需要处理">
      <div className="flex flex-wrap items-center justify-between gap-gutter-md">
        <div className="min-w-0">
          {lines.map((line) => <p key={line} className="font-body text-body-lg m-0">{line}</p>)}
        </div>
        {onOpen ? <button type="button" className={btnOutline} data-upkeep-open onClick={onOpen}>查看怎么做</button> : null}
      </div>
    </section>
  );
}

export function UpkeepCard({ call = apiCall }) {
  const { row, failed } = useUpkeep(call);
  return (
    <section className={card} aria-label="备份与空间">
      <h2 className="font-headline text-headline-md">备份与空间</h2>
      {failed ? <p className="font-body text-body-md text-light-error m-0" role="alert">暂时读不到备份情况，刷新页面再试。</p> : null}
      {row ? (
        <dl className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm m-0">
          <div>
            <dt className="font-label text-label-md text-light-on-surface-variant">上次备份</dt>
            <dd className="font-body text-body-lg m-0">{row.last_backup_at ? formatBeijingTime(row.last_backup_at) + (row.days_since_backup ? "，" + row.days_since_backup + " 天前" : "") : "还没有记录"}</dd>
          </div>
          <div>
            <dt className="font-label text-label-md text-light-on-surface-variant">电脑剩余空间</dt>
            <dd className="font-body text-body-lg m-0">{row.free_bytes === null ? "备份一次后显示" : formatBytes(row.free_bytes) + "（上次备份时）"}</dd>
          </div>
        </dl>
      ) : null}
      {row && row.low_space ? <p className="font-body text-body-md m-0">空间不够时，先把旧的备份文件移到移动硬盘，再备份一次，这里的数字会更新。</p> : null}
      <p className="font-body text-body-md text-light-on-surface-variant m-0">在运行系统的电脑上，双击 <span className="font-mono">scripts\backup_trial.cmd</span>，输入两次备份口令。网站照常使用。请把备份文件再存一份到别的电脑或移动硬盘，口令另外保管，忘了就打不开。</p>
    </section>
  );
}

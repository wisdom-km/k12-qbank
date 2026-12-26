import { moveDown, moveUp, pinTop, stemPreview } from "./basket_order.js";
import { difficultyLabel, typeLabel } from "./catalog_search.js";
import { Icon } from "./icons.jsx";

const orderButton = "inline-flex items-center justify-center min-h-11 min-w-9 rounded text-light-on-surface-variant hover:bg-light-surface-container disabled:opacity-30";

export function BasketQueue({ chosen, items, onChange, onRemove }) {
  return (
    <ul className="list-none p-0 m-0 min-w-0 rounded-md border border-light-outline-variant bg-light-surface-container-lowest divide-y divide-light-outline-variant" aria-label="出卷队列">
      {(chosen || []).map((id, index) => {
        const row = (items || []).find((item) => item.question_version_id === id);
        const first = index === 0;
        const last = index === chosen.length - 1;
        const kind = typeLabel(row || {});
        const level = difficultyLabel(row && row.difficulty);
        return (
          <li key={id} className="flex items-center gap-gutter-xs min-w-0 pl-gutter-sm">
            <span className="w-5 shrink-0 font-label text-label-md text-light-on-surface-variant tabular-nums">{index + 1}</span>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-body text-body-md">{stemPreview(row, id)}</span>
              {kind || level ? <span className="block font-body text-body-sm text-light-on-surface-variant">{[kind, level].filter(Boolean).join(" · ")}</span> : null}
            </span>
            <span className="flex shrink-0">
              <button type="button" className={orderButton} aria-label="置顶" disabled={first} onClick={() => onChange(pinTop(chosen, id))}><Icon name="pin" /></button>
              <button type="button" className={orderButton} aria-label="上移" disabled={first} onClick={() => onChange(moveUp(chosen, id))}><Icon name="arrow-up" /></button>
              <button type="button" className={orderButton} aria-label="下移" disabled={last} onClick={() => onChange(moveDown(chosen, id))}><Icon name="arrow-down" /></button>
              <button type="button" className={orderButton} aria-label="移除" onClick={() => onRemove(id)}><Icon name="close" /></button>
            </span>
          </li>
        );
      })}
    </ul>
  );
}

import { moveDown, moveUp, pinTop, stemPreview } from "./basket_order.js";
import { difficultyLabel, typeLabel } from "./catalog_search.js";
import { Icon } from "./icons.jsx";

const orderButton = "inline-flex items-center justify-center gap-0.5 min-h-11 min-w-11 px-gutter-xs rounded-md border border-light-outline-variant bg-light-surface-container-lowest font-label text-label-sm disabled:opacity-40";

export function BasketQueue({ chosen, items, onChange, onRemove }) {
  return (
    <ul className="flex flex-col gap-gutter-xs list-none p-0 m-0 min-w-0" aria-label="出卷队列">
      {(chosen || []).map((id, index) => {
        const row = (items || []).find((item) => item.question_version_id === id);
        const first = index === 0;
        const last = index === chosen.length - 1;
        const kind = typeLabel(row || {});
        const level = difficultyLabel(row && row.difficulty);
        return (
          <li key={id} className="flex flex-col gap-1 min-w-0 p-gutter-xs rounded-md border border-light-outline-variant bg-light-surface-container-lowest">
            <div className="flex items-start justify-between gap-gutter-xs min-w-0">
              <p className="font-label text-label-md m-0">第 {index + 1} 题</p>
              <span className="inline-flex flex-wrap gap-1">
                {kind ? <span className="font-label text-label-sm text-light-on-surface-variant">{kind}</span> : null}
                {level ? <span className="font-label text-label-sm text-light-on-surface-variant">{level}</span> : null}
              </span>
            </div>
            <p className="font-body text-body-md m-0 truncate">{stemPreview(row, id)}</p>
            <div className="flex flex-wrap gap-1">
              <button type="button" className={orderButton} aria-label="置顶" disabled={first} onClick={() => onChange(pinTop(chosen, id))}>
                <Icon name="pin" />置顶
              </button>
              <button type="button" className={orderButton} aria-label="上移" disabled={first} onClick={() => onChange(moveUp(chosen, id))}>
                <Icon name="arrow-up" />上移
              </button>
              <button type="button" className={orderButton} aria-label="下移" disabled={last} onClick={() => onChange(moveDown(chosen, id))}>
                <Icon name="arrow-down" />下移
              </button>
              <button type="button" className={orderButton} aria-label="移除" onClick={() => onRemove(id)}>
                <Icon name="close" />移除
              </button>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

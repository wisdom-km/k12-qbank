const shell = "w-full min-w-0 flex flex-wrap items-center gap-2 p-3 rounded bg-light-surface-container-low border border-light-outline-variant";
const onClass = "px-4 py-1.5 rounded-full font-label text-label-lg bg-light-primary text-light-on-primary";
const offClass = "px-4 py-1.5 rounded-full font-label text-label-lg bg-light-surface-container-lowest text-light-on-surface-variant border border-light-outline-variant";
const quiet = "px-2 py-1 rounded font-label text-label-sm text-light-primary";

export function SubjectPicker({ subjects, value, onChange, multiple = true, label = "学科", showActions = false }) {
  const selected = Array.isArray(value) ? value : [];
  const rows = Array.isArray(subjects) ? subjects : [];

  function toggle(id) {
    if (!multiple) {
      onChange(selected[0] === id ? [] : [id]);
      return;
    }
    onChange(selected.includes(id) ? selected.filter((item) => item !== id) : selected.concat(id));
  }

  function fill(next) {
    onChange(multiple ? next : next.slice(0, 1));
  }

  return (
    <div className="w-full min-w-0 flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-label text-label-md text-light-on-surface">{label}</span>
        <span className="font-label text-label-sm text-light-on-surface-variant">已选 {selected.length} 科</span>
      </div>
      <div className={shell} role="group" aria-label={label}>
        {rows.map((row) => {
          const pressed = selected.includes(row.id);
          return (
            <button key={row.id} type="button" aria-pressed={pressed} aria-label={label + " " + row.label} className={pressed ? onClass : offClass} onClick={() => toggle(row.id)}>
              {row.label}
            </button>
          );
        })}
      </div>
      {showActions ? (
        <div className="flex items-center gap-2">
          <button type="button" className={quiet} onClick={() => fill(rows.map((row) => row.id))}>全选</button>
          <button type="button" className={quiet} onClick={() => fill([])}>清空</button>
        </div>
      ) : null}
    </div>
  );
}

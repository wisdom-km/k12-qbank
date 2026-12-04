import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

export function ShellNav({ label, children }) {
  const [node, setNode] = useState(null);
  useEffect(() => {
    setNode(document.getElementById("shell-nav-slot"));
  }, []);
  const nav = (
    <nav className="flex flex-col gap-gutter-xs" aria-label={label}>
      {children}
    </nav>
  );
  if (!node) return nav;
  return createPortal(nav, node);
}

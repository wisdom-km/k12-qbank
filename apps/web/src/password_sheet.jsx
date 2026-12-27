import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { getBranding, subscribeBranding } from "./branding.js";
import { Icon } from "./icons.jsx";
import { btnPrimary, btnText, field } from "./ui_tone.js";

/** Passwords live in this component only. Closing it is the end of them. */
export function PasswordSheet({ slips, onClose }) {
  const brand = useSyncExternalStore(subscribeBranding, getBranding, getBranding);
  const [address, setAddress] = useState(() => window.location.origin + "/login");
  const heading = useRef(null);
  const local = /\/\/(localhost|127\.|\[::1\])/.test(address);

  useEffect(() => {
    const warn = (event) => {
      event.preventDefault();
      event.returnValue = "";
    };
    document.body.classList.add("has-print-sheet");
    window.addEventListener("beforeunload", warn);
    if (heading.current) heading.current.focus();
    return () => {
      document.body.classList.remove("has-print-sheet");
      window.removeEventListener("beforeunload", warn);
    };
  }, []);

  function close() {
    if (window.confirm("关闭后，这些密码不会再显示。确定已经打印或记下了？")) onClose();
  }

  return createPortal(
    <div className="print-sheet fixed inset-0 z-50 overflow-y-auto bg-light-surface" role="dialog" aria-modal="true" aria-label="密码单">
      <div className="mx-auto max-w-4xl p-gutter-lg flex flex-col gap-gutter-md">
        <div className="print-hide flex flex-col gap-gutter-md">
          <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
            <h2 ref={heading} tabIndex={-1} className="font-headline text-headline-lg outline-none">{slips.length} 名学生的密码单</h2>
            <span className="inline-flex items-center gap-gutter-xs">
              <button type="button" className={btnText} onClick={close}>关闭</button>
              <button type="button" className={btnPrimary} onClick={() => window.print()}><Icon name="pdf" />打印</button>
            </span>
          </div>
          <p className="font-body text-body-md">密码只显示这一次，系统里不保存原文。请打印后沿虚线剪开，当面交给学生。</p>
          <label className="font-label text-label-md">学生打开的网址
            <input className={field} name="sheet-address" value={address} onChange={(event) => setAddress(event.target.value)} />
          </label>
          {local ? <p className="font-body text-body-md text-light-error" role="alert">这个网址只能在本机打开。请改成学生能访问的地址再打印。</p> : null}
        </div>
        <ul className="list-none p-0 m-0 grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm print-slips">
          {slips.map((slip) => (
            <li key={slip.id} className="print-slip rounded border border-dashed border-light-outline p-gutter-md bg-light-surface-container-lowest">
              <p className="m-0 font-title text-title-md">{slip.name}<span className="ml-gutter-sm font-body text-body-sm text-light-on-surface-variant">{slip.group}</span></p>
              <p className="m-0 font-body text-body-sm break-all">{brand.org_name} · {address}</p>
              <p className="m-0 mt-gutter-xs font-body text-body-md">登录名 <b className="font-mono">{slip.username}</b></p>
              <p className="m-0 font-body text-body-md">密码 <b className="font-mono">{slip.password}</b></p>
              <p className="m-0 mt-gutter-xs font-body text-body-sm text-light-on-surface-variant">登录后点右上角的「我」，可以改成自己的密码。</p>
            </li>
          ))}
        </ul>
      </div>
    </div>,
    document.body,
  );
}

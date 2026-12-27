/** Shared page states: loading, a refused call, a crashed page, and an unknown address. */

import { Component } from "react";
import { Link } from "react-router-dom";
import { reasonText } from "./error_text.js";
import { btnOutline, btnPrimary } from "./ui_tone.js";

export function LoadingNote({ text = "正在载入" }) {
  return <p className="p-gutter-lg font-body text-body-md text-light-on-surface-variant" role="status">{text}</p>;
}

/** The sentence is for the teacher. The code and the request id are for whoever reads the log. */
export function ErrorNote({ error, fallback }) {
  if (!error) return null;
  const trace = [error.code ? "错误码 " + error.code : "", error.request_id ? "请求编号 " + error.request_id : ""].filter(Boolean).join(" · ");
  return (
    <div role="alert" className="flex flex-col gap-gutter-xs">
      <p className="font-body text-body-md text-light-error break-words">{reasonText(error, fallback)}</p>
      {trace ? <p className="font-mono text-mono-sm text-light-on-surface-variant break-all">{trace}</p> : null}
    </div>
  );
}

export function NotFoundPage() {
  return (
    <main className="p-gutter-lg flex flex-col items-start gap-gutter-md">
      <h1 className="font-headline text-headline-lg">没有这个页面</h1>
      <p className="font-body text-body-md text-light-on-surface-variant">地址可能输错了，或者页面已经搬走。</p>
      <Link className={btnPrimary} to="/today">回到今日工作台</Link>
    </main>
  );
}

const STALE_CHUNK = /dynamically imported module|importing a module script failed|error loading dynamically/i;

/** One page can crash without taking the navigation with it. A new address clears the crash. */
export class PageBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidUpdate(previous) {
    if (this.state.error && previous.resetKey !== this.props.resetKey) this.setState({ error: null });
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const stale = STALE_CHUNK.test(String(error.message || ""));
    return (
      <main className="p-gutter-lg flex flex-col items-start gap-gutter-md" role="alert">
        <h1 className="font-headline text-headline-lg">{stale ? "系统刚刚更新" : "这个页面出错了"}</h1>
        <p className="font-body text-body-md text-light-on-surface-variant">
          {stale ? "请刷新一次，载入新版本。" : "已保存的批改和纸卷不受影响。可以刷新重试，或先去其他页面。"}
        </p>
        <div className="flex flex-wrap gap-gutter-sm">
          <button type="button" className={btnPrimary} onClick={() => window.location.reload()}>刷新页面</button>
          {stale ? null : <a className={btnOutline} href="/today">回到今日工作台</a>}
        </div>
      </main>
    );
  }
}

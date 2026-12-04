import { useState } from "react";
import { call } from "./auth.js";
import { btnWide, field } from "./ui_tone.js";

export function AccountPage() {
  const [oldSecret, setOldSecret] = useState("");
  const [newSecret, setNewSecret] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState(null);

  async function onSubmit(event) {
    event.preventDefault();
    setError(null);
    setNotice("");
    try {
      await call("/api/account/password", {
        method: "POST",
        body: JSON.stringify({ old_secret: oldSecret, new_secret: newSecret }),
      });
      setOldSecret("");
      setNewSecret("");
      setNotice("口令已更新");
    } catch (reason) {
      setError(reason);
    }
  }

  return (
    <main className="min-h-screen bg-light-surface-container-low flex items-start justify-center p-gutter-lg">
      <section className="w-full max-w-xl bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-lg flex flex-col gap-gutter-md">
      <h1 className="font-headline text-headline-lg">修改我的口令</h1>
      <form className="flex flex-col gap-gutter-md" onSubmit={onSubmit}>
        <label>
          原口令
          <input
            className={field}
            name="old_secret"
            type="password"
            value={oldSecret}
            onChange={(event) => setOldSecret(event.target.value)}
          />
        </label>
        <label>
          新口令
          <input
            className={field}
            name="new_secret"
            type="password"
            value={newSecret}
            onChange={(event) => setNewSecret(event.target.value)}
          />
        </label>
        <button type="submit" className={btnWide}>保存口令</button>
      </form>
      {notice && <p className="font-body text-body-md text-success">{notice}</p>}
      {error && (
        <p className="font-body text-body-md text-light-error">
          {error.code}：{error.message}
        </p>
      )}
      </section>
    </main>
  );
}

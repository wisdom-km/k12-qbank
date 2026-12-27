import { useState } from "react";
import { call } from "./auth.js";
import { btnWide, field } from "./ui_tone.js";
import { ErrorNote } from "./page_states.jsx";

/** Teachers and students change their password with the same form. */
export function PasswordForm({ onSaved } = {}) {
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
      setNotice("密码已更新");
      if (onSaved) onSaved();
    } catch (reason) {
      setError(reason);
    }
  }

  return (
    <>
      <form className="flex flex-col gap-gutter-md" onSubmit={onSubmit}>
        <label className="font-label text-label-md">
          原密码
          <input className={field} name="old_secret" type="password" autoComplete="current-password" required value={oldSecret} onChange={(event) => setOldSecret(event.target.value)} />
        </label>
        <label className="font-label text-label-md">
          新密码
          <input className={field} name="new_secret" type="password" autoComplete="new-password" required aria-describedby="password-rule" value={newSecret} onChange={(event) => setNewSecret(event.target.value)} />
        </label>
        <p id="password-rule" className="font-body text-body-sm text-light-on-surface-variant">至少 10 位，要有字母和数字。改完后，其他设备上要重新登录。</p>
        <button type="submit" className={btnWide}>保存密码</button>
      </form>
      {notice && <p role="status" className="font-body text-body-md text-success">{notice}</p>}
      {error && <ErrorNote error={error} />}
    </>
  );
}

export function AccountPage() {
  return (
    <main className="min-h-screen bg-light-surface flex items-start justify-center p-gutter-lg">
      <section className="w-full max-w-md bg-light-surface-container-lowest border border-light-outline-variant rounded-lg p-gutter-lg flex flex-col gap-gutter-md">
        <h1 className="font-headline text-headline-lg">修改密码</h1>
        <PasswordForm />
      </section>
    </main>
  );
}

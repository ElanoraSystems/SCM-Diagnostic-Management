import { FormEvent, useState } from "react";

import { api, errText } from "../api";
import { Alert, Field } from "../ui";

/** Reached from the emailed link: #/set-password/<uid>/<token>. */
export default function SetPassword({ uid, token }: { uid: string; token: string }) {
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (f.get("password") !== f.get("again")) return setError("The two passwords do not match.");
    try {
      await api("auth/set-password/", { body: { uid, token, password: f.get("password") } });
      setDone(true);
    } catch (err: any) {
      setError(errText(err.body ?? err.message));
    }
  }
  return (
    <main className="page narrow-page">
      <section className="card">
        {done ? (
          <>
            <h1>Password saved</h1>
            <p>You can now <a href="#/" onClick={() => window.location.reload()}>sign in</a>.</p>
          </>
        ) : (
          <>
            <h1>Choose your password</h1>
            <form onSubmit={submit}>
              <Field label="New password" hint="At least 8 characters, not a common password.">
                <input name="password" type="password" autoComplete="new-password" required />
              </Field>
              <Field label="Repeat the password"><input name="again" type="password" autoComplete="new-password" required /></Field>
              <Alert>{error}</Alert>
              <button>Save password</button>
            </form>
          </>
        )}
      </section>
    </main>
  );
}

import { FormEvent, useState } from "react";

import { api, errText } from "../api";
import { Alert, Field, PageHeader, toast } from "../ui";

type Props = { me: { username: string; role: string; email?: string; first_name?: string; last_name?: string }; onSaved: (u: any) => void };

/** Your own account: name and email, and a password change. Username, role and organisation are set by an administrator. */
export default function Account({ me, onSaved }: Props) {
  const [pErr, setPErr] = useState("");
  const [wErr, setWErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function saveProfile(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true); setPErr("");
    try {
      onSaved(await api("auth/profile/", { method: "PATCH", body: { first_name: f.get("first_name"), last_name: f.get("last_name"), email: f.get("email") } }));
      toast("Profile saved");
    } catch (err: any) { setPErr(errText(err.body ?? err.message)); }
    setBusy(false);
  }

  async function changePassword(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    setWErr("");
    if (f.get("new_password") !== f.get("again")) return setWErr("The two new passwords do not match.");
    setBusy(true);
    try {
      await api("auth/change-password/", { body: { current_password: f.get("current_password"), new_password: f.get("new_password") } });
      form.reset();
      toast("Password changed");
    } catch (err: any) { setWErr(errText(err.body ?? err.message)); }
    setBusy(false);
  }

  return (
    <>
      <PageHeader title="My account" sub={`Signed in as ${me.username}. Your username and role are managed by an administrator.`} />
      <section className="card">
        <h2>Profile</h2>
        <form onSubmit={saveProfile} className="form-narrow">
          <Field label="First name"><input name="first_name" defaultValue={me.first_name ?? ""} maxLength={150} autoComplete="given-name" /></Field>
          <Field label="Last name"><input name="last_name" defaultValue={me.last_name ?? ""} maxLength={150} autoComplete="family-name" /></Field>
          <Field label="Email" hint="Used to send you password reset links."><input name="email" type="email" defaultValue={me.email ?? ""} autoComplete="email" /></Field>
          <Alert>{pErr}</Alert>
          <button disabled={busy}>Save profile</button>
        </form>
      </section>
      <section className="card">
        <h2>Change password</h2>
        <form onSubmit={changePassword} className="form-narrow">
          <Field label="Current password"><input name="current_password" type="password" autoComplete="current-password" required /></Field>
          <Field label="New password" hint="At least 8 characters, not a common password."><input name="new_password" type="password" autoComplete="new-password" required /></Field>
          <Field label="Repeat the new password"><input name="again" type="password" autoComplete="new-password" required /></Field>
          <Alert>{wErr}</Alert>
          <button disabled={busy}>Change password</button>
        </form>
      </section>
    </>
  );
}

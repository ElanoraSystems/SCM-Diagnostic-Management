import { ReactNode, useMemo, useState } from "react";

import { api, invalidateLookups, useLoad } from "./api";
import { Icon } from "./icons";
import { Alert, Drawer, EmptyState, Field, Skeleton, Table, confirmBox, useAction } from "./ui";

export type FieldDef = {
  key: string;
  label: string;
  type?: "text" | "textarea" | "number" | "bool" | "select" | "anchors" | "lines" | "options" | "strlist" | "json" | "translations";
  options?: [string, string][];
  hint?: string;
  createOnly?: boolean; // fixed once created (codes, parents)
  full?: boolean; // spans the whole form row
  placeholder?: string;
};

type Props = {
  area: string;
  title: string;
  intro?: string;
  version?: number | null;
  fields: FieldDef[];
  columns: [string, (row: any) => ReactNode][];
  canEdit: boolean;
  allowDelete?: boolean;
  newDefaults?: Record<string, any>;
  extraQuery?: string;
  filter?: (row: any) => boolean;
  filters?: ReactNode;
  rowActions?: (row: any, reload: () => void) => ReactNode;
  onChanged?: () => void;
  itemName?: string;
  searchable?: boolean;
};

/* text <-> value conversions for the structured field types */
const toText = (type: string | undefined, v: any): any => {
  if (v === null || v === undefined) return type === "bool" ? false : "";
  if (type === "lines") return (v as string[]).join("\n");
  if (type === "options") return (v as [string, string][]).map(([a, b]) => `${a} | ${b}`).join("\n");
  if (type === "strlist") return (v as string[]).join(", ");
  if (type === "json") return JSON.stringify(v, null, 2);
  if (type === "translations") return v && typeof v === "object" ? v : {};
  return v;
};
const fromText = (type: string | undefined, v: any): any => {
  if (type === "lines") return String(v).split("\n").map((s) => s.trim()).filter(Boolean);
  if (type === "strlist") return String(v).split(",").map((s) => s.trim()).filter(Boolean);
  if (type === "options") {
    return String(v).split("\n").map((s) => s.trim()).filter(Boolean).map((line) => {
      const [a, ...rest] = line.split("|");
      return [a.trim(), rest.join("|").trim()];
    });
  }
  if (type === "json") return v === "" ? null : JSON.parse(v);
  return v;
};

export default function DataEditor(p: Props) {
  const q = `${p.version ? `version=${p.version}&` : ""}${p.extraQuery ?? ""}`;
  const data = useLoad<{ items: any[]; editable: boolean }>(`settings/${p.area}/?${q}`, [p.version, p.extraQuery]);
  const [editing, setEditing] = useState<{ row: any | null; draft: Record<string, any> } | null>(null);
  const [search, setSearch] = useState("");
  const act = useAction();
  const writable = p.canEdit && (data.data?.editable ?? false);
  const name = p.itemName ?? "item";

  const rows = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return (data.data?.items ?? []).filter((r) => (!p.filter || p.filter(r)) && (!needle || JSON.stringify(r).toLowerCase().includes(needle)));
  }, [data.data, search, p.filter]);

  const open = (row: any | null) => {
    const draft: Record<string, any> = {};
    for (const f of p.fields) draft[f.key] = toText(f.type, row ? row[f.key] : p.newDefaults?.[f.key] ?? (f.type === "bool" ? false : f.type === "anchors" ? defaultAnchors() : ""));
    setEditing({ row, draft });
    act.setError("");
  };
  const reload = () => { data.reload(); invalidateLookups(); p.onChanged?.(); };

  async function save() {
    if (!editing) return;
    const body: Record<string, any> = {};
    try {
      for (const f of p.fields) {
        if (editing.row && f.createOnly) continue;
        body[f.key] = fromText(f.type, editing.draft[f.key]);
      }
    } catch {
      act.setError("One of the fields is not valid JSON.");
      return;
    }
    const ok = await act.run(() => editing.row
      ? api(`settings/${p.area}/${editing.row.id}/`, { method: "PATCH", body })
      : api(`settings/${p.area}/?${q}`, { body }), editing.row ? "Saved" : `${name[0].toUpperCase()}${name.slice(1)} added`);
    if (ok !== undefined) { setEditing(null); reload(); }
  }
  async function remove() {
    if (!editing?.row) return;
    if (!(await confirmBox(`Delete this ${name}?`, "This cannot be undone. If it is already used, switch it off instead.", "Delete", true))) return;
    const ok = await act.run(() => api(`settings/${p.area}/${editing.row.id}/`, { method: "DELETE" }), "Deleted");
    if (ok !== undefined || !act.error) { setEditing(null); reload(); }
  }

  const set = (k: string, v: any) => setEditing((e) => (e ? { ...e, draft: { ...e.draft, [k]: v } } : e));

  return (
    <>
      <section className="card">
        <div className="card-head">
          <div><h2>{p.title}</h2>{p.intro && <p className="muted">{p.intro}</p>}</div>
          <div className="page-actions">
            {p.searchable !== false && (
              <label className="search" aria-label={`Search ${p.title}`}><Icon name="search" size={16} /><input placeholder="Search" value={search} onChange={(e) => setSearch(e.target.value)} /></label>
            )}
            {writable && <button onClick={() => open(null)}><Icon name="plus" size={16} /> Add {name}</button>}
          </div>
        </div>
        {p.filters}
        {data.data && !data.data.editable && <Alert tone="info">This version is approved, so it is read-only. Create a new version to make changes.</Alert>}
        {data.data && data.data.editable && !p.canEdit && <Alert tone="info">You can view this, but only a methodology administrator can change it.</Alert>}
        <Alert>{data.error}</Alert>
        {data.loading && !data.data ? <Skeleton lines={5} /> : rows.length === 0 ? (
          <EmptyState icon="inbox" title={`No ${name}s found`} text={search ? "Try a different search." : writable ? `Add the first ${name} with the button above.` : "Nothing has been set up here yet."} />
        ) : (
          <Table
            head={[...p.columns.map(([h]) => h), ""]}
            rows={rows.map((r) => [...p.columns.map(([, render]) => render(r)),
              <span className="cell-actions">{p.rowActions?.(r, reload)}<button className="link" onClick={() => open(r)}>{writable ? "Edit" : "View"}</button></span>])}
          />
        )}
      </section>

      {editing && (
        <Drawer title={editing.row ? `${writable ? "Edit" : "View"} ${name}` : `Add ${name}`} onClose={() => setEditing(null)} wide={p.fields.some((f) => f.type === "anchors")}>
          <form className="form-grid" onSubmit={(e) => { e.preventDefault(); if (writable) save(); }}>
            {p.fields.map((f) => {
              const locked = !writable || (!!editing.row && !!f.createOnly);
              const v = editing.draft[f.key];
              const wide = f.full || ["textarea", "anchors", "lines", "options", "json", "translations"].includes(f.type ?? "");
              let input: ReactNode;
              switch (f.type) {
                case "textarea": case "lines": case "options": case "json":
                  input = <textarea disabled={locked} rows={f.type === "json" ? 6 : f.type === "textarea" ? 3 : 4} value={v} placeholder={f.placeholder} onChange={(e) => set(f.key, e.target.value)} />; break;
                case "number":
                  input = <input disabled={locked} type="number" step="any" value={v} onChange={(e) => set(f.key, e.target.value)} />; break;
                case "bool":
                  input = <label className="inline switch"><input disabled={locked} type="checkbox" checked={!!v} onChange={(e) => set(f.key, e.target.checked)} /> {f.hint ?? "Yes"}</label>; break;
                case "select":
                  input = <select disabled={locked} value={v} onChange={(e) => set(f.key, e.target.value)}><option value="">Choose…</option>{f.options?.map(([a, b]) => <option key={a} value={a}>{b}</option>)}</select>; break;
                case "translations":
                  input = <Translations value={v} languages={f.options ?? []} disabled={locked} onChange={(a) => set(f.key, a)} />; break;
                case "anchors":
                  input = <Anchors value={v} disabled={locked} onChange={(a) => set(f.key, a)} />; break;
                default:
                  input = <input disabled={locked} value={v} placeholder={f.placeholder} onChange={(e) => set(f.key, e.target.value)} />;
              }
              return f.type === "bool" ? <div key={f.key} className={wide ? "span2" : ""}>{input}</div> :
                <div key={f.key} className={wide ? "span2" : ""}><Field label={f.label} hint={f.hint}>{input}</Field></div>;
            })}
            <Alert>{act.error}</Alert>
            <div className="form-actions span2">
              {writable && <button disabled={act.busy}>Save</button>}
              <button type="button" className="secondary" onClick={() => setEditing(null)}>{writable ? "Cancel" : "Close"}</button>
              {writable && editing.row && p.allowDelete && <button type="button" className="danger push-right" onClick={remove}>Delete</button>}
            </div>
          </form>
        </Drawer>
      )}
    </>
  );
}

/** Wording of a question in each other language. Blank means "show the English". Values never change, only labels. */
function Translations({ value, languages, onChange, disabled }: { value: any; languages: [string, string][]; onChange: (v: any) => void; disabled: boolean }) {
  const v: Record<string, { text?: string; options?: Record<string, string> }> = value && typeof value === "object" ? value : {};
  const [raw, setRaw] = useState<Record<string, string>>(() => Object.fromEntries(Object.entries(v).map(([k, t]) => [k, Object.entries(t.options ?? {}).map(([a, b]) => `${a} | ${b}`).join("\n")])));
  const setText = (k: string, text: string) => onChange({ ...v, [k]: { ...(v[k] ?? {}), text } });
  const setOpts = (k: string, txt: string) => {
    setRaw({ ...raw, [k]: txt });
    const options = Object.fromEntries(txt.split("\n").map((l) => l.split("|")).filter((p) => p[0].trim() && p.slice(1).join("|").trim()).map((p) => [p[0].trim(), p.slice(1).join("|").trim()]));
    onChange({ ...v, [k]: { ...(v[k] ?? {}), options } });
  };
  if (languages.length === 0) return <p className="muted">No other languages are switched on. Add them under Settings, Lists, Questionnaire languages.</p>;
  return (
    <div className="translations">
      {languages.map(([code, label]) => (
        <details key={code} open={!!(v[code]?.text || Object.keys(v[code]?.options ?? {}).length)}>
          <summary>{label}{v[code]?.text ? <span className="badge plain">translated</span> : null}</summary>
          <Field label={`Question in ${label}`}><textarea disabled={disabled} rows={2} value={v[code]?.text ?? ""} onChange={(e) => setText(code, e.target.value)} /></Field>
          <Field label={`Answer labels in ${label}`} hint="Only for choice questions: one per line as  value | label. Leave a line out to keep the English label."><textarea disabled={disabled} rows={3} value={raw[code] ?? ""} onChange={(e) => setOpts(code, e.target.value)} /></Field>
        </details>
      ))}
    </div>
  );
}

const defaultAnchors = () => [0, 1, 2, 3, 4, 5].map((s) => ({ score: s, label: "", description: "" }));

/** The six maturity anchors, one row per score: what an assessor should see to award that level. */
function Anchors({ value, onChange, disabled }: { value: any[]; onChange: (v: any[]) => void; disabled: boolean }) {
  const rows = Array.isArray(value) && value.length ? value : defaultAnchors();
  const upd = (i: number, patch: any) => onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  return (
    <div className="anchors">
      {rows.map((a, i) => (
        <div key={a.score} className="anchor-row">
          <span className="anchor-score">{a.score}</span>
          <input disabled={disabled} placeholder="Label, e.g. Structured" value={a.label ?? ""} onChange={(e) => upd(i, { label: e.target.value })} />
          <textarea disabled={disabled} rows={2} placeholder="What the assessor must see to award this score" value={a.description ?? ""} onChange={(e) => upd(i, { description: e.target.value })} />
        </div>
      ))}
    </div>
  );
}

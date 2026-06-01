import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { listRuns, listTemplates, startExperiment } from "./api";

type Template = { id: string; description: string; tags: Record<string, string> };
type Run = { run_id: string; template_id: string; phase: string; updated_at: string };

export default function App() {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const nav = useNavigate();

  async function refresh() {
    try {
      const [t, r] = await Promise.all([listTemplates(), listRuns()]);
      setTemplates(t);
      setRuns(r);
      setErr(null);
    } catch (e: any) {
      setErr(String(e?.message || e));
    }
  }

  useEffect(() => {
    refresh();
    const i = setInterval(refresh, 8000);
    return () => clearInterval(i);
  }, []);

  async function onStart(tpl: Template) {
    setBusy(tpl.id);
    try {
      const { run_id } = await startExperiment(tpl.id);
      nav(`/runs/${run_id}`);
    } catch (e: any) {
      setErr(String(e?.message || e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="page">
      {err && <div className="error">⚠ {err}</div>}

      <section>
        <h2>FIS experiment templates</h2>
        {templates.length === 0 && <p className="muted">No templates found in this account/region.</p>}
        <div className="grid">
          {templates.map((t) => (
            <article className="card" key={t.id}>
              <header>
                <code className="mono">{t.id}</code>
                {t.tags?.Name && <span className="tag">{t.tags.Name}</span>}
              </header>
              <p>{t.description || <span className="muted">no description</span>}</p>
              <button disabled={busy === t.id} onClick={() => onStart(t)}>
                {busy === t.id ? "Starting…" : "Plan & approve"}
              </button>
            </article>
          ))}
        </div>
      </section>

      <section>
        <h2>Recent runs</h2>
        {runs.length === 0 && <p className="muted">No runs yet.</p>}
        <table>
          <thead>
            <tr>
              <th>Run</th>
              <th>Template</th>
              <th>Phase</th>
              <th>Updated</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.run_id}>
                <td>
                  <code>{r.run_id}</code>
                </td>
                <td>{r.template_id}</td>
                <td>
                  <span className={`phase phase-${r.phase}`}>{r.phase}</span>
                </td>
                <td className="muted">{r.updated_at}</td>
                <td>
                  <Link to={`/runs/${r.run_id}`}>open →</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}

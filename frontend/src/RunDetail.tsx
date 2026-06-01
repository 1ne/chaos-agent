import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { approveExperiment, cancelExperiment, eventStream, getRun } from "./api";

export default function RunDetail() {
  const { runId } = useParams<{ runId: string }>();
  const [run, setRun] = useState<any>(null);
  const [events, setEvents] = useState<any[]>([]);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!runId) return;
    let mounted = true;
    getRun(runId).then((r) => mounted && setRun(r)).catch((e) => setErr(String(e)));
    const stop = eventStream(runId, (ev) => {
      setEvents((prev) => [...prev, { ...ev, _at: new Date().toISOString() }]);
      if (ev.type === "phase") getRun(runId).then(setRun).catch(() => {});
      if (ev.type === "report") getRun(runId).then(setRun).catch(() => {});
    });
    const poll = setInterval(() => getRun(runId).then(setRun).catch(() => {}), 5000);
    return () => {
      mounted = false;
      stop();
      clearInterval(poll);
    };
  }, [runId]);

  if (!run) return <div className="page">Loading run {runId}…{err && <div className="error">{err}</div>}</div>;

  const isAwaiting = run.phase === "awaiting_approval";
  const isDone = run.phase === "done";
  const isFailed = run.phase === "failed";

  return (
    <div className="page">
      <h2>Run <code>{run.run_id}</code></h2>
      <p>
        <span className={`phase phase-${run.phase}`}>{run.phase}</span>{" "}
        <span className="muted">template: {run.template_id}</span>
      </p>

      <section className="card">
        <h3>Hypothesis</h3>
        <p>{run.hypothesis || <span className="muted">…planning</span>}</p>
        <p>
          <strong>Expected alarms:</strong>{" "}
          {(run.expected_alarms || []).map((a: string) => (
            <span className="tag" key={a}>{a}</span>
          ))}
        </p>
      </section>

      {isAwaiting && (
        <section className="card warn">
          <h3>⚠ Approval required</h3>
          <p>The agent is ready to start <code>{run.template_id}</code> via fis:StartExperiment. This is a mutating call against AWS.</p>
          <div style={{ display: "flex", gap: "0.5rem" }}>
            <button onClick={() => approveExperiment(run.run_id).then(getRun).then(setRun)}>Approve & inject</button>
            <button onClick={() => cancelExperiment(run.run_id).then(getRun).then(setRun)} className="danger">Cancel</button>
          </div>
        </section>
      )}

      <section className="card">
        <h3>Live timeline</h3>
        <ul className="timeline">
          {events.map((ev, i) => (
            <li key={i}>
              <span className="muted">{ev._at?.slice(11, 19)}</span>{" "}
              <strong>{ev.type}</strong> {JSON.stringify(ev).slice(0, 240)}
            </li>
          ))}
          {events.length === 0 && <li className="muted">No events yet.</li>}
        </ul>
      </section>

      {run.rto && (
        <section className="card">
          <h3>RTO</h3>
          <p>
            <strong>{run.rto.rto_seconds != null ? `${run.rto.rto_seconds.toFixed(0)} s` : "undetermined"}</strong>
            {run.rto.notes && <span className="muted"> — {run.rto.notes}</span>}
          </p>
        </section>
      )}

      {run.rpo && (
        <section className="card">
          <h3>RPO</h3>
          <p>
            {run.rpo.enabled
              ? run.rpo.rpo_seconds != null
                ? <strong>{run.rpo.rpo_seconds.toFixed(2)} s</strong>
                : <span className="muted">{run.rpo.notes}</span>
              : <span className="muted">{run.rpo.notes}</span>}
          </p>
        </section>
      )}

      {(isDone || isFailed) && run.report_html_path && (
        <section className="card">
          <h3>Report</h3>
          <p><a href={`/api/runs/${run.run_id}/report`} target="_blank" rel="noreferrer">Open HTML report ↗</a></p>
        </section>
      )}

      {isFailed && run.error && (
        <section className="card danger">
          <h3>Failure</h3>
          <pre>{run.error}</pre>
        </section>
      )}
    </div>
  );
}

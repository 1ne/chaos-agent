const BASE = "/api";

export async function listTemplates() {
  const r = await fetch(`${BASE}/templates`);
  if (!r.ok) throw new Error(`templates ${r.status}`);
  return r.json();
}

export async function listRuns() {
  const r = await fetch(`${BASE}/runs`);
  if (!r.ok) throw new Error(`runs ${r.status}`);
  return r.json();
}

export async function getRun(runId: string) {
  const r = await fetch(`${BASE}/runs/${runId}`);
  if (!r.ok) throw new Error(`run ${r.status}`);
  return r.json();
}

export async function startExperiment(template_id: string) {
  const r = await fetch(`${BASE}/experiments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ template_id, requested_by: "ui" }),
  });
  if (!r.ok) throw new Error(`start ${r.status}`);
  return r.json();
}

export async function approveExperiment(run_id: string) {
  const r = await fetch(`${BASE}/experiments/${run_id}/approve`, { method: "POST" });
  if (!r.ok) throw new Error(`approve ${r.status}`);
  return r.json();
}

export async function cancelExperiment(run_id: string) {
  const r = await fetch(`${BASE}/experiments/${run_id}/cancel`, { method: "POST" });
  if (!r.ok) throw new Error(`cancel ${r.status}`);
  return r.json();
}

export function eventStream(runId: string, onEvent: (ev: any) => void) {
  const es = new EventSource(`${BASE}/experiments/${runId}/events`);
  es.onmessage = (e) => {
    try {
      onEvent(JSON.parse(e.data));
    } catch {
      // ignore
    }
  };
  ["phase", "fis", "recovery_poll", "report"].forEach((t) =>
    es.addEventListener(t, (e: any) => {
      try {
        onEvent(JSON.parse(e.data));
      } catch {
        // ignore
      }
    })
  );
  es.onerror = () => es.close();
  return () => es.close();
}

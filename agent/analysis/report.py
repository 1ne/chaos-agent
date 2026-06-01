"""Render an HTML report for an experiment run."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jinja2 import Template

from ..config import settings
from ..state import ExperimentState

_TEMPLATE = Template(
    """<!doctype html>
<html><head><meta charset=utf-8>
<title>Chaos Report — {{ s.run_id }}</title>
<style>
body{font-family:-apple-system,Segoe UI,sans-serif;margin:2rem;max-width:960px;color:#1c1c1c}
h1{margin:0 0 .25rem}
small{color:#666}
.card{border:1px solid #e3e3e3;border-radius:8px;padding:1rem 1.25rem;margin:1rem 0;background:#fafafa}
.metric{display:inline-block;margin-right:2rem}
.metric .label{display:block;font-size:.75rem;color:#666;text-transform:uppercase;letter-spacing:.05em}
.metric .value{font-size:1.6rem;font-weight:600}
table{border-collapse:collapse;width:100%;margin:.5rem 0}
th,td{text-align:left;padding:.4rem .5rem;border-bottom:1px solid #eee;font-size:.9rem}
th{background:#f3f3f3}
.bad{color:#c0392b}.good{color:#1e8449}.muted{color:#888}
.tag{display:inline-block;background:#eef;color:#225;padding:.05rem .4rem;border-radius:4px;font-size:.75rem}
</style></head><body>
<h1>Chaos experiment report</h1>
<small>run <code>{{ s.run_id }}</code> · generated {{ now }}</small>

<div class=card>
  <div class=metric><span class=label>Template</span><span class=value>{{ s.template_id }}</span></div>
  <div class=metric><span class=label>Phase</span><span class=value>{{ s.phase.value }}</span></div>
  <div class=metric><span class=label>FIS state</span><span class=value>{{ s.fis_state or '—' }}</span></div>
</div>

<div class=card>
  <h2>Hypothesis</h2>
  <p>{{ s.hypothesis or '—' }}</p>
  <p><strong>Expected alarms:</strong>
    {% for a in s.expected_alarms %}<span class=tag>{{ a }}</span>{% else %}<span class=muted>none predicted</span>{% endfor %}
  </p>
</div>

<div class=card>
  <h2>RTO</h2>
  {% if s.rto and s.rto.rto_seconds is not none %}
    <div class=metric><span class=label>RTO</span><span class="value good">{{ '%.0f'|format(s.rto.rto_seconds) }} s</span></div>
    <div class=metric><span class=label>Fault start</span><span class=value>{{ s.rto.fault_started_at }}</span></div>
    <div class=metric><span class=label>Fault end</span><span class=value>{{ s.rto.fault_ended_at }}</span></div>
    <div class=metric><span class=label>Sustained recovery</span><span class=value>{{ s.rto.sustained_recovery_at }}</span></div>
    <p class=muted>Healthy window: {{ s.rto.healthy_window_seconds }} s without flipping back to ALARM.</p>
  {% else %}
    <p class=bad>RTO undetermined.</p>
    {% if s.rto and s.rto.notes %}<p class=muted>{{ s.rto.notes }}</p>{% endif %}
  {% endif %}
</div>

<div class=card>
  <h2>RPO</h2>
  {% if s.rpo and s.rpo.enabled and s.rpo.rpo_seconds is not none %}
    <div class=metric><span class=label>RPO bound</span><span class="value good">{{ '%.2f'|format(s.rpo.rpo_seconds) }} s</span></div>
    <div class=metric><span class=label>Source</span><span class=value>AuroraReplicaLag (max)</span></div>
    {% if s.rpo.cluster_id %}<div class=metric><span class=label>Cluster</span><span class=value>{{ s.rpo.cluster_id }}</span></div>{% endif %}
  {% else %}
    <p class=muted>{{ (s.rpo.notes if s.rpo else 'RPO not computed.') }}</p>
  {% endif %}
</div>

<div class=card>
  <h2>Cascading impact</h2>
  {% if s.cascade_edges %}
    <table>
      <tr><th>Upstream</th><th>Downstream</th><th>Lag (s)</th></tr>
      {% for e in s.cascade_edges %}
        <tr><td>{{ e.upstream_alarm }}</td><td>{{ e.downstream_alarm }}</td><td>{{ '%.0f'|format(e.lag_seconds) }}</td></tr>
      {% endfor %}
    </table>
    <p class=muted>Edges are temporal correlations within the cascade window — review for causation.</p>
  {% else %}<p class=muted>No cascading alarm transitions detected.</p>{% endif %}
</div>

<div class=card>
  <h2>Alarm transitions</h2>
  {% if s.alarm_transitions %}
    <table>
      <tr><th>Time</th><th>Alarm</th><th>State</th><th>Reason</th></tr>
      {% for t in s.alarm_transitions %}
        <tr>
          <td>{{ t.timestamp }}</td>
          <td>{{ t.alarm_name }}</td>
          <td class="{{ 'bad' if t.state == 'ALARM' else 'good' if t.state == 'OK' else 'muted' }}">{{ t.state }}</td>
          <td class=muted>{{ (t.reason or '')[:120] }}</td>
        </tr>
      {% endfor %}
    </table>
  {% else %}<p class=muted>No alarm transitions recorded.</p>{% endif %}
</div>

<div class=card>
  <h2>Pre-flight findings</h2>
  {% if s.preflight_findings %}<ul>{% for f in s.preflight_findings %}<li>{{ f }}</li>{% endfor %}</ul>
  {% else %}<p class=muted>No pre-flight findings recorded.</p>{% endif %}
  {% if s.preflight_blocking %}<p class=bad>Blocking issues:</p><ul>{% for f in s.preflight_blocking %}<li>{{ f }}</li>{% endfor %}</ul>{% endif %}
</div>

{% if s.s3_report_uri %}
<div class=card><h2>FIS-native PDF report</h2><p><a href="{{ s.s3_report_uri }}">{{ s.s3_report_uri }}</a></p></div>
{% endif %}

</body></html>
"""
)


def render_report(state: ExperimentState) -> Path:
    out_dir = settings.artifact_dir / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{state.run_id}.html"
    html = _TEMPLATE.render(s=state, now=datetime.utcnow().isoformat() + "Z")
    out_path.write_text(html)
    return out_path


def upload_report_to_s3(state: ExperimentState, html_path: Path) -> str | None:
    """Upload the rendered report to S3 when REPORT_BUCKET is configured.

    Returns the S3 object key (None if no bucket configured). On Fargate the local
    filesystem is ephemeral, so S3 is what makes a report survive task replacement.
    """
    if not settings.report_bucket:
        return None
    # Imported lazily so local/dev runs without S3 never touch boto3 here.
    from ..tools.aws_session import client

    key = f"reports/{state.run_id}.html"
    client("s3").put_object(
        Bucket=settings.report_bucket,
        Key=key,
        Body=html_path.read_bytes(),
        ContentType="text/html",
    )
    return key

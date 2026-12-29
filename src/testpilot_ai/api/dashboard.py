"""Simple local dashboard for submitting APK tests and viewing their results."""

DASHBOARD_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>TestPilot AI</title>
  <style>
    :root { color-scheme: light; font: 16px/1.5 system-ui, sans-serif; color: #172033; background: #f3f6fa; }
    body { margin: 0; }
    main { width: min(820px, 92vw); margin: 36px auto; }
    h1, h2 { line-height: 1.2; }
    h1 { margin-bottom: 4px; }
    .muted, .hint { color: #596579; }
    .panel, form, .job { background: white; border: 1px solid #d6deea; border-radius: 12px; padding: 20px; }
    .stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin: 22px 0; }
    .stat { background: white; border: 1px solid #d6deea; border-radius: 12px; padding: 14px 18px; }
    .stat strong { display: block; font-size: 1.7rem; line-height: 1.2; }
    .stat span { color: #596579; font-size: .9rem; }
    form { display: grid; gap: 16px; margin: 24px 0; }
    label { display: grid; gap: 6px; font-weight: 650; }
    input, textarea, button { font: inherit; border-radius: 7px; padding: 11px 12px; }
    input, textarea { color: #172033; background: white; border: 1px solid #aeb9c9; }
    textarea { min-height: 96px; resize: vertical; }
    button { cursor: pointer; border: 0; background: #245fce; color: white; font-weight: 700; }
    button:disabled { cursor: wait; opacity: .65; }
    .hint { font-size: .92rem; font-weight: 400; }
    .message { min-height: 1.5em; margin: 0; }
    .error { color: #a32121; }
    .job { margin: 12px 0; }
    .job-head { display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap; }
    .badge { display: inline-block; border-radius: 999px; padding: 3px 10px; font-size: .85rem; font-weight: 750; background: #e9edf3; }
    .passed { color: #116334; background: #e4f5e9; }
    .failed { color: #942020; background: #fde8e8; }
    .inconclusive { color: #795100; background: #fff3d6; }
    .job p { margin: 10px 0 0; }
    .job-meta { font-size: .9rem; }
    code { overflow-wrap: anywhere; }
    details { margin-top: 22px; }
    summary { cursor: pointer; font-weight: 700; }
    .cancel { margin-top: 12px; padding: 7px 10px; background: #596579; }
    @media (max-width: 600px) { .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  </style>
</head>
<body>
<main>
  <h1>TestPilot AI</h1>
  <p class="muted">Choose an APK and describe what to do. Tests use Groq and run on the connected emulator.</p>
  <section class="stats" id="stats" aria-label="Test counts"></section>
  <form id="submit">
    <label>APK path on this computer
      <input name="apk_path" required placeholder="C:\\path\\to\\app.apk">
    </label>
    <label>What should the agent do?
      <textarea name="goal" required maxlength="1000" placeholder="Create a shopping list named Pilot7731 and return to the list overview."></textarea>
      <span class="hint">Include the exact visible text. For delete/remove goals, say explicitly that the expected text should be absent.</span>
    </label>
    <button type="submit">Run test</button>
    <p class="message" id="message" role="status" aria-live="polite"></p>
  </form>

  <section>
    <h2>Latest run</h2>
    <div id="latest" class="panel muted">No tests have been submitted yet.</div>
  </section>
  <details id="history">
    <summary>Earlier runs</summary>
    <section id="past"></section>
  </details>
</main>
<script>
const form = document.querySelector("#submit");
const button = form.querySelector("button");
const message = document.querySelector("#message");
const latest = document.querySelector("#latest");
const past = document.querySelector("#past");
const history = document.querySelector("#history");
const stats = document.querySelector("#stats");

function errorText(detail) {
  if (Array.isArray(detail)) {
    return detail.map(issue => {
      const field = Array.isArray(issue.loc) ? issue.loc.slice(1).join(".") : "";
      return `${field ? `${field}: ` : ""}${issue.msg || "Invalid value"}`;
    }).join("; ");
  }
  return typeof detail === "string" ? detail : "Could not queue the test.";
}

function renderJob(record) {
  const item = document.createElement("article");
  item.className = "job";
  const head = document.createElement("div");
  head.className = "job-head";
  const verdict = document.createElement("span");
  const label = record.verdict || record.status.toUpperCase();
  verdict.className = `badge ${record.status}`;
  verdict.textContent = label;
  const id = document.createElement("code");
  id.textContent = record.id;
  head.append(verdict, id);

  const app = document.createElement("p");
  app.className = "job-meta muted";
  app.textContent = record.apk_path.split(/[\\\\/]/).pop();
  const goal = document.createElement("p");
  goal.textContent = record.goal;
  const result = document.createElement("p");
  result.className = "job-meta muted";
  result.textContent = [
    record.reason,
    record.steps == null ? "" : `${record.steps} steps`,
    record.elapsed_seconds == null ? "" : `${record.elapsed_seconds}s`
  ].filter(Boolean).join(" · ");
  item.append(head, app, goal, result);

  if (record.status === "queued" || record.status === "running") {
    const cancel = document.createElement("button");
    cancel.className = "cancel";
    cancel.textContent = record.cancel_requested ? "Cancelling…" : "Cancel run";
    cancel.disabled = record.cancel_requested;
    cancel.addEventListener("click", async () => {
      const response = await fetch(`/tests/${encodeURIComponent(record.id)}/cancel`, { method: "POST" });
      if (!response.ok) message.textContent = "Could not cancel this run.";
      await refresh();
    });
    item.append(cancel);
  }
  return item;
}

async function refresh() {
  const [summaryResponse, jobsResponse] = await Promise.all([
    fetch("/tests/summary"),
    fetch("/tests?limit=100")
  ]);
  if (!summaryResponse.ok || !jobsResponse.ok) throw new Error("Could not load test results.");
  const summary = await summaryResponse.json();
  const records = await jobsResponse.json();
  const counts = [
    ["Total", summary.total],
    ["PASS", summary.passed],
    ["FAIL", summary.failed],
    ["INCONCLUSIVE", summary.inconclusive]
  ];
  stats.replaceChildren(...counts.map(([label, count]) => {
    const card = document.createElement("div");
    card.className = "stat";
    const value = document.createElement("strong");
    value.textContent = count;
    const name = document.createElement("span");
    name.textContent = label;
    card.append(value, name);
    return card;
  }));
  if (records.length === 0) {
    latest.textContent = "No tests have been submitted yet.";
    past.replaceChildren();
    history.hidden = true;
    return;
  }
  latest.replaceChildren(renderJob(records[0]));
  past.replaceChildren(...records.slice(1).map(renderJob));
  history.hidden = records.length < 2;
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  button.disabled = true;
  message.className = "message";
  message.textContent = "Submitting test…";
  const formData = new FormData(form);
  const body = {
    apk_path: formData.get("apk_path"),
    goal: formData.get("goal")
  };
  try {
    const response = await fetch("/tests", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(errorText(result.detail));
    message.textContent = `Test queued (${result.id}). Follow it under Latest run.`;
    await refresh();
  } catch (error) {
    message.className = "message error";
    message.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

refresh().catch(error => {
  message.className = "message error";
  message.textContent = error.message;
});
setInterval(() => refresh().catch(error => {
  message.className = "message error";
  message.textContent = error.message;
}), 2500);
</script>
</body>
</html>
"""

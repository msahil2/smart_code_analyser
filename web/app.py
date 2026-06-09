"""
web/app.py
==========
Flask web interface for the Smart Code Analyzer.

Routes
------
  GET  /              — editor + submit form
  POST /analyze       — analyze submitted code, return JSON
  GET  /health        — simple health-check endpoint

Run locally
-----------
  pip install flask
  python web/app.py

Then open http://localhost:5000 in your browser.
"""

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, request, jsonify, render_template_string
from analyzer.engine import analyze_code
from reporter.json_reporter import to_dict

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024   # 1 MB max upload


# ---------------------------------------------------------------------------
# HTML template (embedded so the app is self-contained — no template files needed)
# ---------------------------------------------------------------------------

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Smart Code Analyzer</title>
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Segoe UI', system-ui, sans-serif;
      background: #0d1117; color: #c9d1d9;
      min-height: 100vh; display: flex; flex-direction: column;
    }
    header {
      background: #161b22; border-bottom: 1px solid #30363d;
      padding: 16px 32px; display: flex; align-items: center; gap: 12px;
    }
    header h1 { font-size: 1.3rem; color: #58a6ff; }
    header span { color: #8b949e; font-size: 0.85rem; }

    main { display: flex; flex: 1; gap: 0; overflow: hidden; }

    /* Left panel — editor */
    .editor-panel {
      width: 50%; border-right: 1px solid #30363d;
      display: flex; flex-direction: column;
    }
    .panel-header {
      background: #161b22; border-bottom: 1px solid #21262d;
      padding: 10px 16px; font-size: 0.8rem; color: #8b949e;
      display: flex; justify-content: space-between; align-items: center;
    }
    textarea#code {
      flex: 1; background: #0d1117; color: #c9d1d9;
      border: none; outline: none; resize: none;
      padding: 16px; font-family: 'Fira Code', 'Cascadia Code', monospace;
      font-size: 13px; line-height: 1.6; tab-size: 4;
    }
    .editor-footer {
      background: #161b22; border-top: 1px solid #21262d;
      padding: 10px 16px; display: flex; gap: 10px; align-items: center;
    }
    button#analyze-btn {
      background: #238636; color: #fff; border: none;
      padding: 8px 20px; border-radius: 6px; cursor: pointer;
      font-size: 0.9rem; font-weight: 600;
      transition: background 0.2s;
    }
    button#analyze-btn:hover { background: #2ea043; }
    button#analyze-btn:disabled { background: #21262d; cursor: not-allowed; }
    button#clear-btn {
      background: transparent; color: #8b949e;
      border: 1px solid #30363d; padding: 7px 14px;
      border-radius: 6px; cursor: pointer; font-size: 0.85rem;
    }
    #status { font-size: 0.8rem; color: #8b949e; margin-left: auto; }

    /* Right panel — results */
    .results-panel {
      width: 50%; display: flex; flex-direction: column; overflow: hidden;
    }
    .results-inner { flex: 1; overflow-y: auto; padding: 20px; }

    /* Score card */
    .score-card {
      background: #161b22; border: 1px solid #30363d; border-radius: 10px;
      padding: 20px; margin-bottom: 20px; display: flex;
      align-items: center; gap: 24px;
    }
    .score-circle {
      width: 80px; height: 80px; border-radius: 50%;
      display: flex; align-items: center; justify-content: center;
      font-size: 1.6rem; font-weight: 700; flex-shrink: 0;
    }
    .grade-A, .grade-B { background: #0d4429; color: #3fb950; border: 2px solid #3fb950; }
    .grade-C { background: #3d2c00; color: #e3b341; border: 2px solid #e3b341; }
    .grade-D { background: #3d2c00; color: #d29922; border: 2px solid #d29922; }
    .grade-F { background: #3d0c0c; color: #f85149; border: 2px solid #f85149; }
    .score-details h2 { font-size: 1.1rem; color: #e6edf3; margin-bottom: 4px; }
    .score-details p  { font-size: 0.85rem; color: #8b949e; }
    .badge-row { display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
    .badge {
      padding: 2px 10px; border-radius: 12px; font-size: 0.75rem; font-weight: 600;
    }
    .badge-high   { background: #3d0c0c; color: #f85149; }
    .badge-medium { background: #3d2c00; color: #e3b341; }
    .badge-low    { background: #0d2535; color: #58a6ff; }

    /* Metrics */
    .section-title {
      font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.08em;
      color: #8b949e; margin-bottom: 10px; font-weight: 600;
    }
    .metrics-grid {
      display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 20px;
    }
    .metric-item {
      background: #161b22; border: 1px solid #21262d; border-radius: 6px;
      padding: 10px 14px;
    }
    .metric-item .m-label { font-size: 0.75rem; color: #8b949e; }
    .metric-item .m-value { font-size: 1rem; color: #e6edf3; font-weight: 600; margin-top: 2px; }

    /* Issues */
    .issue-card {
      background: #161b22; border-left: 3px solid #30363d;
      border-radius: 0 6px 6px 0; padding: 12px 14px; margin-bottom: 10px;
    }
    .issue-card.high   { border-left-color: #f85149; }
    .issue-card.medium { border-left-color: #e3b341; }
    .issue-card.low    { border-left-color: #58a6ff; }
    .issue-top {
      display: flex; justify-content: space-between; align-items: flex-start;
      margin-bottom: 6px;
    }
    .issue-category { font-size: 0.8rem; font-weight: 600; color: #e6edf3; }
    .issue-line     { font-size: 0.75rem; color: #8b949e; }
    .issue-message  { font-size: 0.82rem; color: #c9d1d9; margin-bottom: 6px; }
    .issue-snippet  {
      font-family: monospace; font-size: 0.78rem;
      background: #0d1117; padding: 4px 8px; border-radius: 4px;
      color: #8b949e; margin-bottom: 6px; overflow-x: auto;
    }
    .issue-suggestion { font-size: 0.78rem; color: #3fb950; white-space: pre-wrap; }
    .issue-suggestion::before { content: "✦ "; }

    /* Complexity */
    .complexity-table { width: 100%; border-collapse: collapse; margin-bottom: 20px; }
    .complexity-table th {
      background: #161b22; color: #8b949e; font-size: 0.75rem;
      text-transform: uppercase; letter-spacing: 0.06em;
      text-align: left; padding: 8px 12px;
    }
    .complexity-table td { padding: 7px 12px; font-size: 0.83rem; border-top: 1px solid #21262d; }
    .comp-good   { color: #3fb950; }
    .comp-ok     { color: #58a6ff; }
    .comp-warn   { color: #e3b341; }
    .comp-bad    { color: #f85149; }

    /* Empty state */
    .empty-state {
      height: 100%; display: flex; flex-direction: column;
      align-items: center; justify-content: center;
      color: #30363d; text-align: center; padding: 40px;
    }
    .empty-state svg { margin-bottom: 16px; }
    .empty-state p   { font-size: 0.9rem; }

    /* Loading */
    .spinner {
      width: 16px; height: 16px; border: 2px solid #238636;
      border-top-color: transparent; border-radius: 50%;
      animation: spin 0.7s linear infinite; display: inline-block; margin-right: 6px;
    }
    @keyframes spin { to { transform: rotate(360deg); } }
  </style>
</head>
<body>
<header>
  <h1>⚡ Smart Code Analyzer</h1>
  <span>Python static analysis • bug detection • optimization suggestions</span>
</header>

<main>
  <!-- Editor -->
  <div class="editor-panel">
    <div class="panel-header">
      <span>Python Editor</span>
      <span id="line-count">0 lines</span>
    </div>
    <textarea id="code" spellcheck="false" placeholder="# Paste or type your Python code here...

def example(data):
    result = []
    unused_var = 42
    for i in range(len(data)):
        result.append(data[i] * 2)
    return result
"></textarea>
    <div class="editor-footer">
      <button id="analyze-btn" onclick="analyzeCode()">▶ Analyze</button>
      <button id="clear-btn" onclick="clearAll()">Clear</button>
      <span id="status"></span>
    </div>
  </div>

  <!-- Results -->
  <div class="results-panel">
    <div class="panel-header">
      <span>Analysis Results</span>
      <span id="issue-count"></span>
    </div>
    <div class="results-inner" id="results">
      <div class="empty-state">
        <svg width="48" height="48" viewBox="0 0 24 24" fill="none"
             stroke="#30363d" stroke-width="1.5">
          <circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>
        </svg>
        <p>Paste Python code on the left<br>and click <b>Analyze</b> to get started.</p>
      </div>
    </div>
  </div>
</main>

<script>
const codeArea = document.getElementById('code');
const statusEl = document.getElementById('status');
const resultsEl = document.getElementById('results');

// Line counter
codeArea.addEventListener('input', () => {
  const lines = codeArea.value.split('\\n').length;
  document.getElementById('line-count').textContent = lines + ' lines';
});

// Tab support
codeArea.addEventListener('keydown', e => {
  if (e.key === 'Tab') {
    e.preventDefault();
    const s = codeArea.selectionStart;
    codeArea.value = codeArea.value.substring(0,s) + '    ' + codeArea.value.substring(s);
    codeArea.selectionStart = codeArea.selectionEnd = s + 4;
  }
});

function clearAll() {
  codeArea.value = '';
  resultsEl.innerHTML = `<div class="empty-state">
    <svg width="48" height="48" viewBox="0 0 24 24" fill="none"
         stroke="#30363d" stroke-width="1.5">
      <circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>
    </svg><p>Paste Python code on the left<br>and click <b>Analyze</b> to get started.</p></div>`;
  document.getElementById('issue-count').textContent = '';
}

async function analyzeCode() {
  const code = codeArea.value.trim();
  if (!code) { statusEl.textContent = 'Nothing to analyze.'; return; }

  const btn = document.getElementById('analyze-btn');
  btn.disabled = true;
  statusEl.innerHTML = '<span class="spinner"></span>Analyzing…';

  try {
    const res = await fetch('/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code })
    });
    const data = await res.json();
    if (data.error) {
      renderError(data.error);
    } else {
      renderResults(data);
    }
  } catch(err) {
    renderError('Network error: ' + err.message);
  } finally {
    btn.disabled = false;
    statusEl.textContent = '';
  }
}

function renderError(msg) {
  resultsEl.innerHTML = `<div style="color:#f85149;padding:20px">
    <strong>Error:</strong> ${escHtml(msg)}</div>`;
}

function renderResults(d) {
  const total = d.summary.total;
  document.getElementById('issue-count').textContent =
    total + ' issue' + (total !== 1 ? 's' : '');

  const gradeClass = 'grade-' + (d.score >= 90 ? 'A' : d.score >= 75 ? 'B' :
                                  d.score >= 60 ? 'C' : d.score >= 40 ? 'D' : 'F');
  const grade      =            (d.score >= 90 ? 'A' : d.score >= 75 ? 'B' :
                                  d.score >= 60 ? 'C' : d.score >= 40 ? 'D' : 'F');

  let html = `
  <div class="score-card">
    <div class="score-circle ${gradeClass}">${d.score}</div>
    <div class="score-details">
      <h2>Grade ${grade} — ${gradeLabel(d.score)}</h2>
      <p>${d.filename}</p>
      <div class="badge-row">
        <span class="badge badge-high">High: ${d.summary.high}</span>
        <span class="badge badge-medium">Medium: ${d.summary.medium}</span>
        <span class="badge badge-low">Low: ${d.summary.low}</span>
      </div>
    </div>
  </div>

  <div class="section-title">Metrics</div>
  <div class="metrics-grid">
    ${metricItem('Lines', d.metrics.total_lines)}
    ${metricItem('Functions', d.metrics.total_functions)}
    ${metricItem('Classes', d.metrics.total_classes)}
    ${metricItem('Imports', d.metrics.total_imports)}
    ${metricItem('Max fn lines', d.metrics.max_function_lines)}
    ${metricItem('Docstrings', Math.round(d.metrics.docstring_coverage*100)+'%')}
    ${metricItem('Worst complexity', d.metrics.worst_complexity)}
  </div>`;

  // Complexity table
  if (d.complexity && Object.keys(d.complexity).length > 0) {
    html += `<div class="section-title">Complexity Estimates</div>
    <table class="complexity-table">
      <tr><th>Function</th><th>Complexity</th></tr>`;
    for (const [fn, comp] of Object.entries(d.complexity)) {
      html += `<tr><td>${escHtml(fn)}</td><td class="${compClass(comp)}">${comp}</td></tr>`;
    }
    html += `</table>`;
  }

  // Issues
  html += `<div class="section-title">Issues</div>`;
  if (d.issues.length === 0) {
    html += `<div style="color:#3fb950;padding:16px;text-align:center">
               ✓ No issues detected!</div>`;
  } else {
    for (const issue of d.issues) {
      html += renderIssue(issue);
    }
  }

  resultsEl.innerHTML = html;
}

function renderIssue(i) {
  return `
  <div class="issue-card ${i.severity.toLowerCase()}">
    <div class="issue-top">
      <span class="issue-category">${escHtml(i.category)}</span>
      <span class="issue-line">line ${i.line}</span>
    </div>
    <div class="issue-message">${escHtml(i.message)}</div>
    ${i.code_snippet ? `<div class="issue-snippet">${escHtml(i.code_snippet.trim())}</div>` : ''}
    <div class="issue-suggestion">${escHtml(i.suggestion)}</div>
  </div>`;
}

function metricItem(label, value) {
  return `<div class="metric-item">
    <div class="m-label">${label}</div>
    <div class="m-value">${value ?? '—'}</div>
  </div>`;
}

function compClass(c) {
  if (c==='O(1)'||c==='O(log n)') return 'comp-good';
  if (c==='O(n)'||c==='O(n log n)') return 'comp-ok';
  if (c==='O(n²)') return 'comp-warn';
  return 'comp-bad';
}

function gradeLabel(s) {
  if (s>=90) return 'Excellent';
  if (s>=75) return 'Good';
  if (s>=60) return 'Acceptable';
  if (s>=40) return 'Needs Work';
  return 'Poor';
}

function escHtml(s) {
  return String(s)
    .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/"/g,'&quot;').replace(/'/g,'&#039;');
}
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route("/analyze", methods=["POST"])
def analyze():
    data = request.get_json(force=True, silent=True)
    if not data or "code" not in data:
        return jsonify({"error": "Request body must be JSON with a 'code' field."}), 400

    source = data["code"]
    if not source.strip():
        return jsonify({"error": "Code field is empty."}), 400
    if len(source) > 500_000:
        return jsonify({"error": "Code too large (max 500 KB)."}), 413

    try:
        result = analyze_code(source, filename="<web input>")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 422

    return jsonify(to_dict(result))


@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "smart-code-analyzer"})


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"Starting Smart Code Analyzer web app on http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=True)

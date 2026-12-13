import React, { useState } from "react";
import { API } from "../api.js";

const messages = {
  ready: "GPU check passed",
  runtime_unavailable: "No working GPU runtime. Check the driver and installation.",
  expected_gtx: "The active CUDA device is not a GTX.",
  expected_rocm: "ROCm was unavailable. Check Radeon setup and driver.",
  idol_disabled: "This GPU does not meet the Idol memory requirement.",
};

export function saveReport(report, filename) {
  const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename || "Budget3D-GPU-" + report.target + ".json";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

export default function GpuCheck({ busy }) {
  const [target, setTarget] = useState("current");
  const [running, setRunning] = useState(false);
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  async function check() {
    setRunning(true);
    setError("");
    setReport(null);
    try {
      const response = await fetch(API + "/api/gpu/check?target=" + target, { method: "POST" });
      const result = await response.json();
      if (!response.ok || !result.gpu) {
        throw Error(typeof result.detail === "string" ? result.detail : "GPU check unavailable.");
      }
      setReport(result);
    } catch (e) {
      setError(e.message || "GPU check failed.");
    } finally {
      setRunning(false);
    }
  }
  return (
    <div style={{ padding: "10px 0", display: "grid", gap: 7 }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
        <label className="prop-key" htmlFor="gpu-check-target">GPU diagnostics</label>
        <select id="gpu-check-target" value={target} disabled={running}
          style={{ marginLeft: "auto", background: "var(--bg-input)", color: "var(--text)", padding: 5 }}
          onChange={e => { setTarget(e.target.value); setReport(null); setError(""); }}>
          <option value="current">Current preference</option>
          <option value="gtx">GeForce GTX</option>
          <option value="radeon">Radeon ROCm</option>
        </select>
        <button type="button" className="btn-ghost" disabled={busy || running} onClick={check}>
          {running ? "Checking…" : "Run check"}
        </button>
      </div>
      <div role="status" style={{ fontSize: "0.75rem", lineHeight: 1.5, color: "var(--dim)" }}>
        {error ? <span style={{ color: "var(--bad)" }}>{error}</span> : running
          ? "Testing the GPU in a separate process. This can take several minutes."
          : report ? <>
            <span style={{ color: report.status === "ready" && !report.fallback ? "var(--ok)" : "var(--text)" }}>
              {messages[report.status] || "GPU check failed"}
              {report.fallback && " · Fell back to CUDA"}
            </span>
            {report.gpu.available && <div>{report.gpu.name} · {report.gpu.runtime} · {report.gpu.vram_gb} GiB</div>}
            <div>Hardware and driver details only. No generation was run.</div>
            <button type="button" className="btn-ghost" onClick={() => saveReport(report)}>Save JSON report</button>
          </> : busy ? "Wait for generation to finish." : "Checks runtime compatibility locally without changing your preference."}
      </div>
    </div>
  );
}

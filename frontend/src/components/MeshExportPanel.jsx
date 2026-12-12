import React, { useEffect, useRef, useState } from "react";
import { startMeshExport, meshExportStatus, cancelMeshExport, meshDownloadUrl } from "../api.js";
import { DownloadSaveIcon } from "./Icons.jsx";

export default function MeshExportPanel({ jobId }) {
  const [settings, setSettings] = useState({
    quality: "standard",
    texture_size: 2048,
    target_faces: 50000,
    format: "glb",
  });
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");
  const [requesting, setRequesting] = useState(false);
  const mounted = useRef(true);
  const active = requesting || (job && !["done", "error", "cancelled"].includes(job.status));

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    if (!job || ["done", "error", "cancelled"].includes(job.status)) return;
    let stopped = false;
    let timer;
    async function poll() {
      try {
        const next = await meshExportStatus(job.export_id);
        if (stopped) return;
        setJob(next);
        setError("");
        if (["done", "error", "cancelled"].includes(next.status)) return;
      } catch (e) {
        if (!stopped) setError(`${e.message} — reconnecting…`);
      }
      if (!stopped) timer = setTimeout(poll, 1000);
    }
    timer = setTimeout(poll, 500);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [job?.export_id, job?.status]);

  function change(key, value) {
    setSettings((s) => ({ ...s, [key]: value }));
    setJob(null);
    setError("");
  }

  async function start() {
    setRequesting(true);
    setError("");
    setJob(null);
    try {
      const result = await startMeshExport(jobId, settings);
      if (mounted.current) setJob(result);
    } catch (e) {
      if (mounted.current) setError(e.message);
    } finally {
      if (mounted.current) setRequesting(false);
    }
  }

  async function cancel() {
    try {
      const next = await cancelMeshExport(job.export_id);
      if (mounted.current) {
        setJob(next);
        setError("");
      }
    } catch (e) {
      if (mounted.current) setError(e.message);
    }
  }

  return (
    <div className="bake-drawer" aria-label="Mesh export">
      <div className="bake-controls">
        <label>
          Quality
          <select value={settings.quality} disabled={active} onChange={(e) => change("quality", e.target.value)}>
            <option value="draft">Draft · 24 views</option>
            <option value="standard">Standard · 48 views</option>
            <option value="high">High · 72 views</option>
          </select>
        </label>
        <label>
          Texture
          <select value={settings.texture_size} disabled={active} onChange={(e) => change("texture_size", Number(e.target.value))}>
            <option value={1024}>1K</option>
            <option value={2048}>2K</option>
            <option value={4096}>4K</option>
          </select>
        </label>
        <label>
          Triangles
          <select value={settings.target_faces} disabled={active} onChange={(e) => change("target_faces", Number(e.target.value))}>
            <option value={10000}>10,000</option>
            <option value={50000}>50,000</option>
            <option value={100000}>100,000</option>
            <option value={200000}>200,000</option>
          </select>
        </label>
        <label>
          Format
          <select value={settings.format} disabled={active} onChange={(e) => change("format", e.target.value)}>
            <option value="glb">GLB (embedded)</option>
            <option value="obj">OBJ + MTL (ZIP)</option>
          </select>
        </label>
        <button type="button" className="btn-cosmic compact" disabled={active} onClick={start}>
          {requesting ? "Starting…" : "Bake Textured Mesh"}
        </button>
        {job && active && (
          <button type="button" className="btn-ghost" onClick={cancel}>
            Cancel
          </button>
        )}
        {job?.status === "done" && (
          <a
            className="btn-cosmic compact"
            href={meshDownloadUrl(job.export_id)}
            download={`budget3d_${jobId}.${job.settings.format === "obj" ? "obj.zip" : "glb"}`}
          >
            <DownloadSaveIcon size={14} />
            Save {job.settings.format === "obj" ? "OBJ (.zip)" : ".glb"} to PC
          </a>
        )}
      </div>

      {job && (
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", fontSize: "0.73rem", color: "var(--dim)" }} role="status">
          <span>
            {job.message} {active && `${Math.round(job.progress * 100)}%`}
          </span>
          {active && (
            <div className="progress-bar-track" style={{ maxWidth: 200, height: 6 }}>
              <div className="progress-bar-fill" style={{ width: `${Math.round(job.progress * 100)}%` }} />
            </div>
          )}
          {job.status === "done" && (
            <span>
              {job.info.triangles?.toLocaleString()} tris · {job.info.texture_size}px · {Math.round((job.info.texture_coverage || 0) * 100)}% coverage
            </span>
          )}
          {job.error && <span style={{ color: "var(--bad)" }}>{job.error}</span>}
        </div>
      )}
      {error && <div className="inline-alert bad">{error}</div>}
    </div>
  );
}

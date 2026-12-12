import React from "react";
import { useLanguage } from "../i18n.jsx";

const QUALITIES = ["low", "medium", "high", "custom"];
const MESH_PRESETS = [
  { name: "Preview", resolution: 1024, texture_size: 1024, target_faces: 50000, steps: 12, desc: "50K triangles · 1K texture · 12 steps" },
  { name: "Detail", resolution: 1024, texture_size: 2048, target_faces: 200000, steps: 20, desc: "200K triangles · 2K texture · 20 steps" },
  { name: "Maximum", resolution: 1024, texture_size: 4096, target_faces: 500000, steps: 24, desc: "500K triangles · 4K texture · 24 steps · more memory" },
];

const ENGINE_META = {
  trellis2: {
    title: "TRELLIS.2 · Geometry & textures",
    subtitle: "Local BF16 weights · CPU/RAM offloading. Transparent PNG/WebP images give the cleanest input.",
    notReadyKey: "engine.notReady.trellis2",
  },
  pixal3d: {
    title: "Pixal3D (INT8 ConvRot) · Geometry & textures",
    subtitle: "Local INT8 quantized Pixal3D model · Single-view → Y-up textured mesh.",
    notReadyKey: "engine.notReady.pixal3d",
  },
  pixal3d_multiview: {
    title: "Pixal3D Multi-View (INT8 ConvRot) · Geometry & textures",
    subtitle: "Local INT8 Multi-View model · Front/Left/Back/Right views → Y-up textured mesh.",
    notReadyKey: "engine.notReady.pixal3d_multiview",
  },
};

export default function SettingsPanel({ params, setParams, gpu, engines, disabled, onGenerate, qualityLabels }) {
  const { t } = useLanguage();
  const isCustom = params.quality === "custom";
  const rec = gpu?.recommended_preset;
  const isMeshEngine = params.engine !== "budget3d";
  const isPixal = params.engine === "pixal3d" || params.engine === "pixal3d_multiview";
  const engineStatus = engines?.[params.engine];
  const meta = ENGINE_META[params.engine];

  function onEngineChange(nextEngine) {
    setParams((p) => {
      const next = { ...p, engine: nextEngine };
      if (nextEngine === "trellis2" && Number(p.resolution) > 1024) {
        next.resolution = 1024;
      }
      if (nextEngine === "pixal3d" && (!p.fov || Number(p.fov) === 20)) {
        next.fov = 49.13;
      }
      if (nextEngine === "pixal3d_multiview" && (!p.fov || Number(p.fov) === 49.13)) {
        next.fov = 20;
      }
      return next;
    });
  }

  return (
    <section className="card">
      <div className="advanced engine-settings">
        <label>AI model
          <select value={params.engine} onChange={(e) => onEngineChange(e.target.value)}>
            <option value="budget3d">Budget3D · Idol / Turbo</option>
            <option value="trellis2">Microsoft TRELLIS.2 · textured mesh</option>
            <option value="pixal3d">Pixal3D (INT8) · Single-view mesh</option>
            <option value="pixal3d_multiview">Pixal3D Multi-View (INT8) · 4-view mesh</option>
          </select>
        </label>
      </div>
      {isMeshEngine ? <>
        <h2>{meta.title}</h2>
        <p className="dim">{meta.subtitle}</p>
        {!engineStatus?.ready && <p className="export-error" role="status">{t(meta.notReadyKey)}</p>}
        <div className="quality-row" aria-label="Mesh quality presets">
          {MESH_PRESETS.map(({ name, desc, ...values }) => <button key={name}
            className={`quality ${Object.entries(values).every(([key, value]) => Number(params[key]) === value) ? "selected" : ""}`}
            onClick={() => setParams((p) => ({ ...p, ...values, smooth_normals: true, clean_surface: true }))}>
            <div className="q-name">{name}</div><div className="q-desc">{desc}</div>
          </button>)}
        </div>
        <div className="export-settings">
          <label>Geometry resolution<select value={params.resolution} onChange={(e) => setParams((p) => ({ ...p, resolution: Number(e.target.value) }))}>
            <option value={512}>512 · less memory</option>
            <option value={1024}>1024 · more detail</option>
            {isPixal && <option value={1536}>1536 · ultra detail</option>}
          </select></label>
          <label>Texture size<select value={params.texture_size} onChange={(e) => setParams((p) => ({ ...p, texture_size: Number(e.target.value) }))}>
            <option value={1024}>1K · 1024</option><option value={2048}>2K · 2048</option><option value={4096}>4K · 4096</option>
          </select></label>
          <label>Target triangles<select value={params.target_faces} onChange={(e) => setParams((p) => ({ ...p, target_faces: Number(e.target.value) }))}>
            <option value={10000}>10,000</option><option value={50000}>50,000</option><option value={100000}>100,000</option><option value={200000}>200,000</option><option value={500000}>500,000</option>
          </select></label>
        </div>
        <div className="advanced">
          <label>Sampling steps<input type="number" min={1} max={50} value={params.steps}
            onChange={(e) => setParams((p) => ({ ...p, steps: e.target.value }))} /></label>
          {isPixal && (
            <label>Camera FOV (°)<input type="number" min={1} max={170} step="0.1" value={params.fov}
              onChange={(e) => setParams((p) => ({ ...p, fov: e.target.value }))} /></label>
          )}
          <label>Seed<input type="number" placeholder="random" value={params.seed}
            onChange={(e) => setParams((p) => ({ ...p, seed: e.target.value }))} /></label>
          <label className="check">
            <input type="checkbox" checked={params.remove_bg && engineStatus?.bg_removal_ready !== false}
              disabled={engineStatus?.bg_removal_ready === false}
              onChange={(e) => setParams((p) => ({ ...p, remove_bg: e.target.checked }))} />
            Automatic background removal (BiRefNet){engineStatus?.bg_removal_ready === false ? ` — ${t("mesh.hint.bgRemovalMissing")}` : ""}
          </label>
          <label className="check"><input type="checkbox" checked={params.offload}
            onChange={(e) => setParams((p) => ({ ...p, offload: e.target.checked }))} />CPU / RAM offloading</label>
          <label className="check"><input type="checkbox" checked={params.smooth_normals}
            onChange={(e) => setParams((p) => ({ ...p, smooth_normals: e.target.checked }))} />Smooth surface shading</label>
          <label className="check"><input type="checkbox" checked={params.clean_surface}
            onChange={(e) => setParams((p) => ({ ...p, clean_surface: e.target.checked }))} />Clean surface geometry</label>
          <p className="dim">{t("legacy.bgRemovalHint")}</p>
          <p className="dim">{t("legacy.surfaceCleanupHint")}</p>
        </div>
      </> : <>
      <h2>{t("legacy.qualityHeading")}</h2>
      {rec && <p className="dim">{t("legacy.gpuRecommended", { vram: gpu.vram_gb })} <strong>{rec}</strong></p>}

      <div className="quality-row">
        {QUALITIES.map((q) => (
          <button
            key={q}
            className={`quality ${params.quality === q ? "selected" : ""}`}
            onClick={() => setParams((p) => ({ ...p, quality: q, budget: q === "low" ? 0.4 : q === "medium" ? 0.5 : q === "high" ? 1.0 : p.budget }))}
          >
            <div className="q-name">{qualityLabels[q].name}</div>
            <div className="q-desc">{qualityLabels[q].desc}</div>
          </button>
        ))}
      </div>

      <details className="advanced">
        <summary>⚙️ Advanced</summary>
        <label>
          Token budget: <strong>{Math.round(params.budget * 100)}%</strong>
          <input
            type="range" min="6.25" max="100" step="3.125"
            value={params.budget * 100}
            disabled={!isCustom}
            onChange={(e) => setParams((p) => ({ ...p, budget: Number(e.target.value) / 100 }))}
          />
          <span className="dim">{t("gsplat.budgetHint.custom")}</span>
        </label>
        <label>
          Seed (reproducible results):
          <input
            type="number" placeholder="random"
            value={params.seed}
            onChange={(e) => setParams((p) => ({ ...p, seed: e.target.value }))}
          />
        </label>
        <label>
          Mode:
          <select value={params.mode} onChange={(e) => setParams((p) => ({ ...p, mode: e.target.value }))}>
            <option value="product">Product / object render</option>
            <option value="real">Real photograph (Idol crop)</option>
          </select>
        </label>
        <label className="check">
          <input
            type="checkbox" checked={params.fast && gpu?.triton}
            disabled={!gpu?.triton}
            onChange={(e) => setParams((p) => ({ ...p, fast: e.target.checked }))}
          />
          Fast inference (bf16 + fused attention + torch.compile){gpu?.triton ? "" : t("legacy.tritonOffSuffix")}
        </label>
      </details>
      </>}

      <button className="btn primary big" disabled={disabled || (isMeshEngine && !engineStatus?.ready)} onClick={onGenerate}>
        {disabled
          ? (params.engine === "pixal3d_multiview" ? t("legacy.missingMultiView") : t("legacy.missingImage"))
          : t("legacy.generateBtn")}
      </button>
    </section>
  );
}

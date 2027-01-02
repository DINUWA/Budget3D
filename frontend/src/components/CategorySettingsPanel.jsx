import React, { useState } from "react";
import DropZone from "./DropZone.jsx";
import MeshDropZone from "./MeshDropZone.jsx";
import MultiViewDropZone from "./MultiViewDropZone.jsx";
import { FolderAssetsIcon, SparkleIcon } from "./Icons.jsx";
import { GREY_CLAY_PROMPT } from "../constants/clayPrompt.js";
import { useLanguage } from "../i18n.jsx";

const REFINE_PRESETS = [
  {
    name: "Fast 1024",
    resolution: 1024,
    stage_mode: "single_stage",
    steps: 8,
    accel_mode: "fast",
    max_tokens: 120000,
    desc: "1024 · 8 steps · Fast INT8",
  },
  {
    name: "Balanced 1536",
    resolution: 1536,
    stage_mode: "single_stage",
    steps: 8,
    accel_mode: "lossless",
    max_tokens: 150000,
    desc: "1536 · 8 steps · Lossless",
  },
  {
    name: "Max Detail",
    resolution: 1536,
    stage_mode: "cascade",
    steps: 16,
    accel_mode: "lossless",
    max_tokens: 150000,
    desc: "1536 Cascade · 16 steps",
  },
];

const VEC_PRESETS = [
  { name: "Fast", latents: 4096, steps: 20 },
  { name: "Balanced", latents: 4096, steps: 30 },
  { name: "High", latents: 4096, steps: 50 },
];

const MESH_MODELS = [
  { id: "trellis2", label: "TRELLIS.2", desc: "Local BF16 · Geometry & PBR texture" },
  { id: "pixal3d", label: "Pixal3D", desc: "INT8 ConvRot · Single-view Y-up mesh" },
  { id: "vecshape", label: "VecShape", desc: "Single image · Untextured GLB · FP16" },
  { id: "pixal3d_multiview", label: "4-View", desc: "Pixal3D Multi-View · Front/Left/Back/Right" },
];

const MESH_PRESETS = [
  { name: "Preview", resolution: 1024, texture_size: 1024, target_faces: 50000, steps: 12, desc: "50K · 1K · 12s" },
  { name: "Detail", resolution: 1024, texture_size: 2048, target_faces: 200000, steps: 20, desc: "200K · 2K · 20s" },
  { name: "Maximum", resolution: 1024, texture_size: 4096, target_faces: 500000, steps: 24, desc: "500K · 4K · 24s" },
];

function MeshQuality({ presets, settings, onChange }) {
  const match = !settings.custom && presets.find(({ name, desc, ...values }) =>
    Object.entries(values).every(([key, value]) => Number(settings[key]) === value)
  );
  return (
    <div className="preset-grid two-col" aria-label="Mesh quality presets">
      {[...presets, { name: "Custom", desc: "Manual settings" }].map(({ name, desc, ...values }) => {
        const custom = name === "Custom";
        const selected = custom ? !match : match?.name === name;
        return (
          <button key={name} type="button" aria-pressed={selected}
            className={`preset-chip ${selected ? "selected" : ""}`}
            onClick={() => onChange({ ...values, custom })}>
            <div className="p-title">{name}</div>
            <div className="p-sub">{desc ?? `${values.steps} steps`}</div>
          </button>
        );
      })}
    </div>
  );
}

const GS_QUALITIES = [
  { key: "low", name: "Low", desc: "Idol-Turbo · 5 steps · 40% tokens (~6.6GB)" },
  { key: "medium", name: "Medium", desc: "Idol · 50 steps · 50% tokens (~8.5GB)" },
  { key: "high", name: "High", desc: "Idol · 50 steps · 100% tokens (~10.5GB)" },
  { key: "custom", name: "Custom", desc: "Budget slider (6.25%–100%)" },
];

const ENGINE_NOT_READY_KEYS = {
  trellis2: "engine.notReady.trellis2",
  vecshape: "engine.notReady.vecshape",
  pixal3d: "engine.notReady.pixal3d",
  pixal3d_multiview: "engine.notReady.pixal3d_multiview",
};

function ToggleSwitch({ label, hint, checked, disabled, onChange }) {
  return (
    <label className={`toggle-row ${disabled ? "disabled" : ""}`}>
      <span className="toggle-text">
        <span>{label}</span>
        {hint && <span className="toggle-hint">{hint}</span>}
      </span>
      <span className="switch">
        <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
        <span className="switch-track" />
      </span>
    </label>
  );
}

export default function CategorySettingsPanel({
  category,
  params,
  setParams,
  onMeshEngineChange,
  imageParams,
  setImageParams,
  textureParams,
  setTextureParams,
  refineParams,
  setRefineParams,
  gpu,
  backend,
  file,
  filePreview,
  onSelectFile,
  onClearFile,
  clayFile,
  clayPreview,
  onSelectClayFile,
  onClearClayFile,
  onGenerateGreyClay,
  onCancelGreyClay,
  clayGenerating,
  clayJob,
  clayMagicPrompt,
  setClayMagicPrompt,
  clayNotice,
  refineMeshFile,
  onSelectRefineMesh,
  onClearRefineMesh,
  multiFiles,
  multiPreviews,
  onSelectMultiFile,
  onClearMultiFile,
  hasInput,
  isGenerating,
  onGenerate,
  activeProject,
  onOpenCreateProject,
}) {
  const { t } = useLanguage();
  const engines = backend?.engines;
  const isImageGen = category === "image_gen";
  const isMesh = category === "mesh";
  const isGsplat = category === "gsplat";
  const isRefine = category === "mesh_refine";
  const isTexture = category === "texture";

  const activeMeshEngine = params.engine === "budget3d" ? "trellis2" : params.engine;
  const isVec = isMesh && activeMeshEngine === "vecshape";
  const vec = params.vecshape;
  const setVec = (patch) => setParams((p) => ({ ...p, vecshape: { ...p.vecshape, ...patch } }));
  const editVec = (patch) => setVec({ ...patch, custom: true });
  const editMesh = (patch) => setParams((p) => ({ ...p, ...patch, custom: true }));
  const isMultiView = isMesh && activeMeshEngine === "pixal3d_multiview";
  const isPixal = isMesh && (activeMeshEngine === "pixal3d" || activeMeshEngine === "pixal3d_multiview");
  const engineStatus = isMesh ? engines?.[activeMeshEngine] : isRefine ? engines?.direct3d_v3 : null;
  const imageGen = engines?.image_gen;
  const imageEdit = engines?.image_edit;
  const imageEditReady = Boolean(imageEdit?.ready);
  const clayPromptText = engines?.image_edit?.prompt || GREY_CLAY_PROMPT;
  const [showClayPrompt, setShowClayPrompt] = useState(false);
  const [copiedClayPrompt, setCopiedClayPrompt] = useState(false);
  const rec = gpu?.recommended_preset;
  const gpuPlan = isTexture ? null : gpu?.engines?.[isMesh ? activeMeshEngine : isRefine ? "direct3d_v3" : "budget3d"];
  const gpuBlocked = gpuPlan ? !gpuPlan.enabled : backend && !backend.cuda_available;

  async function copyClayPrompt() {
    try {
      await navigator.clipboard.writeText(clayPromptText);
      setCopiedClayPrompt(true);
      setTimeout(() => setCopiedClayPrompt(false), 1800);
    } catch {
      /* ignore clipboard error */
    }
  }

  const meshValues = isVec ? vec : params;
  const faces = Number(meshValues.target_faces);
  const originalMesh = faces === 0;
  const minFaces = isVec ? 10000 : 1000;
  const meshError = !isMesh ? null
    : !originalMesh && (!Number.isInteger(faces) || faces < minFaces)
      ? `Enter at least ${minFaces.toLocaleString()} triangles or leave blank for the original mesh.`
    : !Number.isInteger(Number(meshValues.steps)) || meshValues.steps < 1 || meshValues.steps > 50
      ? "Enter 1–50 sampling steps."
    : isVec && (vec.guidance === "" || vec.guidance < 0 || vec.guidance > 15)
      ? "Enter guidance between 0 and 15."
    : isPixal && (params.fov === "" || params.fov < 1 || params.fov > 170)
      ? "Enter a camera FOV between 1° and 170°."
    : !Number.isInteger(Number(params.seed)) ? "Enter a whole number for the seed." : null;

  const headerMeta = {
    image_gen: { title: "Image Generator", pill: "Ideogram 4.6" },
    mesh: { title: "Mesh Model", pill: MESH_MODELS.find((m) => m.id === activeMeshEngine)?.label },
    gsplat: { title: "3DGS Model", pill: "Budget3D" },
    mesh_refine: { title: "3D Mesh Refine", pill: "Direct3D-V3" },
    texture: { title: "Texture Generation", pill: "UltraTex" },
  }[category];

  const generateDisabled =
    isGenerating ||
    clayGenerating ||
    !hasInput ||
    Boolean(meshError) ||
    (isTexture && !engines?.ultratex?.ready) ||
    (isImageGen && !imageGen?.ready) ||
    ((isMesh || isRefine) && !engineStatus?.ready) ||
    gpuBlocked;

  return (
    <aside className="settings-sidebar" aria-label="Category settings">
      <div className="panel-header">
        <div className="panel-title-wrap">
          <span className="panel-title-icon">
            <SparkleIcon size={14} />
          </span>
          <span className="panel-title">{headerMeta.title}</span>
        </div>
        <span className="panel-pill">{headerMeta.pill}</span>
      </div>

      <div className="settings-scroll">
        {isImageGen && (
          <div className="image-gen-settings">
            <label>
              <span>Prompt</span>
              <textarea
                rows={7}
                maxLength={16000}
                placeholder="Describe the image you want to generate"
                value={imageParams.prompt}
                onChange={(e) => setImageParams((p) => ({ ...p, prompt: e.target.value }))}
              />
            </label>
            <label>
              <span>Canvas</span>
              <select
                value={imageParams.canvas}
                onChange={(e) => setImageParams((p) => ({ ...p, canvas: e.target.value }))}
              >
                <option value="512x512">Square · 512 × 512</option>
                <option value="640x384">Landscape · 640 × 384</option>
                <option value="384x640">Portrait · 384 × 640</option>
              </select>
            </label>
            {imageGen?.magic_prompt && (
              <ToggleSwitch
                label="Magic Prompt"
                hint="Expand the prompt with the local Qwen encoder."
                checked={imageParams.magicPrompt}
                onChange={(magicPrompt) => setImageParams((p) => ({ ...p, magicPrompt }))}
              />
            )}
            {imageGen?.error && <div className="inline-alert bad">{imageGen.error}</div>}
          </div>
        )}

        {isTexture && (
          <>
            <div className="inline-alert info">{t("texture.info")}</div>
            {backend && !engines?.ultratex?.ready && (
              <div className="inline-alert warn" style={{ overflowWrap: "anywhere" }}>
                UltraTex unavailable · {engines?.ultratex?.missing?.[0] || "Restart the updated backend"}
              </div>
            )}
            <div className="setting-section">
              <div className="section-label">1 · 3D Mesh</div>
              <MeshDropZone glbOnly file={refineMeshFile} onFile={onSelectRefineMesh} onClear={onClearRefineMesh} />
              {refineMeshFile && !/\.glb$/i.test(refineMeshFile.name) && (
                <div className="inline-alert warn">UltraTex requires a GLB mesh.</div>
              )}
            </div>
            <div className="setting-section">
              <div className="section-label">2 · Front reference</div>
              <DropZone file={file} preview={filePreview} onFile={onSelectFile} onClear={onClearFile}
                title="Upload or Drop Reference" subtitle="JPG · PNG · WEBP" compact />
            </div>
            <div className="setting-section">
              <div className="section-label">3 · PBR textures</div>
              <div className="field-grid">
                <label>Texture size
                  <select value={textureParams.texture_size}
                    onChange={e => setTextureParams({ ...textureParams, texture_size: Number(e.target.value) })}>
                    {[1024, 2048, 4096].map(size => <option key={size} value={size}>{size} px</option>)}
                  </select>
                </label>
                <label>Steps
                  <select value={textureParams.steps}
                    onChange={e => setTextureParams({ ...textureParams, steps: Number(e.target.value) })}>
                    {[4, 8, 12, 25].map(n => <option key={n}>{n}</option>)}
                  </select>
                </label>
                <label>Seed
                  <input type="number" min="0" max="2147483647" placeholder="random" value={textureParams.seed}
                    onChange={e => setTextureParams({ ...textureParams, seed: e.target.value })} />
                </label>
              </div>
            </div>
          </>
        )}

        {isMesh && (
          <>
            <div className="segmented mesh-engines" role="tablist" aria-label="Mesh model engine">
              {MESH_MODELS.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  role="tab"
                  aria-selected={activeMeshEngine === m.id}
                  className={`seg-btn ${activeMeshEngine === m.id ? "active" : ""}`}
                  onClick={() => onMeshEngineChange(m.id)}
                >
                  {m.label}
                </button>
              ))}
            </div>

            <div style={{ fontSize: "0.72rem", color: "var(--dim)" }}>
              {MESH_MODELS.find((m) => m.id === activeMeshEngine)?.desc}
            </div>

            {isMultiView ? (
              <MultiViewDropZone
                files={multiFiles}
                previews={multiPreviews}
                onSelect={onSelectMultiFile}
                onClear={onClearMultiFile}
              />
            ) : (
              <DropZone
                file={file}
                preview={filePreview}
                onFile={onSelectFile}
                onClear={onClearFile}
              />
            )}

            {engineStatus && !engineStatus.ready && (
              <div className="inline-alert bad" role="status">
                {t(ENGINE_NOT_READY_KEYS[activeMeshEngine])}
                {isVec && engineStatus.missing_weights?.length > 0 && " " + engineStatus.missing_weights.join(", ")}
              </div>
            )}

            {isVec ? (
              <div className="setting-section">
                <div className="section-label">Geometry quality</div>
                <MeshQuality presets={VEC_PRESETS} settings={vec}
                  onChange={patch => setVec(patch.custom ? patch : { ...patch, target_faces: 0, guidance: 5 })} />
                <div className="field-grid">
                  <label className="field">Latents
                    <select value={vec.latents} onChange={e => editVec({ latents: Number(e.target.value) })}>
                      <option value={4096}>4096 · Default</option>
                      <option value={2048}>2048 · Experimental</option>
                    </select>
                  </label>
                  <label className="field">Sampling Steps
                    <input type="number" min="1" max="50" value={vec.steps}
                      onChange={e => editVec({ steps: e.target.value })} />
                  </label>
                  <label className="field">Guidance
                    <input type="number" min="0" max="15" step="any" value={vec.guidance}
                      onChange={e => editVec({ guidance: e.target.value })} />
                  </label>
                  <label className="field">Seed
                    <input type="number" placeholder="random" value={params.seed}
                      onChange={e => setParams(p => ({ ...p, seed: e.target.value }))} />
                  </label>
                  <label className="field full">Target Triangles
                    {vec.custom ? (
                      <input type="number" min={10000} placeholder="Original mesh"
                        value={vec.target_faces || ""}
                        onChange={e => editVec({ target_faces: e.target.value })} />
                    ) : (
                      <select value={vec.target_faces} onChange={e => editVec({ target_faces: Number(e.target.value) })}>
                        <option value={0}>Original mesh</option>
                        {[10000, 50000, 100000, 200000, 500000].map(n =>
                          <option key={n} value={n}>{n.toLocaleString()}</option>)}
                      </select>
                    )}
                  </label>
                </div>
                <ToggleSwitch label="Background Removal (BiRefNet)"
                  hint={engineStatus?.bg_removal_ready === false ? t("mesh.hint.bgRemovalMissing") : t("vecshape.alpha")}
                  checked={vec.remove_bg && engineStatus?.bg_removal_ready !== false}
                  disabled={engineStatus?.bg_removal_ready === false}
                  onChange={remove_bg => setVec({ remove_bg })} />
                <div className="p-sub">{t("vecshape.memory")}</div>
              </div>
            ) : (<>
            <div className="setting-section">
              <div className="section-label">Quality Presets</div>
              <MeshQuality presets={MESH_PRESETS} settings={params}
                onChange={patch => setParams(p => patch.custom
                  ? { ...p, custom: true }
                  : { ...p, ...patch, smooth_normals: true, clean_surface: true })} />
            </div>

            <div className="setting-section">
              <div className="section-label">Geometry & Texture</div>
              <div className="field-grid">
                <label className="field">
                  Resolution
                  <select
                    value={params.resolution}
                    onChange={(e) => editMesh({ resolution: Number(e.target.value) })}
                  >
                    <option value={512}>512 · Low VRAM</option>
                    <option value={1024}>1024 · Detail</option>
                    {isPixal && <option value={1536}>1536 · Ultra</option>}
                  </select>
                </label>
                <label className="field">
                  Texture Size
                  <select
                    value={params.texture_size}
                    onChange={(e) => editMesh({ texture_size: Number(e.target.value) })}
                  >
                    <option value={1024}>1K · 1024</option>
                    <option value={2048}>2K · 2048</option>
                    <option value={4096}>4K · 4096</option>
                  </select>
                </label>
                <label className="field">
                  Target Triangles
                  {params.custom ? (
                    <input type="number" min={1000} placeholder="Original mesh" value={params.target_faces || ""}
                      onChange={e => editMesh({ target_faces: e.target.value || 0 })} />
                  ) : (
                    <select value={params.target_faces} onChange={e => editMesh({ target_faces: Number(e.target.value) })}>
                      {[10000, 50000, 100000, 200000, 500000].map(n =>
                        <option key={n} value={n}>{n.toLocaleString()}</option>)}
                    </select>
                  )}
                </label>
                <label className="field">
                  Sampling Steps
                  <input
                    type="number"
                    min={1}
                    max={50}
                    value={params.steps}
                    onChange={e => editMesh({ steps: e.target.value })}
                  />
                </label>
                {isPixal && (
                  <label className="field">
                    Camera FOV (°)
                    <input
                      type="number"
                      min={1}
                      max={170}
                      step="any"
                      value={params.fov}
                      onChange={e => editMesh({ fov: e.target.value })}
                    />
                  </label>
                )}
                <label className={`field ${isPixal ? "" : "full"}`}>
                  Seed
                  <input
                    type="number"
                    placeholder="random"
                    value={params.seed}
                    onChange={(e) => setParams((p) => ({ ...p, seed: e.target.value }))}
                  />
                </label>
              </div>
            </div>

            <div className="setting-section">
              <div className="section-label">Processing Options</div>
              <ToggleSwitch
                label="Background Removal (BiRefNet)"
                hint={engineStatus?.bg_removal_ready === false ? t("mesh.hint.bgRemovalMissing") : t("mesh.hint.bgRemovalPhotos")}
                checked={params.remove_bg && engineStatus?.bg_removal_ready !== false}
                disabled={engineStatus?.bg_removal_ready === false}
                onChange={(v) => setParams((p) => ({ ...p, remove_bg: v }))}
              />
              <ToggleSwitch
                label="CPU / RAM Offloading"
                hint={t("mesh.hint.offload")}
                checked={Boolean(gpuPlan?.force_offload || params.offload)}
                disabled={Boolean(gpuPlan?.force_offload)}
                onChange={(v) => setParams((p) => ({ ...p, offload: v }))}
              />
              <ToggleSwitch
                label="Smooth Surface Shading"
                checked={params.smooth_normals}
                onChange={(v) => setParams((p) => ({ ...p, smooth_normals: v }))}
              />
              <ToggleSwitch
                label="Clean Surface Geometry"
                hint={originalMesh ? "Skipped to preserve the original mesh." : undefined}
                disabled={originalMesh}
                checked={!originalMesh && params.clean_surface}
                onChange={(v) => setParams((p) => ({ ...p, clean_surface: v }))}
              />
            </div>
            </>)}
          </>
        )}

        {isGsplat && (
          <>
            <div className="inline-alert info">
              Budget3D · Idol / Turbo — Gaussian Splat (.ply)
              {rec ? ` · GPU (${gpu.vram_gb} GB) recommended: ${rec.toUpperCase()}` : ""}
            </div>

            <DropZone
              file={file}
              preview={filePreview}
              onFile={onSelectFile}
              onClear={onClearFile}
            />

            <div className="setting-section">
              <div className="section-label">Quality Preset</div>
              <div className="preset-grid two-col">
                {GS_QUALITIES.map((q) => (
                  <button
                    key={q.key}
                    disabled={Boolean(gpu?.vram_gb && gpu?.presets?.[q.key]?.min_vram_gb > gpu.vram_gb)}
                    type="button"
                    className={`preset-chip ${params.quality === q.key ? "selected" : ""}`}
                    onClick={() =>
                      setParams((p) => ({
                        ...p,
                        quality: q.key,
                        budget: q.key === "low" ? 0.4 : q.key === "medium" ? 0.5 : q.key === "high" ? 1.0 : p.budget,
                      }))
                    }
                  >
                    <div className="p-title">{q.name}</div>
                    <div className="p-sub">{q.desc}</div>
                  </button>
                ))}
              </div>
            </div>

            <div className="setting-section">
              <div className="section-label">
                <span>Token Budget</span>
                <span style={{ color: "#e9d5ff" }}>{Math.round(params.budget * 100)}%</span>
              </div>
              <label className="field">
                <input
                  type="range"
                  min="6.25"
                  max="100"
                  step="3.125"
                  value={params.budget * 100}
                  disabled={params.quality !== "custom"}
                  onChange={(e) => setParams((p) => ({ ...p, budget: Number(e.target.value) / 100 }))}
                />
                <span style={{ fontSize: "0.68rem", color: "var(--dim)" }}>
                  {params.quality === "custom"
                    ? t("gsplat.budgetHint.custom")
                    : t("gsplat.budgetHint.preset")}
                </span>
              </label>

              <div className="field-grid">
                <label className="field">
                  Mode
                  <select
                    value={params.mode}
                    onChange={(e) => setParams((p) => ({ ...p, mode: e.target.value }))}
                  >
                    <option value="product">Product / Object</option>
                    <option value="real">Real Photo (Idol crop)</option>
                  </select>
                </label>
                <label className="field">
                  Seed
                  <input
                    type="number"
                    placeholder="random"
                    value={params.seed}
                    onChange={(e) => setParams((p) => ({ ...p, seed: e.target.value }))}
                  />
                </label>
              </div>

              <ToggleSwitch
                label="Fast Inference"
                hint={gpu?.triton ? "bf16 + fused attention + torch.compile" : t("gsplat.hint.tritonOff")}
                checked={params.fast && Boolean(gpu?.triton)}
                disabled={!gpu?.triton}
                onChange={(v) => setParams((p) => ({ ...p, fast: v }))}
              />
            </div>
          </>
        )}

        {isRefine && (
          <>
            <div className="inline-alert info">
              {t("refine.infoBanner")}
            </div>

            <div className="setting-section">
              <div className="section-label">1 · Coarse 3D Mesh</div>
              <MeshDropZone
                file={refineMeshFile}
                onFile={onSelectRefineMesh}
                onClear={onClearRefineMesh}
              />
            </div>

            <div className="setting-section">
              <div className="section-label">2 · Color Image</div>
              <DropZone
                file={file}
                preview={filePreview}
                onFile={onSelectFile}
                onClear={onClearFile}
                title="Upload or Drop Color Image"
                subtitle="JPG · PNG · WEBP · Color reference"
                compact
              />
            </div>

            <div className="setting-section">
              <div className="section-label">
                <span>3 · Grey Clay Image</span>
                <span className="panel-pill" style={{ fontSize: "0.62rem" }}>
                  {clayFile ? "Clay Ready" : file ? "Optional / Recommended" : "Best Detail"}
                </span>
              </div>
              <DropZone
                file={clayFile}
                preview={clayPreview}
                onFile={onSelectClayFile}
                onClear={onClearClayFile}
                title="Upload or Drop Grey Clay Image"
                subtitle="JPG · PNG · WEBP · High-relief grey clay"
                compact
              />

              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn-ghost"
                  style={{ flex: 1, justifyContent: "center" }}
                  disabled={!file || clayGenerating || isGenerating || !imageEditReady || !backend?.cuda_available}
                  onClick={onGenerateGreyClay}
                  title={
                    !file
                      ? t("refine.clayBtn.noFile")
                      : imageEditReady
                        ? t("refine.clayBtn.ready")
                        : imageEdit?.error
                  }
                >
                  <SparkleIcon size={13} />
                  <span>
                    {clayGenerating
                      ? `Generating Grey Clay… (${Math.round((clayJob?.progress || 0) * 100)}%)`
                      : "Generate Grey Clay from Color (AI)"}
                  </span>
                </button>
                {clayGenerating && (
                  <button
                    type="button"
                    className="btn-ghost"
                    onClick={onCancelGreyClay}
                  >
                    Cancel
                  </button>
                )}
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => setShowClayPrompt((v) => !v)}
                  title={t("refine.clayPromptTitle")}
                >
                  {showClayPrompt ? "Hide Prompt" : "AI Prompt"}
                </button>
              </div>

              {clayGenerating && (
                <div className="progress-bar-track" style={{ height: 5 }}>
                  <div
                    className="progress-bar-fill"
                    style={{ width: `${Math.round((clayJob?.progress || 0) * 100)}%` }}
                  />
                </div>
              )}

              {imageEdit?.magic_prompt && (
                <ToggleSwitch
                  label="Magic Prompt"
                  hint="Use the color reference to expand the clay edit instructions."
                  checked={clayMagicPrompt}
                  disabled={clayGenerating}
                  onChange={setClayMagicPrompt}
                />
              )}
              {imageEdit?.error && <div className="inline-alert bad">{imageEdit.error}</div>}
              {clayNotice && <div className="inline-alert bad" role="alert">{clayNotice}</div>}

              {showClayPrompt && (
                <div
                  style={{
                    background: "var(--bg-input)",
                    border: "1px solid var(--border-subtle)",
                    borderRadius: 10,
                    padding: 8,
                    display: "flex",
                    flexDirection: "column",
                    gap: 6,
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                    <span style={{ fontSize: "0.68rem", color: "var(--dim)", fontWeight: 600 }}>
                      Color → Grey Clay AI Prompt
                    </span>
                    <button type="button" className="btn-ghost" style={{ padding: "2px 8px", fontSize: "0.68rem" }} onClick={copyClayPrompt}>
                      {copiedClayPrompt ? "Copied ✓" : "Copy Prompt"}
                    </button>
                  </div>
                  <textarea
                    readOnly
                    rows={5}
                    value={clayPromptText}
                    style={{
                      width: "100%",
                      resize: "vertical",
                      fontSize: "0.68rem",
                      lineHeight: 1.4,
                      background: "transparent",
                      color: "var(--text)",
                      border: "none",
                      outline: "none",
                      fontFamily: "inherit",
                    }}
                  />
                </div>
              )}
            </div>

            {engineStatus && !engineStatus.ready && (
              <div className="inline-alert bad" role="status">
                {t("engine.notReady.direct3d_v3")}
              </div>
            )}

            <div className="setting-section">
              <div className="section-label">Refine Presets</div>
              <div className="preset-grid" aria-label="Mesh refiner presets">
                {REFINE_PRESETS.map(({ name, desc, ...values }) => {
                  const selected = Object.entries(values).every(([k, v]) => refineParams[k] === v);
                  return (
                    <button
                      key={name}
                      type="button"
                      className={`preset-chip ${selected ? "selected" : ""}`}
                      onClick={() => setRefineParams((p) => ({ ...p, ...values }))}
                    >
                      <div className="p-title">{name}</div>
                      <div className="p-sub">{desc}</div>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="setting-section">
              <div className="section-label">Refinement Settings</div>
              <div className="field-grid">
                <label className="field">
                  Resolution
                  <select
                    value={refineParams.resolution}
                    onChange={(e) => setRefineParams((p) => ({ ...p, resolution: Number(e.target.value) }))}
                  >
                    <option value={512}>512 · Preview</option>
                    <option value={1024}>1024 · Balanced</option>
                    <option value={1536}>1536 · Max Detail</option>
                  </select>
                </label>
                <label className="field">
                  Stage Mode
                  <select
                    value={refineParams.stage_mode}
                    onChange={(e) => setRefineParams((p) => ({ ...p, stage_mode: e.target.value }))}
                  >
                    <option value="single_stage">Single Stage</option>
                    <option value="cascade">Cascade (512→Res)</option>
                  </select>
                </label>
                <label className="field">
                  Target Triangles
                  <select
                    value={refineParams.target_faces}
                    onChange={(e) => setRefineParams((p) => ({ ...p, target_faces: Number(e.target.value) }))}
                  >
                    <option value={0}>Raw (Full ~1–7M)</option>
                    <option value={100000}>100,000</option>
                    <option value={200000}>200,000</option>
                    <option value={500000}>500,000 (Recommended)</option>
                    <option value={1000000}>1,000,000</option>
                  </select>
                </label>
                <label className="field">
                  Sampling Steps
                  <input
                    type="number"
                    min={1}
                    max={50}
                    value={refineParams.steps}
                    onChange={(e) => setRefineParams((p) => ({ ...p, steps: e.target.value }))}
                  />
                </label>
                <label className="field">
                  Guidance Scale
                  <input
                    type="number"
                    min={0}
                    max={20}
                    step="0.25"
                    value={refineParams.guidance}
                    onChange={(e) => setRefineParams((p) => ({ ...p, guidance: e.target.value }))}
                  />
                </label>
                <label className="field">
                  Guidance Mode
                  <select
                    value={refineParams.guidance_mode}
                    onChange={(e) => setRefineParams((p) => ({ ...p, guidance_mode: e.target.value }))}
                  >
                    <option value="cfg">CFG (Standard)</option>
                    <option value="fdg">FDG (Fine Detail)</option>
                    <option value="apg">APG (Gentle)</option>
                  </select>
                </label>
                <label className="field">
                  Accel Mode
                  <select
                    value={refineParams.accel_mode}
                    onChange={(e) => setRefineParams((p) => ({ ...p, accel_mode: e.target.value }))}
                  >
                    <option value="lossless">Lossless (Triton)</option>
                    <option value="fast">Fast (INT8)</option>
                    <option value="fastest">Fastest (INT8 MLP)</option>
                    <option value="off">Off (FP16)</option>
                  </select>
                </label>
                <label className="field">
                  Max Tokens
                  <input
                    type="number"
                    min={10000}
                    max={300000}
                    step={10000}
                    value={refineParams.max_tokens}
                    onChange={(e) => setRefineParams((p) => ({ ...p, max_tokens: e.target.value }))}
                  />
                </label>
                <label className="field full">
                  Seed
                  <input
                    type="number"
                    placeholder="random"
                    value={refineParams.seed}
                    onChange={(e) => setRefineParams((p) => ({ ...p, seed: e.target.value }))}
                  />
                </label>
              </div>
            </div>

            <div className="setting-section">
              <div className="section-label">Processing Options</div>
              <ToggleSwitch
                label="Sharp Edges (Dual Contouring)"
                hint={t("refine.hint.sharpEdges")}
                checked={refineParams.sharp_edges}
                onChange={(v) => setRefineParams((p) => ({ ...p, sharp_edges: v }))}
              />
              <ToggleSwitch
                label="Background Removal (BiRefNet)"
                hint={engineStatus?.bg_removal_ready === false ? t("mesh.hint.bgRemovalMissing") : t("refine.hint.bgRemovalOpaque")}
                checked={refineParams.remove_bg && engineStatus?.bg_removal_ready !== false}
                disabled={engineStatus?.bg_removal_ready === false}
                onChange={(v) => setRefineParams((p) => ({ ...p, remove_bg: v }))}
              />
              <ToggleSwitch
                label="Clean Coarse Mesh (Remesh 512)"
                hint={t("refine.hint.cleanCoarse")}
                checked={refineParams.clean_coarse}
                disabled={!engineStatus?.helper_ready}
                onChange={(v) => setRefineParams((p) => ({ ...p, clean_coarse: v }))}
              />
              <ToggleSwitch
                label="Smooth Surface Shading"
                hint={t("refine.hint.smoothNormals")}
                checked={refineParams.smooth_normals}
                disabled={!engineStatus?.helper_ready}
                onChange={(v) => setRefineParams((p) => ({ ...p, smooth_normals: v }))}
              />
            </div>
          </>
        )}

        {gpuBlocked && (
          <div className="inline-alert warn">{gpuPlan?.reason || t("gpu.cudaMissing")}</div>
        )}
        {!gpuBlocked && isGsplat && gpuPlan?.sequential && (
          <div className="inline-alert warn">
            {gpuPlan.experimental ? "Experimental " : ""}{gpuPlan.precision.toUpperCase()} mode.
            {gpuPlan.cpu_encoder
              ? "Image encoding runs on CPU. A GPU memory error triggers one retry at a lower token budget."
              : "Stages run separately to reduce GPU memory use."}
          </div>
        )}
      </div>

        <div className="settings-footer">
          {meshError && <div role="alert" className="inline-alert bad">{meshError}</div>}
          {activeProject ? (
            <div className="active-project-footer-chip" title={activeProject.path || activeProject.id}>
              <FolderAssetsIcon size={12} />
              <span>
                {t("projects.savingTo")} <strong>{activeProject.name}</strong>
              </span>
            </div>
          ) : (
            <div className="inline-alert warn" style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <FolderAssetsIcon size={13} />
              <span>{t("projects.requiredHint")}</span>
            </div>
          )}
          {!activeProject ? (
            <button
              type="button"
              className="btn-cosmic"
              onClick={onOpenCreateProject}
            >
              <FolderAssetsIcon size={15} />
              {t("projects.createToGenerate")}
            </button>
          ) : (
            <button
              type="button"
              className="btn-cosmic"
              disabled={generateDisabled}
              onClick={onGenerate}
            >
              <SparkleIcon size={16} />
              {isGenerating
                ? isRefine
                  ? "Refining…"
                  : "Generating…"
                : isTexture
                  ? "Generate Texture"
                : isImageGen
                  ? "Generate Image"
                  : !hasInput
                  ? isRefine
                    ? !refineMeshFile
                      ? t("generate.missing.coarseMesh")
                      : t("generate.missing.colorOrClay")
                    : isMultiView
                      ? t("generate.missing.multiView")
                      : t("generate.missing.image")
                  : isRefine
                    ? "Refine 3D Mesh"
                    : isMesh
                      ? "Generate Mesh Model"
                      : "Generate 3DGS Model"}
            </button>
          )}
        </div>
    </aside>
  );
}

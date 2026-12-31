import React, { useCallback, useEffect, useState } from "react";
import { pauseModelInstall, cancelModelInstall, installModel, listModels, uninstallModel } from "../api.js";
import { SUPPORTED_LANGUAGES, useLanguage } from "../i18n.jsx";
import DistributionStatus from "./DistributionStatus.jsx";
import FirstRun, { needsSetup, resetSetup, setupLabel } from "./FirstRun.jsx";
import GpuCheck, { saveReport } from "./GpuCheck.jsx";
import { RefreshIcon } from "./Icons.jsx";

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${(bytes / 1024 / 1024 / 1024).toFixed(2)} GiB`;
}

export default function SettingsModal({
  open,
  onClose,
  backend,
  gpu,
  isGenerating,
  onModelsChanged,
  onSetup,
}) {
  const { lang, setLang, t } = useLanguage();
  const si = lang === "si";
  const [confirmReset, setConfirmReset] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [resetError, setResetError] = useState(false);
  const [tab, setTab] = useState("general"); // general | models
  const [setup, setSetup] = useState(needsSetup);
  const [suggested, setSuggested] = useState(null);
  const [models, setModels] = useState([]);
  const [pendingAMD, setPendingAMD] = useState(null);
  const [pendingFolder, setPendingFolder] = useState("");
  const [loading, setLoading] = useState(false);
  const [actionError, setActionError] = useState("");
  const [confirmUninstallId, setConfirmUninstallId] = useState(null);

  const refreshModels = useCallback(async () => {
    setLoading(true);
    try {
      const items = await listModels();
      setModels(items);
    } catch (e) {
      setActionError(e.message || "Failed to load models");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setConfirmReset(false);
    setResetError(false);
    if (!open && !setup) return;
    setActionError("");
    setConfirmUninstallId(null);
    refreshModels();
  }, [open, setup, refreshModels]);

  const hasActiveTask = models.some(
    (m) => m.task && (m.task.status === "downloading" || m.task.status === "installing")
  );

  useEffect(() => {
    if (!open || !hasActiveTask) return;
    let stopped = false;
    const timer = setInterval(async () => {
      try {
        const items = await listModels();
        if (stopped) return;
        setModels(items);
        const stillBusy = items.some(
          (m) => m.task && (m.task.status === "downloading" || m.task.status === "installing")
        );
        if (!stillBusy) {
          onModelsChanged?.();
        }
      } catch {
        /* ignore transient poll error */
      }
    }, 750);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [open, hasActiveTask, onModelsChanged]);

  if (setup) {
    return <FirstRun backend={backend} gpu={gpu} models={models} onRetry={onModelsChanged}
      onFinish={(destination, modelId) => {
        setSetup(false);
        setSuggested(modelId);
        setTab(destination || "general");
        onSetup(destination, modelId);
      }} />;
  }
  if (!open) return null;

  async function resetPreferences() {
    setResetting(true);
    try {
      if (window.budget3d?.preferAMD) {
        await window.budget3d.preferAMD(false);
        setPendingAMD(false);
      }
      resetSetup();
      setLang("en");
      setSuggested(null);
      setSetup(true);
    } catch {
      setResetError(true);
    } finally {
      setResetting(false);
    }
  }

  function saveDiagnostics() {
    // Only include hardware and model status. Paths and free-form errors stay local.
    saveReport({
      schema: 1,
      captured: new Date().toISOString(),
      backendOnline: backend?.ok ?? null,
      gpu: gpu && {
        available: gpu.available, runtime: gpu.runtime, name: gpu.name, vramGiB: gpu.vram_gb,
        cuda: gpu.cuda_version, hip: gpu.hip_version,
        adapters: gpu.adapters?.map(({ name, driver }) => ({ name, driver })),
      },
      models: models.map(({ id, installed, task, free_bytes }) => ({
        id, installed, status: task?.status, freeBytes: free_bytes,
      })),
    }, "Budget3D-diagnostics.json");
  }

  async function changeFolder(reset) {
    try {
      const folder = await window.budget3d.chooseModels(reset);
      if (folder) setPendingFolder(folder);
    } catch (e) { setActionError(e.message); }
  }

  async function handleInstall(modelId, repair = false) {
    setActionError("");
    try {
      await installModel(modelId, repair);
      await refreshModels();
    } catch (e) {
      setActionError(e.message || "Failed to start install");
    }
  }

  async function handleCancel(modelId, pause = false) {
    setActionError("");
    try {
      await (pause ? pauseModelInstall : cancelModelInstall)(modelId);
      await refreshModels();
    } catch (e) {
      setActionError(e.message || "Failed to cancel");
    }
  }

  async function handleUninstall(modelId) {
    setActionError("");
    try {
      await uninstallModel(modelId);
      setConfirmUninstallId(null);
      await refreshModels();
      onModelsChanged?.();
    } catch (e) {
      setActionError(e.message || "Uninstall failed");
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card settings-modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="settings-modal-head">
          <h3>{t("settings.title")}</h3>
          <button type="button" className="btn-ghost" onClick={onClose}>
            {t("settings.close")}
          </button>
        </div>

        <div className="settings-cat-tabs" role="tablist" aria-label="Settings categories">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "general"}
            className={`settings-cat-btn ${tab === "general" ? "active" : ""}`}
            onClick={() => setTab("general")}
          >
            {t("settings.tab.general")}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "models"}
            className={`settings-cat-btn ${tab === "models" ? "active" : ""}`}
            onClick={() => setTab("models")}
          >
            {t("settings.tab.models")}
          </button>
        </div>

        <div className="settings-modal-body">
          {tab === "general" ? (
            <>
              <div className="prop-list">
                <div className="prop-row" style={{ alignItems: "center" }}>
                  <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                    <span className="prop-key" style={{ color: "var(--text)", fontWeight: 600 }}>
                      {t("settings.language.label")}
                    </span>
                    <span style={{ fontSize: "0.68rem", color: "var(--dim)" }}>
                      {t("settings.language.hint")}
                    </span>
                  </div>
                  <div className="segmented" role="group" aria-label={t("settings.language.label")} style={{ minWidth: 180 }}>
                    {SUPPORTED_LANGUAGES.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        className={`seg-btn ${lang === item.id ? "active" : ""}`}
                        aria-pressed={lang === item.id}
                        onClick={() => setLang(item.id)}
                      >
                        {item.label}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="prop-row">
                  <span className="prop-key">Backend API</span>
                  <span className="prop-val" style={{ color: backend?.ok ? "var(--ok)" : "var(--bad)" }}>
                    {backend?.ok ? "Online" : backend ? `Offline (${backend.error || "error"})` : "Checking…"}
                  </span>
                </div>
                <div className="prop-row">
                  <span className="prop-key">AI runtime</span>
                  <span className="prop-val">
                    {gpu?.available ? `${gpu.runtime} ${gpu.cuda_version || gpu.hip_version || ""} / ${gpu.name} / ${gpu.vram_gb} GiB`
                      : gpu ? "No usable GPU runtime" : "Checking..."}
                  </span>
                </div>
                <button className="btn-ghost" disabled={isGenerating || hasActiveTask}
                  onClick={() => setSetup(true)}>{setupLabel(lang)}</button>
                {window.budget3d?.distribution && <DistributionStatus si={si} busy={isGenerating || hasActiveTask || loading} />}
                <GpuCheck busy={isGenerating} />
                <div className="prop-row">
                  <button className="btn-ghost" id="save-diagnostics" disabled={loading} onClick={saveDiagnostics}>
                    {si ? "පද්ධති වාර්තාව සුරකින්න" : "Save diagnostics"}
                  </button>
                  <button className="btn-ghost" id="reset-preferences" disabled={loading || isGenerating || hasActiveTask || resetting}
                    aria-expanded={confirmReset} onClick={() => { setResetError(false); setConfirmReset(!confirmReset); }}>
                    {si ? "සැකසුම් යළි සකසන්න" : "Reset preferences"}
                  </button>
                </div>
                {confirmReset && (
                  <div>
                    <p>{si ? "භාෂාව ඉංග්‍රීසියට මාරු කර මුල් සැකසුම නැවත විවෘත කරයි. මොඩල්, ඒවායේ ෆෝල්ඩරය සහ නිර්මාණ එලෙසම පවතී."
                      : "Switch to English and reopen setup. Models, the chosen model folder and outputs will stay in place."}</p>
                    {window.budget3d?.preferAMD && <p>{si ? "යෙදුම නැවත විවෘත කළ විට GPU එක ස්වයංක්‍රීයව තෝරයි."
                      : "GPU selection returns to automatic after restart."}</p>}
                    {resetError && <p role="alert">{si ? "සැකසුම් යළි සැකසීමට නොහැකි විය." : "Could not reset preferences."}</p>}
                    <div className="prop-row">
                      <button className="btn-ghost" id="cancel-reset" disabled={resetting}
                        onClick={() => setConfirmReset(false)}>{si ? "අවලංගු කරන්න" : "Cancel"}</button>
                      <button className="btn-cosmic compact" id="confirm-reset" disabled={loading || isGenerating || hasActiveTask || resetting}
                        onClick={resetPreferences}>{si ? "යළි සකසන්න" : "Reset and reopen"}</button>
                    </div>
                  </div>
                )}
                {gpu?.adapters?.map((adapter, index) => (
                  <div className="prop-row" key={index}>
                    <span className="prop-key">GPU {index + 1}</span>
                    <span className="prop-val">{adapter.name}{adapter.driver && ` / Driver ${adapter.driver}`}</span>
                  </div>
                ))}
                {gpu?.amd && (gpu.amd.configured || gpu.adapters?.some(a => a.vendor === "AMD")) && (
                  <div className="prop-row">
                    <span className="prop-key">AMD ROCm</span>
                    <div className="prop-val" style={{ whiteSpace: "normal", maxWidth: "64%" }}>
                      {gpu.runtime === "ROCm" ? "Experimental / Idol and Turbo only"
                        : gpu.amd.configured ? (gpu.amd.preferred || !gpu.available
                          ? "GPU check failed. Check AMD driver and runtime." : "Configured / inactive")
                        : gpu.amd.eligible ? "Run Setup to install ROCm 7.2.1"
                        : "Adapter outside the ROCm 7.2.1 installer list"}
                      {gpu.amd.configured && window.budget3d?.preferAMD && (
                        <label style={{ display: "block" }}>
                          <input type="checkbox" checked={pendingAMD ?? gpu.amd.preferred}
                            onChange={async e => {
                              try { setPendingAMD(await window.budget3d.preferAMD(e.target.checked)); }
                              catch (err) { window.alert(err.message); }
                            }} />
                          Prefer AMD after restart (disables CUDA mesh tools while active)
                        </label>
                      )}
                    </div>
                  </div>
                )}
                {gpu?.available && (
                  <div className="prop-row">
                    <span className="prop-key">{gpu.capability ? `Compute capability ${gpu.capability}` : gpu.runtime}</span>
                    <span className="prop-val">{gpu.native_bf16 ? "Native BF16" : "FP32 compatibility mode"}</span>
                  </div>
                )}
                {Object.entries(gpu?.engines || {}).map(([engine, plan]) => (
                  <div className="prop-row" key={engine}>
                    <span className="prop-key">{engine}</span>
                    <span className="prop-val" title={plan.reason}>
                      {!plan.enabled ? "GPU unavailable" : plan.cpu_encoder ? "Experimental / CPU encoder" : plan.experimental ? "Experimental"
                        : plan.sequential ? "Sequential" : plan.force_offload ? "Offload" : "GPU enabled"}
                    </span>
                  </div>
                ))}
                <div className="prop-row">
                  <span className="prop-key">Budget3D Idol / Turbo</span>
                  <span className="prop-val">
                    {backend?.weights_present
                      ? `${backend.weights_present.idol === "True" ? "Idol Ready" : "Idol Missing"} · ${
                          backend.weights_present.turbo === "True" ? "Turbo Ready" : "Turbo Missing"
                        }`
                      : "Unknown"}
                  </span>
                </div>
                <div className="prop-row">
                  <span className="prop-key">TRELLIS.2</span>
                  <span className="prop-val">{backend?.engines?.trellis2?.ready ? "Ready" : "Not ready"}</span>
                </div>
                <div className="prop-row">
                  <span className="prop-key">VecShape</span>
                  <span className="prop-val">{backend?.engines?.vecshape?.ready ? "Ready" : "Not ready"}</span>
                </div>
                <div className="prop-row">
                  <span className="prop-key">Pixal3D</span>
                  <span className="prop-val">{backend?.engines?.pixal3d?.ready ? "Ready" : "Not ready"}</span>
                </div>
                <div className="prop-row">
                  <span className="prop-key">Pixal3D Multi-View</span>
                  <span className="prop-val">
                    {backend?.engines?.pixal3d_multiview?.ready ? "Ready" : "Not ready"}
                  </span>
                </div>
                <div className="prop-row">
                  <span className="prop-key">Direct3D-V3 (Mesh Refiner)</span>
                  <span className="prop-val">
                    {backend?.engines?.direct3d_v3?.ready
                      ? `Ready (${(backend.engines.direct3d_v3.available_stages || []).join("/")})`
                      : "Not ready"}
                  </span>
                </div>
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <button type="button" className="btn-ghost" onClick={() => onModelsChanged?.()}>
                  <RefreshIcon size={13} />
                  Refresh Status
                </button>
              </div>
            </>
          ) : (
            <>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                <span style={{ fontSize: "0.75rem", color: "var(--dim)" }}>
                  {t("settings.models.desc")}
                </span>
                <button type="button" className="btn-ghost" onClick={refreshModels} disabled={loading}>
                  <RefreshIcon size={13} />
                  Refresh
                </button>
              </div>

              {actionError && <div className="inline-alert bad">{actionError}</div>}
              {isGenerating && (
                <div className="inline-alert warn">
                  {t("settings.models.uninstallBlocked")}
                </div>
              )}

              {backend?.model_directory && (
                <div className="model-card-desc" style={{ overflowWrap: "anywhere", userSelect: "text" }}>
                  Model folder · {backend.model_directory}
                </div>
              )}
              {window.budget3d?.chooseModels && (
                <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
                  <button className="btn-ghost" disabled={hasActiveTask || isGenerating} onClick={() => changeFolder(false)}>Choose folder</button>
                  <button className="btn-ghost" disabled={hasActiveTask || isGenerating} onClick={() => changeFolder(true)}>Use default</button>
                  <div className="model-card-desc" style={{ overflowWrap: "anywhere" }}>
                    {pendingFolder ? `Restart to use ${pendingFolder}. ` : "Changes apply after restart. "}
                    Existing files stay in place.
                  </div>
                </div>
              )}
              <div className="model-list">
                {[...models].sort((a, b) => Number(b.id === suggested) - Number(a.id === suggested)).map((m) => {
                  const busy =
                    m.task && (m.task.status === "downloading" || m.task.status === "installing");
                  const pct = Math.round((m.task?.progress || 0) * 100);
                  const isConfirming = confirmUninstallId === m.id;

                  return (
                    <div className="model-card" key={m.id}>
                      <div className="model-card-top">
                        <div style={{ minWidth: 0 }}>
                          <div className="model-card-title">
                            <span>{m.name}</span>
                            <span className="panel-pill">{m.category}</span>
                            {m.installed ? (
                              <span className="model-badge ok">
                                Installed · {formatBytes(m.size_bytes)}
                              </span>
                            ) : m.partially_installed ? (
                              <span className="model-badge warn">
                                Partial · {formatBytes(m.size_bytes)}
                              </span>
                            ) : (
                              <span className="model-badge off">Not Installed</span>
                            )}
                          </div>
                          <div className="model-card-desc">{m.description}</div>
                          <div className="model-card-desc">
                            {m.download_estimate > 0 && `Estimated ~${formatBytes(m.download_estimate)} download · `}
                            {formatBytes(m.free_bytes)} free
                            {m.dependencies?.length > 0 && ` · Requires ${m.dependencies.join(", ")}`}
                            {m.required_by?.length > 0 && ` · Used by ${m.required_by.join(", ")}`}
                          </div>
                          {m.task?.status === "done" && m.task.repair && <div className="model-card-desc">Verification and repair complete</div>}
                        </div>

                        <div className="model-card-actions">
                          {m.task?.status === "downloading" && (
                            <button className="btn-ghost" onClick={() => handleCancel(m.id, true)}>Pause</button>
                          )}
                          {busy ? (
                            <button
                              type="button"
                              className="btn-ghost"
                              onClick={() => handleCancel(m.id)}
                            >
                              Cancel
                            </button>
                          ) : (
                            <>
                              {m.task?.status === "paused" ? (
                                <button className="btn-cosmic compact" disabled={hasActiveTask || isGenerating || !!pendingFolder} onClick={() => handleInstall(m.id, m.task.repair)}>Resume</button>
                              ) : m.installed ? (
                                <button className="btn-ghost" disabled={hasActiveTask || isGenerating || !!pendingFolder} onClick={() => handleInstall(m.id, true)}>Verify &amp; repair</button>
                              ) : (
                                <button
                                  type="button"
                                  className="btn-cosmic compact"
                                  disabled={hasActiveTask || isGenerating || !!pendingFolder}
                                  onClick={() => handleInstall(m.id, m.partially_installed)}
                                >
                                  {m.partially_installed ? "Complete Install" : "Download & Install"}
                                </button>
                              )}

                              {(m.installed || m.partially_installed) &&
                                (isConfirming ? (
                                  <>
                                    <button
                                      type="button"
                                      className="btn-danger-ghost"
                                      disabled={isGenerating || hasActiveTask || !!pendingFolder || m.required_by?.length > 0}
                                      onClick={() => handleUninstall(m.id)}
                                    >
                                      Confirm Uninstall
                                    </button>
                                    <button
                                      type="button"
                                      className="btn-ghost"
                                      onClick={() => setConfirmUninstallId(null)}
                                    >
                                      Cancel
                                    </button>
                                  </>
                                ) : (
                                  <button
                                    type="button"
                                    className="btn-danger-ghost"
                                    disabled={isGenerating || hasActiveTask || !!pendingFolder || m.required_by?.length > 0}
                                    onClick={() => setConfirmUninstallId(m.id)}
                                  >
                                    Uninstall
                                  </button>
                                ))}
                            </>
                          )}
                        </div>
                      </div>

                      {(busy || m.task?.status === "paused") && (
                        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
                          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.72rem", color: "var(--dim)" }}>
                            <span>{m.task.message || "Installing…"}</span>
                            <span>{pct}%</span>
                          </div>
                          <div className="progress-bar-track" style={{ maxWidth: "100%", height: 6 }}>
                            <div className="progress-bar-fill" style={{ width: `${pct}%` }} />
                          </div>
                        </div>
                      )}

                      {!busy && m.task?.status === "error" && (
                        <div className="inline-alert bad">
                          {m.task.error || m.task.message || "Installation failed"}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

import React, { useEffect, useRef, useState } from "react";
import { useLanguage, SUPPORTED_LANGUAGES } from "../i18n.jsx";
import { MeshCubeIcon, SplatOrbIcon } from "./Icons.jsx";
import "./first-run.css";

const key = "budget3d_setup_v1";

export function resetSetup() {
  localStorage.removeItem(key);
}

export function needsSetup() {
  if (!window.budget3d?.platform) return false;
  try { return localStorage.getItem(key) !== "done"; }
  catch { return true; }
}

export function setupLabel(lang) {
  return lang === "si" ? "මුල් සැකසුම" : "Studio setup";
}

export default function FirstRun({ backend, gpu, models, onFinish, onRetry }) {
  const { lang, setLang, t } = useLanguage();
  const si = lang === "si";
  const dialog = useRef(null);
  const [step, setStep] = useState(1);
  const [choice, setChoice] = useState(null);
  const [checking, setChecking] = useState(false);
  const failed = backend?.ok === false;
  const waiting = checking || (!failed && !gpu);
  const quality = gpu?.recommended_preset;
  const canSplat = gpu?.available && gpu.engines?.budget3d?.enabled && quality;
  const canMesh = gpu?.available && gpu.engines?.trellis2?.enabled && backend?.engines?.trellis2?.runtime_ready;
  const options = [
    canMesh && { id: "trellis2", title: "Mesh Model", icon: MeshCubeIcon, detail: "TRELLIS.2 · GLB" },
    canSplat && { id: quality === "low" ? "budget3d_turbo" : "budget3d_idol",
      title: "3DGS Model", icon: SplatOrbIcon, detail: (quality === "low" ? "Idol-Turbo" : "Idol") + " · PLY" },
  ].filter(Boolean);
  const selected = options.find(o => o.id === choice) || options[0];
  const model = models.find(m => m.id === selected?.id);
  const lowSpace = model && !model.installed && Number.isFinite(model.free_bytes) && model.free_bytes < model.download_estimate;
  const usable = !failed && !waiting && !!selected;

  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);

  useEffect(() => { dialog.current.querySelector("h2").focus(); }, [step]);

  function finish(tab, selection) {
    try { localStorage.setItem(key, "done"); } catch { /* Remain usable without storage. */ }
    onFinish(tab, selection);
  }

  return (
    <dialog ref={dialog} className="studio-setup" aria-labelledby="setup-title"
      onCancel={event => { event.preventDefault(); finish(); }}>
      <header>
        <img src="./icon.png" alt="" width="34" height="34" />
        <strong>Budget3D Studio</strong>
        <span>{step} / 2</span>
      </header>
      <div className="setup-track"><i style={{ width: step * 50 + "%" }} /></div>
      <section>
        <h2 id="setup-title" tabIndex={-1}>{step === 1
          ? (si ? "Studio වෙත සාදරයෙන් පිළිගනිමු" : "Welcome to Studio")
          : (si ? "මුලින්ම හදන්නේ මොකක්ද?" : "What will you create first?")}</h2>
        {step === 1 ? <>
          <div className="setup-language">
            {t("settings.language.label")}
            <div className="segmented">
              {SUPPORTED_LANGUAGES.map(item => <button key={item.id} aria-pressed={lang === item.id}
                className={"seg-btn " + (lang === item.id ? "active" : "")}
                onClick={() => setLang(item.id)}>{item.label}</button>)}
            </div>
          </div>
          <div className="setup-device" role="status">
            <strong>{waiting ? (si ? "GPU එක පරීක්ෂා කරනවා…" : "Checking your GPU…")
              : failed ? (si ? "Studio සේවාවට සම්බන්ධ විය නොහැක" : "Cannot reach the Studio backend")
              : gpu?.name || (si ? "GPU එකක් හමු වුණේ නැහැ" : "No GPU detected")}</strong>
            {usable && <span>{gpu.runtime} · {gpu.vram_gb} GiB
              {canSplat && " · 3DGS " + (si ? "නිර්දේශය" : "preset") + " · " + (gpu.presets?.[quality]?.label || quality)}
            </span>}
            {!waiting && !usable && <span>{si ? "Settings තුළ GPU තත්ත්වය සහ driver පරීක්ෂා කරන්න."
              : "Check the GPU runtime and driver in Settings."}</span>}
            {usable && gpu.engines.budget3d?.experimental &&
              <span>{si ? "3DGS සඳහා පර්යේෂණාත්මක සහාය" : "Experimental 3DGS support"}</span>}
          </div>
        </> : <>
          <div className="setup-choices">
            {options.map(({ id, title, icon: Icon, detail }) => (
              <button key={id} aria-pressed={selected.id === id} onClick={() => setChoice(id)}>
                <Icon /><strong>{title}</strong><span>{detail}</span>
              </button>
            ))}
          </div>
          <p>{model?.installed ? (si ? "Model එක දැනටමත් ස්ථාපනය කර ඇත." : "This model is installed.")
            : (si ? "Model Management තුළ ඔබ තෝරන විට පමණක් model ගොනු බාගත වේ."
              : "Choose Download & Install in Model Management to get the weights. No download starts here.")}</p>
          {model && !model.installed && model.download_estimate > 0 && (
            <p className={lowSpace ? "setup-warning" : ""}>
              {si ? "බාගත කිරීමට ආසන්නව" : "Estimated download"} {(model.download_estimate / 2 ** 30).toFixed(2)} GiB
              {Number.isFinite(model.free_bytes) && " · " + (model.free_bytes / 2 ** 30).toFixed(2) + (si ? " GiB හිස්" : " GiB free")}
              {lowSpace && (si ? " · වෙනත් ෆෝල්ඩරයක් තෝරන්න" : " · Choose another folder")}
            </p>
          )}
        </>}
      </section>
      <footer>
        <button className="btn-ghost" onClick={() => step === 1 ? finish() : setStep(1)}>
          {step === 1 ? (si ? "මඟ හරින්න" : "Skip setup") : (si ? "ආපසු" : "Back")}
        </button>
        {failed && !waiting && <button className="btn-ghost" onClick={async () => {
          setChecking(true);
          try { await onRetry(); } finally { setChecking(false); }
        }}>{si ? "නැවත බලන්න" : "Retry"}</button>}
        <button className="btn-cosmic compact" disabled={waiting} onClick={() => {
          if (!usable) finish("general");
          else if (step === 1) setStep(2);
          else finish(model?.installed ? null : "models", selected.id);
        }}>{!usable && !waiting ? (si ? "Settings විවෘත කරන්න" : "Open Settings")
          : step === 1 ? (si ? "ඉදිරියට" : "Continue")
          : model?.installed ? (si ? "Studio විවෘත කරන්න" : "Open Studio") : t("settings.tab.models")}</button>
      </footer>
    </dialog>
  );
}

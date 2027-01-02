import React, { useCallback, useEffect, useRef, useState } from "react";
import MeshViewer from "./MeshViewer.jsx";
import SplatViewer from "./SplatViewer.jsx";
import AxisGizmo from "./AxisGizmo.jsx";
import { assetUrl } from "../api.js";
import { useLanguage } from "../i18n.jsx";
import { ASSET_DRAG_MIME, parseDraggedAsset } from "../utils/assetDrop.js";
import {
  CenterViewIcon,
  GridIcon,
  HelpIcon,
  ImageGenIcon,
  MeshCubeIcon,
  RotateIcon,
} from "./Icons.jsx";

export default function StudioViewport({
  activeAsset,
  onSelectAsset,
  imageMode,
  generation,
  stageLabel,
  error,
  onClearError,
  onCancelGeneration,
  onSaveThumbnail,
}) {
  const { t } = useLanguage();
  const [showGrid, setShowGrid] = useState(true);
  const [faceOrientation, setFaceOrientation] = useState(false);
  const [autoRotate, setAutoRotate] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const [resetTrigger, setResetTrigger] = useState(0);
  const [dropOver, setDropOver] = useState(false);
  const gizmoRef = useRef(null);

  const handleCameraQuaternion = useCallback((q) => {
    gizmoRef.current?.setQuaternion(q);
  }, []);

  useEffect(() => {
    if (!activeAsset || (activeAsset.type !== "mesh" && activeAsset.type !== "splat")) {
      gizmoRef.current?.reset();
    }
  }, [activeAsset]);

  const imageViewport = activeAsset?.type === "image" || (!activeAsset && imageMode);
  const isGenerating =
    generation && !["done", "error", "cancelled"].includes(generation.status);

  function handleDragOver(e) {
    const types = Array.from(e.dataTransfer?.types || []);
    if (types.includes(ASSET_DRAG_MIME)) {
      e.preventDefault();
      setDropOver(true);
    }
  }

  function handleDrop(e) {
    e.preventDefault();
    setDropOver(false);
    const asset = parseDraggedAsset(e.dataTransfer);
    if (asset) {
      onSelectAsset?.(asset);
    }
  }

  return (
    <section
      className={`viewport-stage ${dropOver ? "drop-active" : ""}`}
      aria-label={imageViewport ? "Image preview" : "3D view space"}
      onDragOver={handleDragOver}
      onDragLeave={() => setDropOver(false)}
      onDrop={handleDrop}
    >
      <div className="viewport-hud-top">
        <div className="viewport-chip">
          <span className="tag">
            {activeAsset ? activeAsset.format : imageViewport ? "Image Gen" : "3D Stage"}
          </span>
          <span>
            {activeAsset
              ? `${activeAsset.name} · ${activeAsset.engine || activeAsset.type}`
              : "No asset loaded"}
          </span>
        </div>
        {!imageViewport && <AxisGizmo ref={gizmoRef} />}
      </div>

      {activeAsset?.type === "mesh" && faceOrientation && (
        <div className="viewport-chip orientation-key" role="status">
          Face Orientation
          <span style={{ color: "#72aaff" }}>● Front</span>
          <span style={{ color: "#ff7179" }}>● Back</span>
        </div>
      )}
      {!imageViewport && <div className="viewport-toolbar" aria-label="Viewport tools">
        <button
          type="button"
          className={`tool-icon-btn ${autoRotate ? "active" : ""}`}
          title="Auto-rotate"
          onClick={() => setAutoRotate((v) => !v)}
        >
          <RotateIcon />
        </button>
        <button
          type="button"
          className={`tool-icon-btn ${showGrid ? "active" : ""}`}
          title="Toggle floor grid"
          onClick={() => setShowGrid((v) => !v)}
        >
          <GridIcon />
        </button>
        {activeAsset?.type === "mesh" && (
          <button type="button" className={`tool-icon-btn ${faceOrientation ? "active" : ""}`}
            aria-label="Face Orientation" aria-pressed={faceOrientation}
            title="Face Orientation · Blue front faces / Red back faces"
            onClick={() => setFaceOrientation(value => !value)}>
            <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
              <path d="M2 3h15L2 17Z" fill="#579aff" />
              <path d="M18 17H4L18 4Z" fill="#ff535f" />
            </svg>
          </button>
        )}
        <button
          type="button"
          className="tool-icon-btn"
          title="Reset camera view"
          onClick={() => setResetTrigger((n) => n + 1)}
        >
          <CenterViewIcon />
        </button>
        <button
          type="button"
          className={`tool-icon-btn ${showHelp ? "active" : ""}`}
          title="Controls help"
          onClick={() => setShowHelp((v) => !v)}
        >
          <HelpIcon />
        </button>
      </div>}

      {showHelp && !imageViewport && (
        <div
          className="viewport-chip"
          style={{
            position: "absolute",
            right: 60,
            top: 158,
            borderRadius: 12,
            padding: "8px 12px",
            zIndex: 5,
            flexDirection: "column",
            alignItems: "flex-start",
            gap: 4,
          }}
        >
          <strong>Viewport Controls</strong>
          <span style={{ color: "var(--dim)" }}>Left Drag: Rotate · Scroll: Zoom · Right Drag: Pan</span>
          <span style={{ color: "var(--dim)" }}>{t("viewport.helpDrag")}</span>
        </div>
      )}

      {!activeAsset && !isGenerating && !error && (
        <div className="viewport-empty">
          <div className="viewport-empty-orb">
            {imageViewport ? <ImageGenIcon /> : <MeshCubeIcon />}
          </div>
          <h3>{imageViewport ? "Image Preview" : "3D View Space"}</h3>
          <p>{imageViewport ? "Generated images appear here." : t("viewport.emptyDesc")}</p>
        </div>
      )}

      {activeAsset?.type === "mesh" && (
        <MeshViewer
          key={activeAsset.id}
          url={assetUrl(activeAsset.url)}
          faceOrientation={faceOrientation}
          showGrid={showGrid}
          autoRotate={autoRotate}
          resetTrigger={resetTrigger}
          onCameraQuaternion={handleCameraQuaternion}
        />
      )}

      {activeAsset?.type === "splat" && (
        <SplatViewer
          key={activeAsset.id}
          plyUrl={assetUrl(activeAsset.url)}
          showGrid={showGrid}
          autoRotate={autoRotate}
          resetTrigger={resetTrigger}
          onCameraQuaternion={handleCameraQuaternion}
          needsThumbnail={!activeAsset.preview_url && Boolean(onSaveThumbnail)}
          onThumbnailCaptured={(blob) => onSaveThumbnail?.(activeAsset, blob)}
        />
      )}

      {activeAsset?.type === "image" && (
        <div className="image-stage">
          <img src={assetUrl(activeAsset.url)} alt={activeAsset.name} />
        </div>
      )}

      {isGenerating && (
        <div className="viewport-overlay">
          <div className="spinner" />
          <h3>{stageLabel}</h3>
          <div className="progress-bar-track">
            <div
              className="progress-bar-fill"
              style={{ width: `${Math.round((generation.progress || 0) * 100)}%` }}
            />
          </div>
          <p style={{ fontSize: "0.8rem", color: "var(--dim)" }}>
            {t("viewport.progressLine", { pct: Math.round((generation.progress || 0) * 100) })}
          </p>
          <button type="button" className="btn-ghost" onClick={onCancelGeneration}>
            Cancel
          </button>
        </div>
      )}

      {error && !isGenerating && (
        <div className="viewport-overlay">
          <div className="modal-card" style={{ maxWidth: 460, textAlign: "left" }}>
            <h3 style={{ color: "var(--bad)" }}>{t("viewport.errorTitle")}</h3>
            <pre
              style={{
                whiteSpace: "pre-wrap",
                fontSize: "0.76rem",
                color: "#fecdd3",
                maxHeight: 200,
                overflow: "auto",
              }}
            >
              {String(error)}
            </pre>
            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button type="button" className="btn-cosmic compact" onClick={onClearError}>
                {t("viewport.errorClose")}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

import React, { useEffect, useState } from "react";
import { assetUrl } from "../api.js";
import { useLanguage } from "../i18n.jsx";
import MeshExportPanel from "./MeshExportPanel.jsx";
import { DownloadSaveIcon, MeshRefineIcon, SparkleIcon } from "./Icons.jsx";

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

export default function SaveToPcBar({ activeAsset, onUseImageInGenerator, onUseMeshInRefiner }) {
  const { t } = useLanguage();
  const [bakeOpen, setBakeOpen] = useState(false);

  useEffect(() => {
    setBakeOpen(false);
  }, [activeAsset?.id]);

  if (!activeAsset) {
    return (
      <footer className="save-bar" aria-label="Save asset to PC">
        <div className="save-bar-row">
          <div className="save-bar-info">
            <div className="save-bar-badge">PC</div>
            <div className="save-bar-text">
              <div className="save-bar-title">Save Asset to PC</div>
              <div className="save-bar-sub">
                {t("saveBar.emptyDesc")}
              </div>
            </div>
          </div>
          <div className="save-bar-actions">
            <button type="button" className="btn-cosmic compact" disabled>
              <DownloadSaveIcon size={15} />
              Save to PC
            </button>
          </div>
        </div>
      </footer>
    );
  }

  const downloadName = activeAsset.filename || `${activeAsset.name}.${activeAsset.format || "bin"}`;
  const saveLabel =
    activeAsset.type === "mesh"
      ? "Save .glb to PC"
      : activeAsset.type === "splat"
        ? "Save .ply to PC"
        : `Save .${activeAsset.format || "png"} to PC`;

  const specParts = [
    activeAsset.engine ? `Engine: ${activeAsset.engine}` : null,
    activeAsset.settings?.resolution ? `${activeAsset.settings.resolution} geo` : null,
    activeAsset.settings?.texture_size ? `${activeAsset.settings.texture_size}px tex` : null,
    activeAsset.size_bytes ? formatBytes(activeAsset.size_bytes) : null,
  ].filter(Boolean);

  return (
    <footer className="save-bar" aria-label="Save asset to PC">
      <div className="save-bar-row">
        <div className="save-bar-info">
          <div className="save-bar-badge">{(activeAsset.format || "ASSET").toUpperCase()}</div>
          <div className="save-bar-text">
            <div className="save-bar-title">{activeAsset.name}</div>
            <div className="save-bar-sub">{specParts.join(" · ") || "Ready to export to PC"}</div>
          </div>
        </div>

        <div className="save-bar-actions">
          {activeAsset.type === "image" && onUseImageInGenerator && (
            <button
              type="button"
              className="btn-ghost"
              onClick={() => onUseImageInGenerator(activeAsset)}
            >
              <SparkleIcon size={14} />
              Use in Generator
            </button>
          )}

          {activeAsset.type === "mesh" && onUseMeshInRefiner && (
            <button
              type="button"
              className="btn-ghost"
              onClick={() => onUseMeshInRefiner(activeAsset)}
            >
              <MeshRefineIcon size={14} />
              Refine Mesh (Direct3D-V3)
            </button>
          )}

          {activeAsset.type === "splat" && activeAsset.job_id && (
            <button
              type="button"
              className="btn-ghost"
              onClick={() => setBakeOpen((v) => !v)}
            >
              {bakeOpen ? "Hide Mesh Bake" : "Bake Textured Mesh (.glb / .obj)"}
            </button>
          )}

          <a
            className="btn-cosmic compact"
            href={assetUrl(activeAsset.url)}
            download={downloadName}
          >
            <DownloadSaveIcon size={15} />
            {saveLabel}
          </a>
        </div>
      </div>

      {bakeOpen && activeAsset.type === "splat" && activeAsset.job_id && (
        <MeshExportPanel key={activeAsset.job_id} jobId={activeAsset.job_id} />
      )}
    </footer>
  );
}

import React, { useEffect, useRef, useState } from "react";
import { assetUrl } from "../api.js";
import { useLanguage } from "../i18n.jsx";
import { ASSET_DRAG_MIME } from "../utils/assetDrop.js";
import { renderMeshThumbnail } from "../utils/thumbnailRenderer.js";
import {
  BackArrowIcon,
  EditIcon,
  FolderAssetsIcon,
  MeshCubeIcon,
  MeshRefineIcon,
  PlusIcon,
  PropertyLayersIcon,
  RefreshIcon,
  SparkleIcon,
  SplatOrbIcon,
  TrashIcon,
  UploadCloudIcon,
} from "./Icons.jsx";

function formatSize(bytes) {
  if (!bytes && bytes !== 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function formatDate(ts) {
  if (!ts) return "—";
  try {
    return new Date(ts * 1000).toLocaleString();
  } catch {
    return "—";
  }
}

const FILTERS = [
  { id: "all", label: "All" },
  { id: "mesh", label: "Mesh" },
  { id: "splat", label: "3DGS" },
  { id: "image", label: "Images" },
  { id: "starred", label: "★" },
];

export default function AssetLibrary({
  projects,
  projectsLoading,
  activeProject,
  showProjectsView,
  onShowProjectsView,
  onSelectProject,
  onOpenCreateProject,
  onOpenRenameProject,
  onDeleteProject,
  assets,
  loading,
  activeAsset,
  onSelectAsset,
  onUploadAssetFile,
  onDeleteAsset,
  onRefresh,
  favorites,
  onToggleFavorite,
  onUseImageInGenerator,
  onUseMeshInRefiner,
  onSaveThumbnail,
}) {
  const { t } = useLanguage();
  const [tab, setTab] = useState("assets");
  const [filter, setFilter] = useState("all");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [localThumbs, setLocalThumbs] = useState({});
  const requestedThumbsRef = useRef(new Set());
  const fileInputRef = useRef(null);

  useEffect(() => {
    let cancelled = false;
    const missingMeshes = assets.filter(
      (a) => a.type === "mesh" && !a.preview_url && !requestedThumbsRef.current.has(a.id),
    );
    if (missingMeshes.length === 0) return undefined;

    for (const asset of missingMeshes) {
      requestedThumbsRef.current.add(asset.id);
      renderMeshThumbnail(assetUrl(asset.url))
        .then(async (blob) => {
          if (cancelled) return;
          const objectUrl = URL.createObjectURL(blob);
          setLocalThumbs((prev) => ({ ...prev, [asset.id]: objectUrl }));
          if (onSaveThumbnail) {
            try {
              await onSaveThumbnail(asset, blob);
            } catch {
              /* keep local preview even if upload fails */
            }
          }
        })
        .catch(() => {
          /* leave fallback icon if model cannot be parsed */
        });
    }
    return () => {
      cancelled = true;
    };
  }, [assets, onSaveThumbnail]);

  useEffect(() => {
    return () => {
      setLocalThumbs((prev) => {
        Object.values(prev).forEach((u) => URL.revokeObjectURL(u));
        return {};
      });
    };
  }, [activeProject?.id]);

  const showingProjects = showProjectsView || !activeProject;

  const filtered = assets.filter((a) => {
    if (filter === "starred") return Boolean(favorites[a.id]);
    if (filter === "all") return true;
    return a.type === filter;
  });

  async function handleFiles(files) {
    const f = files?.[0];
    if (!f) return;
    if (!activeProject) {
      onOpenCreateProject();
      return;
    }
    setUploading(true);
    setUploadError("");
    try {
      await onUploadAssetFile(f);
    } catch (e) {
      setUploadError(e.message || "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  function onDragStartAsset(e, asset) {
    e.dataTransfer.setData(ASSET_DRAG_MIME, JSON.stringify(asset));
    e.dataTransfer.effectAllowed = "copy";
  }

  return (
    <aside className="asset-sidebar" aria-label="Asset library">
      {showingProjects ? (
        <>
          <div className="project-bar">
            <div className="project-bar-title">
              <FolderAssetsIcon size={15} />
              <span>{t("projects.title")}</span>
              <span className="panel-pill" style={{ padding: "1px 6px", fontSize: "0.62rem" }}>
                {projects.length}
              </span>
            </div>
            <div className="project-bar-actions">
              <button
                type="button"
                className="tool-icon-btn"
                style={{ width: 26, height: 26 }}
                title="Refresh projects"
                onClick={onRefresh}
              >
                <RefreshIcon size={13} />
              </button>
              <button
                type="button"
                className="btn-cosmic compact project-new-btn"
                onClick={onOpenCreateProject}
              >
                <PlusIcon size={13} />
                <span>{t("projects.newShort")}</span>
              </button>
            </div>
          </div>

          <div className="asset-scroll">
            {!projectsLoading && projects.length === 0 ? (
              <div className="project-empty-state">
                <div className="project-empty-icon">
                  <FolderAssetsIcon size={26} />
                </div>
                <h3>{t("projects.emptyTitle")}</h3>
                <p>{t("projects.emptyDesc")}</p>
                <button
                  type="button"
                  className="btn-cosmic compact"
                  style={{ width: "100%", marginTop: 6 }}
                  onClick={onOpenCreateProject}
                >
                  <PlusIcon size={14} />
                  <span>{t("projects.createFirst")}</span>
                </button>
              </div>
            ) : (
              <div className="project-list">
                {projects.map((proj) => {
                  const isActive = activeProject?.id === proj.id;
                  const countLabel =
                    proj.asset_count === 1
                      ? t("projects.assetCountOne")
                      : t("projects.assetCount", { count: proj.asset_count || 0 });
                  return (
                    <div
                      key={proj.id}
                      className={`project-card ${isActive ? "active" : ""}`}
                      onClick={() => onSelectProject(proj.id)}
                      title={`${proj.name} (${proj.id})`}
                    >
                      <div className="project-card-thumb">
                        {proj.thumbnail_url ? (
                          <img src={assetUrl(proj.thumbnail_url)} alt={proj.name} loading="lazy" />
                        ) : (
                          <FolderAssetsIcon size={22} />
                        )}
                      </div>
                      <div className="project-card-info">
                        <div className="project-card-name">{proj.name}</div>
                        <div className="project-card-meta">
                          <span>{countLabel}</span>
                          <span>{proj.id}</span>
                        </div>
                        <div className="project-card-sub">
                          {proj.mesh_count > 0 ? `${proj.mesh_count} mesh · ` : ""}
                          {proj.splat_count > 0 ? `${proj.splat_count} 3DGS · ` : ""}
                          {proj.image_count > 0 ? `${proj.image_count} img` : ""}
                          {proj.asset_count === 0 ? "Empty folder" : ""}
                        </div>
                      </div>
                      <div className="project-card-actions">
                        <button
                          type="button"
                          className="asset-mini-btn"
                          title={t("projects.renameAction")}
                          onClick={(e) => {
                            e.stopPropagation();
                            onOpenRenameProject(proj);
                          }}
                        >
                          <EditIcon size={11} />
                        </button>
                        <button
                          type="button"
                          className="asset-mini-btn del"
                          title={t("projects.deleteAction")}
                          onClick={(e) => {
                            e.stopPropagation();
                            onDeleteProject(proj);
                          }}
                        >
                          <TrashIcon size={11} />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </>
      ) : (
        <>
          <div className="project-bar active-project-bar">
            <button
              type="button"
              className="project-back-btn"
              title="All projects"
              onClick={onShowProjectsView}
            >
              <BackArrowIcon size={14} />
              <span>{t("projects.allProjects")}</span>
            </button>
            <div className="project-active-name" title={`${activeProject.name} (${activeProject.id})`}>
              <FolderAssetsIcon size={13} />
              <span>{activeProject.name}</span>
            </div>
            <div className="project-bar-actions">
              <button
                type="button"
                className="tool-icon-btn"
                style={{ width: 24, height: 24 }}
                title={t("projects.renameAction")}
                onClick={() => onOpenRenameProject(activeProject)}
              >
                <EditIcon size={11} />
              </button>
              <button
                type="button"
                className="tool-icon-btn"
                style={{ width: 24, height: 24 }}
                title={t("projects.newBtn")}
                onClick={onOpenCreateProject}
              >
                <PlusIcon size={13} />
              </button>
            </div>
          </div>

          <div className="asset-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={tab === "assets"}
              className={`asset-tab-btn ${tab === "assets" ? "active" : ""}`}
              onClick={() => setTab("assets")}
            >
              <FolderAssetsIcon />
              <span>Assets</span>
              <span className="panel-pill" style={{ padding: "1px 6px", fontSize: "0.62rem" }}>
                {assets.length}
              </span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "property"}
              className={`asset-tab-btn ${tab === "property" ? "active" : ""}`}
              onClick={() => setTab("property")}
            >
              <PropertyLayersIcon />
              <span>Property</span>
            </button>
          </div>

          {tab === "assets" ? (
            <>
              <div className="asset-toolbar">
                <div className="filter-pills">
                  {FILTERS.map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      className={`filter-pill ${filter === f.id ? "active" : ""}`}
                      onClick={() => setFilter(f.id)}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  className="tool-icon-btn"
                  style={{ width: 26, height: 26 }}
                  title="Refresh project assets"
                  onClick={onRefresh}
                >
                  <RefreshIcon size={13} />
                </button>
              </div>

              <div className="asset-scroll">
                <div className="asset-drag-hint">
                  {t("assets.dragHint")}
                </div>

                {uploadError && <div className="inline-alert bad">{uploadError}</div>}

                <div className="asset-grid">
                  <div
                    className="asset-upload-card"
                    onClick={() => !uploading && fileInputRef.current?.click()}
                    onDragOver={(e) => {
                      if (e.dataTransfer?.types && Array.from(e.dataTransfer.types).includes("Files")) {
                        e.preventDefault();
                      }
                    }}
                    onDrop={(e) => {
                      e.preventDefault();
                      handleFiles(e.dataTransfer.files);
                    }}
                  >
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".glb,.ply,.png,.jpg,.jpeg,.webp"
                      hidden
                      onChange={(e) => {
                        handleFiles(e.target.files);
                        e.target.value = "";
                      }}
                    />
                    <div className="asset-upload-icon">
                      <UploadCloudIcon size={18} />
                    </div>
                    <div style={{ fontSize: "0.74rem", fontWeight: 700 }}>
                      {uploading ? "Uploading…" : "Upload Asset"}
                    </div>
                    <div style={{ fontSize: "0.63rem", color: "var(--dim)" }}>
                      GLB · PLY · PNG · WEBP
                    </div>
                  </div>

                  {filtered.map((asset) => {
                    const isSelected = activeAsset?.id === asset.id;
                    const isStarred = Boolean(favorites[asset.id]);
                    const thumbSrc =
                      asset.type === "image"
                        ? assetUrl(asset.url)
                        : asset.preview_url
                          ? assetUrl(asset.preview_url)
                          : localThumbs[asset.id] || null;

                    return (
                      <div
                        key={asset.id}
                        className={`asset-card ${isSelected ? "selected" : ""} ${isStarred ? "starred" : ""}`}
                        draggable
                        onDragStart={(e) => onDragStartAsset(e, asset)}
                        onClick={() => onSelectAsset(asset)}
                        title={`${asset.filename} — Click to view · Drag to generator input`}
                      >
                        <div className="asset-thumb">
                          {thumbSrc ? (
                            <img
                              src={thumbSrc}
                              alt={asset.name}
                              loading="lazy"
                              className={asset.type === "image" ? "" : "asset-thumb-contain"}
                            />
                          ) : (
                            <div className="asset-thumb-3d">
                              {asset.type === "mesh" ? <MeshCubeIcon /> : <SplatOrbIcon />}
                              <span style={{ fontSize: "0.62rem", color: "var(--dim)" }}>
                                {asset.type === "mesh" ? "Rendering…" : "3DGS Splat"}
                              </span>
                            </div>
                          )}
                          <span className="asset-format-badge">{asset.format}</span>
                          <div className="asset-card-actions">
                            <button
                              type="button"
                              className={`asset-mini-btn star ${isStarred ? "active" : ""}`}
                              title="Favorite"
                              onClick={(e) => {
                                e.stopPropagation();
                                onToggleFavorite(asset.id);
                              }}
                            >
                              ★
                            </button>
                            <button
                              type="button"
                              className="asset-mini-btn del"
                              title="Delete from project"
                              onClick={(e) => {
                                e.stopPropagation();
                                onDeleteAsset(asset);
                              }}
                            >
                              <TrashIcon size={11} />
                            </button>
                          </div>
                        </div>
                        <div className="asset-meta">
                          <div className="asset-name">{asset.name}</div>
                          <div className="asset-sub">
                            <span>{asset.engine}</span>
                            <span>{formatSize(asset.size_bytes)}</span>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>

                {!loading && filtered.length === 0 && (
                  <div style={{ textAlign: "center", color: "var(--dim)", fontSize: "0.75rem", padding: "14px 6px" }}>
                    {assets.length === 0 ? t("assets.emptyProject") : t("assets.emptyFilter")}
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="asset-scroll">
              {!activeAsset ? (
                <div className="placeholder-panel">
                  <h3>No Asset Selected</h3>
                  <p>{t("assets.noSelectionDesc")}</p>
                </div>
              ) : (
                <div className="prop-list">
                  {(activeAsset.type === "image" || activeAsset.input_image_url) && (
                    <div
                      style={{
                        borderRadius: 12,
                        overflow: "hidden",
                        border: "1px solid var(--border-subtle)",
                        background: "var(--bg-input)",
                        padding: 8,
                        display: "flex",
                        flexDirection: "column",
                        gap: 8,
                        alignItems: "center",
                      }}
                    >
                      <img
                        src={assetUrl(activeAsset.type === "image" ? activeAsset.url : activeAsset.input_image_url)}
                        alt={activeAsset.name}
                        style={{ maxHeight: 140, maxWidth: "100%", objectFit: "contain", borderRadius: 8 }}
                      />
                      {onUseImageInGenerator && (
                        <button
                          type="button"
                          className="btn-ghost"
                          style={{ width: "100%" }}
                          onClick={() => onUseImageInGenerator(activeAsset)}
                        >
                          <SparkleIcon size={14} />
                          Use Image in Generator
                        </button>
                      )}
                    </div>
                  )}

                  {activeAsset.type === "mesh" && onUseMeshInRefiner && (
                    <button
                      type="button"
                      className="btn-ghost"
                      style={{ width: "100%" }}
                      onClick={() => onUseMeshInRefiner(activeAsset)}
                    >
                      <MeshRefineIcon size={14} />
                      Refine in Direct3D-V3
                    </button>
                  )}

                  <div className="prop-row">
                    <span className="prop-key">Project</span>
                    <span className="prop-val">{activeProject.name}</span>
                  </div>
                  <div className="prop-row">
                    <span className="prop-key">Name</span>
                    <span className="prop-val">{activeAsset.name}</span>
                  </div>
                  <div className="prop-row">
                    <span className="prop-key">Type</span>
                    <span className="prop-val">{activeAsset.type}</span>
                  </div>
                  <div className="prop-row">
                    <span className="prop-key">Format</span>
                    <span className="prop-val">{activeAsset.format?.toUpperCase()}</span>
                  </div>
                  <div className="prop-row">
                    <span className="prop-key">Engine</span>
                    <span className="prop-val">{activeAsset.engine}</span>
                  </div>
                  <div className="prop-row">
                    <span className="prop-key">File Size</span>
                    <span className="prop-val">{formatSize(activeAsset.size_bytes)}</span>
                  </div>
                  <div className="prop-row">
                    <span className="prop-key">Saved</span>
                    <span className="prop-val">{formatDate(activeAsset.created_at)}</span>
                  </div>

                  {activeAsset.settings &&
                    Object.entries(activeAsset.settings).map(([k, v]) => (
                      <div className="prop-row" key={k}>
                        <span className="prop-key">{k}</span>
                        <span className="prop-val">
                          {Array.isArray(v) ? v.join(", ") : String(v)}
                        </span>
                      </div>
                    ))}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </aside>
  );
}

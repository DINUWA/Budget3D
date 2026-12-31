import React, { useRef, useState } from "react";
import { MeshCubeIcon } from "./Icons.jsx";
import { useLanguage } from "../i18n.jsx";
import { isAssetDragEvent, resolveDroppedMeshFile } from "../utils/assetDrop.js";

export default function MeshDropZone({ file, onFile, onClear, glbOnly = false }) {
  const { t } = useLanguage();
  const [over, setOver] = useState(false);
  const [dropError, setDropError] = useState("");
  const inputRef = useRef(null);

  function handlePickedFiles(files) {
    const f = files?.[0];
    if (!f) return;
    if (!/\.(glb|obj|ply)$/i.test(f.name || "")) {
      setDropError(t("meshDropzone.unsupported"));
      return;
    }
    setDropError("");
    onFile({ file: f });
  }

  async function handleDrop(e) {
    e.preventDefault();
    setOver(false);
    setDropError("");
    try {
      const resolved = await resolveDroppedMeshFile(e.dataTransfer, t);
      if (resolved.error) {
        setDropError(resolved.error);
        return;
      }
      if (resolved.file) {
        onFile(resolved);
      }
    } catch (err) {
      setDropError(err.message || "Mesh load failed");
    }
  }

  const extLabel = file?.name?.split(".").pop()?.toUpperCase() || "MESH";

  return (
    <div>
      <div
        className={`studio-dropzone ${over ? "over" : ""} ${file ? "filled" : ""}`}
        style={{ minHeight: file ? 84 : 116 }}
        onDragOver={(e) => {
          if (isAssetDragEvent(e)) {
            e.preventDefault();
            setOver(true);
          }
        }}
        onDragLeave={() => setOver(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
      >
        <input
          ref={inputRef}
          type="file"
          accept={glbOnly ? ".glb" : ".glb,.obj,.ply"}
          hidden
          onChange={(e) => {
            handlePickedFiles(e.target.files);
            e.target.value = "";
          }}
        />
        {file ? (
          <div
            style={{
              width: "100%",
              padding: "12px 14px",
              display: "flex",
              alignItems: "center",
              gap: 10,
              position: "relative",
            }}
          >
            <div className="dz-icon-box" style={{ width: 38, height: 38, flexShrink: 0 }}>
              <MeshCubeIcon />
            </div>
            <div style={{ minWidth: 0, flex: 1 }}>
              <div
                style={{
                  fontSize: "0.78rem",
                  fontWeight: 700,
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                  paddingRight: 22,
                }}
              >
                {file.name}
              </div>
              <div style={{ fontSize: "0.68rem", color: "var(--dim)", marginTop: 2 }}>
                {extLabel} · {(file.size / 1024 / 1024).toFixed(2)} MB
              </div>
            </div>
            <button
              type="button"
              className="dz-clear"
              title={t("common.remove")}
              onClick={(e) => {
                e.stopPropagation();
                setDropError("");
                onClear?.();
              }}
            >
              ×
            </button>
          </div>
        ) : (
          <div className="dz-empty" style={{ padding: "14px 12px" }}>
            <div className="dz-icon-box" style={{ width: 38, height: 38 }}>
              <MeshCubeIcon />
            </div>
            <div className="dz-title">{glbOnly ? "Upload or Drop GLB" : "Upload or Drop Coarse Mesh"}</div>
            <div className="dz-sub">
              {glbOnly ? "GLB" : "GLB · OBJ · PLY (triangles)"}<br />
              {t("dropzone.dragHint")}
            </div>
          </div>
        )}
      </div>
      {dropError && (
        <div className="inline-alert bad" style={{ marginTop: 6 }}>
          {dropError}
        </div>
      )}
    </div>
  );
}

import React, { useRef, useState } from "react";
import { UploadCloudIcon } from "./Icons.jsx";
import { useLanguage } from "../i18n.jsx";
import { isAssetDragEvent, resolveDroppedImageFile } from "../utils/assetDrop.js";

export default function DropZone({
  file,
  onFile,
  onClear,
  preview,
  title = "Upload or Drop Image",
  subtitle = "JPG · PNG · WEBP",
  compact = false,
}) {
  const { t } = useLanguage();
  const [over, setOver] = useState(false);
  const [dropError, setDropError] = useState("");
  const inputRef = useRef(null);

  function handlePickedFiles(files) {
    const f = files?.[0];
    if (f && /^image\//.test(f.type)) {
      setDropError("");
      onFile(f);
    }
  }

  async function handleDrop(e) {
    e.preventDefault();
    setOver(false);
    setDropError("");
    try {
      const { file: resolved, error } = await resolveDroppedImageFile(e.dataTransfer, t);
      if (error) {
        setDropError(error);
        return;
      }
      if (resolved) onFile(resolved);
    } catch (err) {
      setDropError(err.message || "Asset load failed");
    }
  }

  return (
    <div>
      <div
        className={`studio-dropzone ${over ? "over" : ""} ${file ? "filled" : ""}`}
        style={compact ? { minHeight: file ? 120 : 128 } : undefined}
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
          accept="image/png,image/jpeg,image/webp"
          hidden
          onChange={(e) => {
            handlePickedFiles(e.target.files);
            e.target.value = "";
          }}
        />
        {file ? (
          <div className="dz-preview-wrap">
            <img src={preview} alt="Input preview" />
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
            <div className="dz-preview-meta">
              <span>{file.name}</span>
              <span style={{ color: "var(--dim)", flexShrink: 0 }}>
                {(file.size / 1024 / 1024).toFixed(2)} MB
              </span>
            </div>
          </div>
        ) : (
          <div className="dz-empty" style={compact ? { padding: "14px 12px" } : undefined}>
            <div className="dz-icon-box" style={compact ? { width: 38, height: 38 } : undefined}>
              <UploadCloudIcon size={compact ? 19 : 22} />
            </div>
            <div className="dz-title">{title}</div>
            <div className="dz-sub">
              {subtitle}<br />
              {t("dropzone.dragHint")}
            </div>
          </div>
        )}
      </div>
      {dropError && <div className="inline-alert bad" style={{ marginTop: 6 }}>{dropError}</div>}
    </div>
  );
}

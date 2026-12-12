import React, { useRef, useState } from "react";
import { useLanguage } from "../i18n.jsx";
import { isAssetDragEvent, resolveDroppedImageFile } from "../utils/assetDrop.js";

const SLOTS = [
  { key: "front", label: "Front", hint: "0°" },
  { key: "left", label: "Left", hint: "90°" },
  { key: "back", label: "Back", hint: "180°" },
  { key: "right", label: "Right", hint: "270°" },
];

function ViewSlot({ slot, file, preview, onSelect, onClear, onError }) {
  const { t } = useLanguage();
  const [over, setOver] = useState(false);
  const inputRef = useRef(null);

  function pick(files) {
    const f = files?.[0];
    if (f && /^image\//.test(f.type)) {
      onError("");
      onSelect(slot.key, f);
    }
  }

  async function handleDrop(e) {
    e.preventDefault();
    setOver(false);
    onError("");
    try {
      const { file: resolved, error } = await resolveDroppedImageFile(e.dataTransfer, t);
      if (error) {
        onError(error);
        return;
      }
      if (resolved) onSelect(slot.key, resolved);
    } catch (err) {
      onError(err.message || "Asset load failed");
    }
  }

  return (
    <div
      className={`mv-mini-slot ${over ? "over" : ""} ${file ? "filled" : ""}`}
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
          pick(e.target.files);
          e.target.value = "";
        }}
      />
      <div className="mv-mini-top">
        <span>
          {slot.label} <span style={{ color: "var(--muted)" }}>{slot.hint}</span>
        </span>
        {file && (
          <button
            type="button"
            className="dz-clear"
            style={{ position: "static", width: 18, height: 18, fontSize: "0.78rem" }}
            title={t("common.remove")}
            onClick={(e) => {
              e.stopPropagation();
              onClear(slot.key);
            }}
          >
            ×
          </button>
        )}
      </div>
      <div className="mv-mini-body">
        {file ? (
          <img src={preview} alt={slot.label} />
        ) : (
          <span className="mv-mini-plus">+</span>
        )}
      </div>
    </div>
  );
}

export default function MultiViewDropZone({ files, previews, onSelect, onClear }) {
  const [dropError, setDropError] = useState("");
  const count = SLOTS.filter((s) => Boolean(files[s.key])).length;

  return (
    <div className="mv-sidebar-wrap">
      <div className="mv-sidebar-head">
        <span>Pixal3D Multi-View (Drag from PC / Assets)</span>
        <span className="panel-pill">{count} / 4</span>
      </div>
      <div className="mv-sidebar-grid">
        {SLOTS.map((slot) => (
          <ViewSlot
            key={slot.key}
            slot={slot}
            file={files[slot.key]}
            preview={previews[slot.key]}
            onSelect={onSelect}
            onClear={onClear}
            onError={setDropError}
          />
        ))}
      </div>
      {dropError && <div className="inline-alert bad">{dropError}</div>}
    </div>
  );
}

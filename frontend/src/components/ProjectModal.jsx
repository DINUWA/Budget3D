import React, { useEffect, useRef, useState } from "react";
import { useLanguage } from "../i18n.jsx";
import { FolderAssetsIcon } from "./Icons.jsx";

export default function ProjectModal({
  open,
  mode = "create", // "create" | "rename"
  initialName = "",
  onClose,
  onSubmit,
}) {
  const { t } = useLanguage();
  const [name, setName] = useState(initialName);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const inputRef = useRef(null);

  useEffect(() => {
    if (open) {
      setName(initialName || "");
      setError("");
      setSubmitting(false);
      setTimeout(() => {
        inputRef.current?.focus();
        inputRef.current?.select();
      }, 20);
    }
  }, [open, initialName]);

  if (!open) return null;

  const isRename = mode === "rename";

  async function handleSubmit(e) {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setError(t("projects.nameRequired"));
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      await onSubmit(trimmed);
      onClose();
    } catch (err) {
      setError(err?.message || "Failed to save project");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="project-modal-title"
      onClick={() => !submitting && onClose()}
    >
      <form
        className="modal-card project-modal-card"
        onClick={(e) => e.stopPropagation()}
        onSubmit={handleSubmit}
      >
        <div className="modal-head">
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span className="panel-title-icon">
              <FolderAssetsIcon size={14} />
            </span>
            <h3 id="project-modal-title">
              {isRename ? t("projects.renameTitle") : t("projects.createTitle")}
            </h3>
          </div>
          <button
            type="button"
            className="btn-ghost"
            style={{ padding: "4px 10px" }}
            disabled={submitting}
            onClick={onClose}
          >
            ✕
          </button>
        </div>

        <p style={{ fontSize: "0.78rem", color: "var(--dim)", lineHeight: 1.45 }}>
          {isRename ? t("projects.renameDesc") : t("projects.createDesc")}
        </p>

        <label className="field">
          <span>{t("projects.nameLabel")}</span>
          <input
            ref={inputRef}
            type="text"
            maxLength={120}
            value={name}
            placeholder={t("projects.namePlaceholder")}
            disabled={submitting}
            onChange={(e) => {
              setName(e.target.value);
              if (error) setError("");
            }}
          />
        </label>

        {error && <div className="inline-alert bad">{error}</div>}

        <div className="project-modal-actions">
          <button
            type="button"
            className="btn-ghost"
            disabled={submitting}
            onClick={onClose}
          >
            {t("projects.cancel")}
          </button>
          <button
            type="submit"
            className="btn-cosmic compact"
            disabled={submitting || !name.trim()}
          >
            {submitting
              ? "Saving…"
              : isRename
                ? t("projects.renameConfirm")
                : t("projects.createConfirm")}
          </button>
        </div>
      </form>
    </div>
  );
}

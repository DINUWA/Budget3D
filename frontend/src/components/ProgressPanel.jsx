import React from "react";
import { useLanguage } from "../i18n.jsx";

export default function ProgressPanel({ status, progress, stageLabel, onCancel }) {
  const { t } = useLanguage();
  const pct = Math.round((progress || 0) * 100);
  return (
    <div className="card center">
      <div className="spinner" />
      <h2>{stageLabel}</h2>
      <div className="bar">
        <div className="bar-fill" style={{ width: `${pct}%` }} />
      </div>
      <p className="dim">{t("progress.preparingModel", { pct })}</p>
      <button className="btn" onClick={onCancel}>Cancel</button>
    </div>
  );
}

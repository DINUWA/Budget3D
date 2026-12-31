import React from "react";
import {
  ImageGenIcon,
  MeshCubeIcon,
  MeshRefineIcon,
  SplatOrbIcon,
  TextureIcon,
  SystemChipIcon,
} from "./Icons.jsx";

const CATEGORIES = [
  { id: "image_gen", label: "Image Gen", icon: ImageGenIcon, placeholder: false },
  { id: "mesh", label: "Mesh Model", icon: MeshCubeIcon, placeholder: false },
  { id: "gsplat", label: "3DGS Model", icon: SplatOrbIcon, placeholder: false },
  { id: "mesh_refine", label: "3D Mesh Refine", icon: MeshRefineIcon, placeholder: false },
  { id: "texture", label: "Texture", icon: TextureIcon, placeholder: false },
];

export default function LeftNavRail({ category, onSelectCategory, backendOk, onOpenSystem }) {
  return (
    <aside className="nav-rail" aria-label="Model categories">
      <div className="nav-top">
        <div className="brand-mark" title="Budget3D Studio">
          <img src="./icon.png" alt="Budget3D Studio" className="brand-mark-img" />
        </div>

        <div className="rail-items">
          {CATEGORIES.map((item) => {
            const Icon = item.icon;
            const active = category === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={`rail-btn ${active ? "active" : ""}`}
                onClick={() => onSelectCategory(item.id)}
                title={item.placeholder ? `${item.label} (Placeholder)` : item.label}
              >
                <span className="rail-icon">
                  <Icon />
                </span>
                <span className="rail-label">{item.label}</span>
                {item.placeholder && <span className="rail-soon">Soon</span>}
              </button>
            );
          })}
        </div>
      </div>

      <div className="rail-bottom">
        <button
          type="button"
          className="rail-btn"
          onClick={onOpenSystem}
          title="Settings & Model Management"
        >
          <span className="rail-icon">
            <SystemChipIcon />
          </span>
          <span className={`status-dot ${backendOk === true ? "ok" : backendOk === false ? "bad" : ""}`} />
          <span className="rail-label">Settings</span>
        </button>
      </div>
    </aside>
  );
}

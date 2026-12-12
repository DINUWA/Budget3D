import React, { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import * as THREE from "three";

const AXES = [
  { key: "x", label: "X", dir: new THREE.Vector3(1, 0, 0), color: "#fb7185" },
  { key: "y", label: "Y", dir: new THREE.Vector3(0, 1, 0), color: "#34d399" },
  { key: "z", label: "Z", dir: new THREE.Vector3(0, 0, 1), color: "#7dd3fc" },
];

const DEFAULT_QUAT = new THREE.Quaternion().setFromEuler(new THREE.Euler(-0.32, 0.55, 0, "YXZ"));

function drawGizmo(canvas, cameraQuat) {
  if (!canvas) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const size = 50;
  if (canvas.width !== size * dpr || canvas.height !== size * dpr) {
    canvas.width = size * dpr;
    canvas.height = size * dpr;
  }
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, size, size);

  const cx = size / 2;
  const cy = size / 2;
  const radius = 15;
  const inv = cameraQuat.clone().invert();

  const items = [];
  for (const axis of AXES) {
    const v = axis.dir.clone().applyQuaternion(inv);
    items.push({
      positive: true,
      label: axis.label,
      color: axis.color,
      x: cx + v.x * radius,
      y: cy - v.y * radius,
      z: v.z,
    });
    items.push({
      positive: false,
      label: "",
      color: "rgba(148, 155, 178, 0.32)",
      x: cx - v.x * (radius * 0.72),
      y: cy + v.y * (radius * 0.72),
      z: -v.z,
    });
  }

  // Paint back-to-front so closer axes appear in front
  items.sort((a, b) => a.z - b.z);

  for (const item of items) {
    const alpha = item.positive ? 0.55 + 0.45 * ((item.z + 1) / 2) : 0.35;
    ctx.save();
    ctx.globalAlpha = Math.max(0.2, Math.min(1, alpha));

    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(item.x, item.y);
    ctx.strokeStyle = item.color;
    ctx.lineWidth = item.positive ? 2 : 1.25;
    ctx.lineCap = "round";
    ctx.stroke();

    if (item.positive) {
      const dotR = 5.4 + item.z * 0.7;
      ctx.beginPath();
      ctx.arc(item.x, item.y, dotR, 0, Math.PI * 2);
      ctx.fillStyle = item.color;
      ctx.fill();

      ctx.fillStyle = "#0a0b11";
      ctx.font = "700 7.5px 'Segoe UI', system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(item.label, item.x, item.y + 0.4);
    } else {
      ctx.beginPath();
      ctx.arc(item.x, item.y, 2, 0, Math.PI * 2);
      ctx.fillStyle = item.color;
      ctx.fill();
    }
    ctx.restore();
  }
}

const AxisGizmo = forwardRef(function AxisGizmo(_, ref) {
  const canvasRef = useRef(null);

  useEffect(() => {
    drawGizmo(canvasRef.current, DEFAULT_QUAT);
  }, []);

  useImperativeHandle(ref, () => ({
    setQuaternion(q) {
      drawGizmo(canvasRef.current, q || DEFAULT_QUAT);
    },
    reset() {
      drawGizmo(canvasRef.current, DEFAULT_QUAT);
    },
  }));

  return (
    <div className="axis-gizmo" title="3D Coordinate Axes (Syncs with camera)">
      <canvas ref={canvasRef} style={{ width: 50, height: 50, display: "block" }} />
    </div>
  );
});

export default AxisGizmo;

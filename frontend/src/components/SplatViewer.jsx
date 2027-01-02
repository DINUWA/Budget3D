import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { Viewer as SplatViewerCore, SceneFormat } from "@mkkellogg/gaussian-splats-3d";
import { captureCanvasThumbnail } from "../utils/thumbnailRenderer.js";
import { useLanguage } from "../i18n.jsx";

/** Compute sampled bounding box/sphere and move the camera so the object fills the view. */
function fitCamera(viewer) {
  const mesh = viewer.splatMesh;
  if (!mesh || !mesh.getSplatCount) return null;
  const total = mesh.getSplatCount();
  if (!total) return null;
  const tmp = new THREE.Vector3();
  const box = new THREE.Box3();
  const samples = 2000;
  const stride = Math.max(1, Math.floor(total / samples));
  for (let i = 0; i < total; i += stride) {
    mesh.getSplatCenter(i, tmp);
    box.expandByPoint(tmp);
  }
  if (box.isEmpty()) return null;
  const center = box.getCenter(new THREE.Vector3());
  const sphere = box.getBoundingSphere(new THREE.Sphere());
  const dist = Math.max(sphere.radius * 2.6, 0.5);
  const cam = viewer.camera;
  cam.position.set(center.x, center.y + dist * 0.2, center.z + dist);
  cam.lookAt(center);
  if (viewer.controls) {
    viewer.controls.target.copy(center);
    viewer.controls.update();
  }
  return { box, center, sphere };
}

export default function SplatViewer({
  plyUrl,
  showGrid = true,
  autoRotate = false,
  resetTrigger = 0,
  onCameraQuaternion,
  needsThumbnail = false,
  onThumbnailCaptured,
}) {
  const containerRef = useRef(null);
  const viewerRef = useRef(null);
  const gridRef = useRef(null);
  const onQuatRef = useRef(onCameraQuaternion);
  onQuatRef.current = onCameraQuaternion;
  const thumbRef = useRef({ needs: needsThumbnail, cb: onThumbnailCaptured, captured: false });
  thumbRef.current = { ...thumbRef.current, needs: needsThumbnail, cb: onThumbnailCaptured };
  const { t } = useLanguage();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    const threeScene = new THREE.Scene();
    const grid = new THREE.GridHelper(4, 24, 0x6d28d9, 0x26293a);
    grid.visible = showGrid;
    grid.position.y = -0.001;
    threeScene.add(grid);
    gridRef.current = grid;

    const viewer = new SplatViewerCore({
      threeScene,
      rootElement: containerRef.current,
      sharedMemoryForWorkers: false,
    });
    viewerRef.current = viewer;
    let disposed = false;
    let syncFrame = null;
    const lastQuat = new THREE.Quaternion(NaN, NaN, NaN, NaN);

    function syncCameraGizmo() {
      if (disposed) return;
      const q = viewer.camera?.quaternion;
      if (q && !lastQuat.equals(q)) {
        lastQuat.copy(q);
        onQuatRef.current?.(q);
      }
      syncFrame = requestAnimationFrame(syncCameraGizmo);
    }

    viewer
      .addSplatScene(plyUrl, {
        format: SceneFormat.Ply,
        progressiveLoad: false,
        showLoadingUI: false,
      })
      .then(() => {
        if (disposed) return;
        setLoading(false);
        viewer.start();
        const bounds = fitCamera(viewer);
        if (bounds) {
          const gridScale = Math.max(1, bounds.sphere.radius * 0.9);
          grid.scale.set(gridScale, 1, gridScale);
          grid.position.set(bounds.center.x, bounds.box.min.y - 0.002, bounds.center.z);
        }
        if (viewer.controls) {
          viewer.controls.autoRotate = autoRotate;
          viewer.controls.autoRotateSpeed = 1.6;
        }
        viewer.forceRenderNextFrame?.();
        syncCameraGizmo();
        if (thumbRef.current.needs && thumbRef.current.cb && !thumbRef.current.captured) {
          thumbRef.current.captured = true;
          const prevGrid = grid.visible;
          setTimeout(() => {
            if (disposed) return;
            const canvas = viewer.renderer?.domElement || containerRef.current?.querySelector("canvas");
            if (!canvas) return;
            grid.visible = false;
            try {
              viewer.render?.();
            } catch {
              /* ignore */
            }
            captureCanvasThumbnail(canvas).then((blob) => {
              if (!disposed && blob) thumbRef.current.cb?.(blob);
            });
            grid.visible = prevGrid;
            viewer.forceRenderNextFrame?.();
          }, 180);
        }
      })
      .catch((e) => {
        if (disposed) return;
        setError(String(e));
        setLoading(false);
      });

    return () => {
      disposed = true;
      if (syncFrame) cancelAnimationFrame(syncFrame);
      gridRef.current = null;
      viewerRef.current = null;
      grid.geometry?.dispose();
      if (Array.isArray(grid.material)) {
        grid.material.forEach((m) => m.dispose());
      } else {
        grid.material?.dispose();
      }
      try {
        viewer.dispose();
      } catch {
        /* ignore */
      }
    };
  }, [plyUrl]);

  useEffect(() => {
    if (gridRef.current) {
      gridRef.current.visible = showGrid;
      viewerRef.current?.forceRenderNextFrame?.();
    }
  }, [showGrid]);

  useEffect(() => {
    if (viewerRef.current?.controls) {
      viewerRef.current.controls.autoRotate = autoRotate;
      viewerRef.current.controls.autoRotateSpeed = 1.6;
      viewerRef.current.forceRenderNextFrame?.();
    }
  }, [autoRotate]);

  useEffect(() => {
    if (resetTrigger && viewerRef.current && !loading && !error) {
      fitCamera(viewerRef.current);
      viewerRef.current.forceRenderNextFrame?.();
    }
  }, [resetTrigger, loading, error]);

  return (
    <div className="viewer-canvas-host">
      <div ref={containerRef} style={{ width: "100%", height: "100%" }} />
      {loading && (
        <div className="viewport-overlay">
          <div className="spinner" />
          <span>{t("viewer.loadingSplat")}</span>
        </div>
      )}
      {error && (
        <div className="viewport-overlay">
          <div className="inline-alert bad">
            ⚠️ Preview load fail: {error}
            <br />
            {t("viewer.splatErrorHint")}
          </div>
        </div>
      )}
    </div>
  );
}

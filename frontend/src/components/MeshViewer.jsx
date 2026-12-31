import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { useLanguage } from "../i18n.jsx";

export default function MeshViewer({
  url,
  showGrid = true,
  faceOrientation = false,
  autoRotate = false,
  resetTrigger = 0,
  onCameraQuaternion,
}) {
  const container = useRef(null);
  const controlsRef = useRef(null);
  const cameraRef = useRef(null);
  const gridRef = useRef(null);
  const orientationRef = useRef(false);
  orientationRef.current = faceOrientation;
  const boundsSphereRef = useRef(null);
  const onQuatRef = useRef(onCameraQuaternion);
  onQuatRef.current = onCameraQuaternion;
  const { t } = useLanguage();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let disposed = false;
    let frame;
    const host = container.current;
    setLoading(true);
    setError("");

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, 1, 0.001, 1000);
    cameraRef.current = camera;

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 0.85;
    host.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.autoRotate = autoRotate;
    controls.autoRotateSpeed = 1.6;
    controlsRef.current = controls;

    const pmrem = new THREE.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    const environment = pmrem.fromScene(room);
    room.dispose();
    scene.environment = environment.texture;
    scene.add(new THREE.HemisphereLight(0xffffff, 0x3b3f54, 1));

    const grid = new THREE.GridHelper(4, 24, 0x6d28d9, 0x26293a);
    grid.visible = showGrid;
    grid.position.y = -0.001;
    scene.add(grid);
    gridRef.current = grid;

    function disposeModel(model) {
      const textures = new Set();
      model.traverse((object) => {
        object.geometry?.dispose();
        const materials = object.material
          ? Array.isArray(object.material)
            ? object.material
            : [object.material]
          : [];
        for (const material of materials) {
          for (const value of Object.values(material)) {
            if (value?.isTexture) textures.add(value);
          }
          material.dispose();
        }
      });
      textures.forEach((texture) => texture.dispose());
    }

    // Keep the original material references (including multi-material groups).
    // Three's normal shader handles morph targets, skinning and instancing.
    const orientation = new THREE.MeshNormalMaterial({ side: THREE.DoubleSide, flatShading: true });
    orientation.onBeforeCompile = (shader) => {
      shader.fragmentShader = shader.fragmentShader.replace(
        "packNormalToRGB( normal )",
        `(gl_FrontFacing ? vec3(0.18, 0.48, 1.0) : vec3(1.0, 0.21, 0.26))
          * (0.55 + 0.45 * abs(normal.z))`
      );
    };
    const originals = new Map();
    let showingOrientation = false;
    function setOrientation(enabled) {
      for (const [object, material] of originals) {
        object.material = enabled ? orientation : material;
      }
      showingOrientation = enabled;
    }

    new GLTFLoader().load(
      url,
      ({ scene: model }) => {
        if (disposed) {
          disposeModel(model);
          return;
        }
        scene.add(model);
        model.traverse(object => {
          if (object.isMesh) originals.set(object, object.material);
        });
        setOrientation(orientationRef.current);
        const bounds = new THREE.Box3().setFromObject(model);
        grid.position.y = bounds.min.y - 0.002;
        const sphere = bounds.getBoundingSphere(new THREE.Sphere());
        boundsSphereRef.current = sphere;
        const distance = Math.max(sphere.radius * 2.8, 0.1);
        controls.target.copy(sphere.center);
        camera.position.copy(sphere.center).add(new THREE.Vector3(distance * 0.7, distance * 0.3, distance));
        camera.lookAt(sphere.center);
        controls.update();
        setLoading(false);
      },
      undefined,
      (e) => {
        if (!disposed) {
          setLoading(false);
          setError(String(e?.message || e));
        }
      }
    );

    const resize = new ResizeObserver(() => {
      const width = Math.max(host.clientWidth, 1);
      const height = Math.max(host.clientHeight, 1);
      renderer.setSize(width, height);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
    });
    resize.observe(host);

    const lastQuat = new THREE.Quaternion(NaN, NaN, NaN, NaN);
    function render() {
      if (showingOrientation !== orientationRef.current) setOrientation(orientationRef.current);
      controls.update();
      if (!lastQuat.equals(camera.quaternion)) {
        lastQuat.copy(camera.quaternion);
        onQuatRef.current?.(camera.quaternion);
      }
      renderer.render(scene, camera);
      frame = requestAnimationFrame(render);
    }
    render();

    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      resize.disconnect();
      controls.dispose();
      setOrientation(false);
      originals.clear();
      orientation.dispose();
      disposeModel(scene);
      environment.dispose();
      pmrem.dispose();
      renderer.dispose();
      renderer.domElement.remove();
      controlsRef.current = null;
      cameraRef.current = null;
      gridRef.current = null;
      boundsSphereRef.current = null;
    };
  }, [url]);

  useEffect(() => {
    if (gridRef.current) gridRef.current.visible = showGrid;
  }, [showGrid]);

  useEffect(() => {
    if (controlsRef.current) controlsRef.current.autoRotate = autoRotate;
  }, [autoRotate]);

  useEffect(() => {
    if (!resetTrigger) return;
    const sphere = boundsSphereRef.current;
    const controls = controlsRef.current;
    const camera = cameraRef.current;
    if (!sphere || !controls || !camera) return;
    const distance = Math.max(sphere.radius * 2.8, 0.1);
    controls.target.copy(sphere.center);
    camera.position.copy(sphere.center).add(new THREE.Vector3(distance * 0.7, distance * 0.3, distance));
    camera.lookAt(sphere.center);
    controls.update();
  }, [resetTrigger]);

  return (
    <div className="viewer-canvas-host">
      <div ref={container} style={{ width: "100%", height: "100%" }} />
      {loading && (
        <div className="viewport-overlay">
          <div className="spinner" />
          <span>{t("viewer.loadingMesh")}</span>
        </div>
      )}
      {error && (
        <div className="viewport-overlay">
          <div className="inline-alert bad">Preview error: {error}</div>
        </div>
      )}
    </div>
  );
}

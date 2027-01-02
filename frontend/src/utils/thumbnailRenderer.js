import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const THUMB_W = 320;
const THUMB_H = 240;

let sharedRenderer = null;
let sharedEnvironment = null;
let queue = Promise.resolve();
const inflight = new Map();

function ensureRenderer() {
  if (sharedRenderer) return { renderer: sharedRenderer, env: sharedEnvironment };
  const renderer = new THREE.WebGLRenderer({
    antialias: true,
    alpha: true,
    preserveDrawingBuffer: true,
  });
  renderer.setPixelRatio(1);
  renderer.setSize(THUMB_W, THUMB_H, false);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.92;
  renderer.setClearColor(0x000000, 0);

  const pmrem = new THREE.PMREMGenerator(renderer);
  const room = new RoomEnvironment();
  const envTarget = pmrem.fromScene(room);
  room.dispose();
  pmrem.dispose();

  sharedRenderer = renderer;
  sharedEnvironment = envTarget.texture;
  return { renderer: sharedRenderer, env: sharedEnvironment };
}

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

function renderGltfToPngBlob(url) {
  return new Promise((resolve, reject) => {
    const loader = new GLTFLoader();
    loader.load(
      url,
      ({ scene: model }) => {
        let scene = null;
        try {
          const { renderer, env } = ensureRenderer();
          scene = new THREE.Scene();
          scene.environment = env;
          scene.add(new THREE.HemisphereLight(0xffffff, 0x3b3f54, 1.05));
          const keyLight = new THREE.DirectionalLight(0xffffff, 0.7);
          keyLight.position.set(2, 4, 3);
          scene.add(keyLight);
          scene.add(model);

          const bounds = new THREE.Box3().setFromObject(model);
          if (bounds.isEmpty()) {
            throw new Error("Empty mesh bounding box");
          }
          const size = bounds.getSize(new THREE.Vector3());
          const center = bounds.getCenter(new THREE.Vector3());
          const camera = new THREE.PerspectiveCamera(38, THUMB_W / THUMB_H, 0.001, 1000);
          const fovRad = THREE.MathUtils.degToRad(camera.fov);
          const fitHeight = size.y * 1.18;
          const fitWidth = (size.x * 1.18) / camera.aspect;
          const maxDim = Math.max(fitHeight, fitWidth, size.z * 0.85, 0.1);
          const dist = Math.max(maxDim / (2 * Math.tan(fovRad / 2)), 0.12);

          // Subtle front-3/4 angle so untextured clay & textured meshes both show depth
          const offset = new THREE.Vector3(0.45, 0.22, 1.0).normalize().multiplyScalar(dist * 1.08);
          camera.position.copy(center).add(offset);
          camera.lookAt(center);

          renderer.render(scene, camera);
          renderer.domElement.toBlob(
            (blob) => {
              disposeModel(model);
              if (blob && blob.size > 0) resolve(blob);
              else reject(new Error("Failed to encode thumbnail PNG"));
            },
            "image/png",
          );
        } catch (err) {
          disposeModel(model);
          reject(err);
        }
      },
      undefined,
      (err) => reject(err || new Error("Failed to load GLB for thumbnail")),
    );
  });
}

/**
 * Queues sequential offscreen WebGL rendering of a GLB asset into a PNG Blob.
 * Reuses a single renderer instance to avoid exhausting WebGL contexts.
 */
export function renderMeshThumbnail(url) {
  if (!url) return Promise.reject(new Error("Missing mesh URL"));
  if (inflight.has(url)) return inflight.get(url);

  const task = queue.then(() => renderGltfToPngBlob(url));
  queue = task.catch(() => {});
  inflight.set(url, task);
  task.finally(() => {
    inflight.delete(url);
  });
  return task;
}

/**
 * Captures a PNG thumbnail from an already-rendered WebGL canvas (e.g. SplatViewer),
 * scaled down to fit within THUMB_W x THUMB_H.
 */
export function captureCanvasThumbnail(sourceCanvas) {
  return new Promise((resolve) => {
    if (!sourceCanvas || !sourceCanvas.width || !sourceCanvas.height) {
      resolve(null);
      return;
    }
    try {
      const out = document.createElement("canvas");
      out.width = THUMB_W;
      out.height = THUMB_H;
      const ctx = out.getContext("2d");
      if (!ctx) {
        resolve(null);
        return;
      }
      const scale = Math.min(THUMB_W / sourceCanvas.width, THUMB_H / sourceCanvas.height);
      const drawW = Math.round(sourceCanvas.width * scale);
      const drawH = Math.round(sourceCanvas.height * scale);
      const dx = Math.round((THUMB_W - drawW) / 2);
      const dy = Math.round((THUMB_H - drawH) / 2);
      ctx.drawImage(sourceCanvas, dx, dy, drawW, drawH);
      out.toBlob((blob) => resolve(blob || null), "image/png");
    } catch {
      resolve(null);
    }
  });
}

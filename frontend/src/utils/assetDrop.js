import { fetchAssetAsFile } from "../api.js";
import { translate } from "../i18n.jsx";

export const ASSET_DRAG_MIME = "application/x-budget3d-asset";

export function parseDraggedAsset(dataTransfer) {
  if (!dataTransfer) return null;
  const raw = dataTransfer.getData(ASSET_DRAG_MIME);
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export function isAssetDragEvent(e) {
  const types = e.dataTransfer?.types;
  if (!types) return false;
  return Array.from(types).includes(ASSET_DRAG_MIME) || Array.from(types).includes("Files");
}

export async function resolveDroppedImageFile(dataTransfer, t = (k) => translate("en", k)) {
  const asset = parseDraggedAsset(dataTransfer);
  if (asset) {
    const imgUrl = asset.type === "image" ? asset.url : asset.input_image_url;
    if (!imgUrl) {
      return { error: t("dropError.noSourceImage") };
    }
    const ext = asset.type === "image" ? `.${asset.format || "png"}` : ".png";
    const file = await fetchAssetAsFile(imgUrl, `${asset.name || "cached_image"}${ext}`);
    return { file };
  }
  const f = dataTransfer?.files?.[0];
  if (f && /^image\//.test(f.type)) {
    return { file: f };
  }
  return { file: null };
}

const MESH_EXT_RE = /\.(glb|obj|ply)$/i;

export async function resolveDroppedMeshFile(dataTransfer, t = (k) => translate("en", k)) {
  const asset = parseDraggedAsset(dataTransfer);
  if (asset) {
    if (asset.type === "splat") {
      return {
        error: t("dropError.splatRefineUnsupported"),
      };
    }
    if (asset.type !== "mesh") {
      return { error: t("dropError.notMesh") };
    }
    const ext = `.${asset.format || "glb"}`;
    const file = await fetchAssetAsFile(
      asset.url,
      `${asset.name || "coarse_mesh"}${ext}`,
      "model/gltf-binary"
    );
    return { file, inputImageUrl: asset.input_image_url || null, assetName: asset.name || "asset" };
  }
  const f = dataTransfer?.files?.[0];
  if (f && MESH_EXT_RE.test(f.name || "")) {
    return { file: f };
  }
  if (f) {
    return { error: t("dropError.unsupportedMeshFile") };
  }
  return { file: null };
}

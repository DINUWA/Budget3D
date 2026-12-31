import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  cancelJob,
  deleteAsset,
  fetchAssetAsFile,
  getGpu,
  getHealth,
  greyClayResult,
  jobStatus,
  listAssets,
  startGenerate,
  startGreyClay,
  startImageGenerate,
  startRefine,
  startTexture,
  uploadAsset,
} from "./api.js";
import { GREY_CLAY_PROMPT } from "./constants/clayPrompt.js";
import { useLanguage } from "./i18n.jsx";
import LeftNavRail from "./components/LeftNavRail.jsx";
import CategorySettingsPanel from "./components/CategorySettingsPanel.jsx";
import StudioViewport from "./components/StudioViewport.jsx";
import SaveToPcBar from "./components/SaveToPcBar.jsx";
import AssetLibrary from "./components/AssetLibrary.jsx";
import SettingsModal from "./components/SettingsModal.jsx";

const STAGE_KEYS = {
  queued: "stage.queued",
  preprocessing: "stage.preprocessing",
  sampling: "stage.sampling",
  decoding: "stage.decoding",
  texturing: "stage.texturing",
  exporting: "stage.exporting",
  done: "stage.done",
};

const EMPTY_VIEWS = { front: null, left: null, back: null, right: null };
const FAVORITES_KEY = "budget3d_asset_favorites_v1";

function loadFavorites() {
  try {
    return JSON.parse(localStorage.getItem(FAVORITES_KEY) || "{}") || {};
  } catch {
    return {};
  }
}

export default function App() {
  const { t } = useLanguage();
  const [category, setCategory] = useState("mesh"); // image_gen | mesh | gsplat | texture
  const [lastMeshEngine, setLastMeshEngine] = useState("trellis2");
  const [backend, setBackend] = useState(null);
  const [gpu, setGpu] = useState(null);

  const [file, setFile] = useState(null);
  const [filePreview, setFilePreview] = useState(null);
  const [clayFile, setClayFile] = useState(null);
  const [clayPreview, setClayPreview] = useState(null);
  const [clayNotice, setClayNotice] = useState(null);
  const [clayGenerating, setClayGenerating] = useState(false);
  const [clayJob, setClayJob] = useState(null);
  const [clayMagicPrompt, setClayMagicPrompt] = useState(false);
  const clayInputRevision = useRef(0);
  const clayPollTimerRef = useRef(null);
  const clayJobIdRef = useRef(null);
  const [imageParams, setImageParams] = useState({ prompt: "", canvas: "512x512", magicPrompt: false });
  const [refineMeshFile, setRefineMeshFile] = useState(null);
  const [multiFiles, setMultiFiles] = useState(EMPTY_VIEWS);
  const [multiPreviews, setMultiPreviews] = useState(EMPTY_VIEWS);

  const [refineParams, setRefineParams] = useState({
    resolution: 1536,
    stage_mode: "single_stage",
    steps: 8,
    guidance: 4.0,
    guidance_mode: "cfg",
    accel_mode: "lossless",
    max_tokens: 150000,
    target_faces: 500000,
    seed: "",
    sharp_edges: false,
    clean_coarse: false,
    smooth_normals: true,
    remove_bg: true,
  });

  const [sharedParams, setParams] = useState({
    engine: "trellis2",
    vecshape: { latents: 4096, steps: 30, guidance: 5, target_faces: 0, remove_bg: true },
    quality: "medium",
    budget: 0.5,
    seed: "",
    mode: "product",
    fast: false,
    resolution: 1024,
    texture_size: 2048,
    offload: true,
    steps: 20,
    target_faces: 200000,
    fov: 49.13,
    remove_bg: false,
    smooth_normals: true,
    clean_surface: true,
  });

  const [meshSettings, setMeshSettings] = useState({});
  const params = category === "mesh"
    ? meshSettings[lastMeshEngine] ?? {
        ...sharedParams,
        engine: lastMeshEngine,
        fov: lastMeshEngine === "pixal3d_multiview" ? 20 : 49.13,
      }
    : sharedParams;

  const [assets, setAssets] = useState([]);
  const [assetsLoading, setAssetsLoading] = useState(true);
  const [activeAsset, setActiveAsset] = useState(null);
  const [favorites, setFavorites] = useState(loadFavorites);

  const [job, setJob] = useState(null);
  const [error, setError] = useState(null);
  const [showSystemModal, setShowSystemModal] = useState(false);

  const pollTimerRef = useRef(null);
  const generationRevision = useRef(0);
  const didInitQualityRef = useRef(false);

  const refreshAssets = useCallback(async (selectId = null) => {
    setAssetsLoading(true);
    try {
      const items = await listAssets();
      setAssets(items);
      if (selectId) {
        const found = items.find((a) => a.id === selectId || a.job_id === selectId);
        if (found) setActiveAsset(found);
      }
    } catch {
      /* backend may be starting */
    } finally {
      setAssetsLoading(false);
    }
  }, []);

  const refreshHealth = useCallback(async () => {
    try {
      const h = await getHealth();
      setBackend(h);
      const g = await getGpu();
      setGpu(g);
      if (g.recommended_preset && !didInitQualityRef.current) {
        didInitQualityRef.current = true;
        setParams((p) => ({ ...p, quality: g.recommended_preset }));
      }
    } catch (e) {
      setBackend({ ok: false, error: e.message });
    }
  }, []);

  useEffect(() => {
    refreshHealth();
    refreshAssets();
    return () => {
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
      if (clayPollTimerRef.current) clearInterval(clayPollTimerRef.current);
    };
  }, [refreshHealth, refreshAssets]);

  function handleSelectCategory(nextCategory) {
    setCategory(nextCategory);
    if (nextCategory === "gsplat") {
      setParams((p) => ({ ...p, engine: "budget3d" }));
    } else if (nextCategory === "mesh") {
      setParams((p) => ({ ...p, engine: lastMeshEngine }));
    }
  }

  function handleSetParams(updater) {
    if (category !== "mesh") return setParams(updater);
    setMeshSettings((prev) => ({
      ...prev,
      [lastMeshEngine]: typeof updater === "function"
        ? updater(prev[lastMeshEngine] ?? params)
        : updater,
    }));
  }

  function stopActiveClayJob() {
    if (clayPollTimerRef.current) {
      clearInterval(clayPollTimerRef.current);
      clayPollTimerRef.current = null;
    }
    const activeId = clayJobIdRef.current;
    clayJobIdRef.current = null;
    if (activeId) {
      cancelJob(activeId).catch(() => {});
    }
    setClayGenerating(false);
    setClayJob(null);
  }

  function selectSingleFile(nextFile) {
    clayInputRevision.current += 1;
    stopActiveClayJob();
    setFile(nextFile);
    setClayNotice(null);
    setFilePreview((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return URL.createObjectURL(nextFile);
    });
  }

  function clearSingleFile() {
    clayInputRevision.current += 1;
    stopActiveClayJob();
    setFile(null);
    setFilePreview((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
  }

  function selectClayFile(nextFile) {
    clayInputRevision.current += 1;
    stopActiveClayJob();
    setClayFile(nextFile);
    setClayNotice(null);
    setClayPreview((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return URL.createObjectURL(nextFile);
    });
  }

  function clearClayFile() {
    clayInputRevision.current += 1;
    stopActiveClayJob();
    setClayFile(null);
    setClayPreview((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
  }

  async function handleGenerateGreyClay() {
    if (!file || clayGenerating) return;
    const revision = clayInputRevision.current;
    stopActiveClayJob();
    setClayGenerating(true);
    setClayNotice(null);
    setClayJob({ status: "queued", progress: 0 });
    try {
      const prompt = backend?.engines?.image_edit?.prompt || GREY_CLAY_PROMPT;
      const { job_id } = await startGreyClay(file, prompt, clayMagicPrompt);
      if (revision !== clayInputRevision.current) {
        await cancelJob(job_id).catch(() => {});
        return;
      }
      clayJobIdRef.current = job_id;
      setClayJob({ job_id, status: "queued", progress: 0 });
      clayPollTimerRef.current = setInterval(async () => {
        try {
          const s = await jobStatus(job_id);
          if (revision !== clayInputRevision.current) return;
          setClayJob((prev) => ({ ...prev, ...s }));
          if (s.status === "done") {
            clearInterval(clayPollTimerRef.current);
            clayPollTimerRef.current = null;
            clayJobIdRef.current = null;
            const blob = await greyClayResult(job_id);
            if (revision !== clayInputRevision.current) return;
            const generatedFile = new File([blob], "grey_clay.png", { type: blob.type || "image/png" });
            setClayGenerating(false);
            setClayJob(null);
            selectClayFile(generatedFile);
          } else if (s.status === "cancelled") {
            clearInterval(clayPollTimerRef.current);
            clayPollTimerRef.current = null;
            clayJobIdRef.current = null;
            setClayGenerating(false);
            setClayJob(null);
          } else if (s.status === "error") {
            clearInterval(clayPollTimerRef.current);
            clayPollTimerRef.current = null;
            clayJobIdRef.current = null;
            setClayGenerating(false);
            setClayJob(null);
            setClayNotice(s.error || "Grey Clay generation failed");
          }
        } catch (e) {
          if (revision !== clayInputRevision.current) return;
          clearInterval(clayPollTimerRef.current);
          clayPollTimerRef.current = null;
          clayJobIdRef.current = null;
          setClayGenerating(false);
          setClayJob(null);
          setClayNotice(e.message || "Grey Clay generation failed");
        }
      }, 600);
    } catch (e) {
      if (revision === clayInputRevision.current) {
        setClayNotice(e.message || "Grey Clay generation failed");
      }
      setClayGenerating(false);
      setClayJob(null);
    }
  }

  function handleCancelGreyClay() {
    clayInputRevision.current += 1;
    stopActiveClayJob();
  }

  async function handleSelectRefineMesh({ file: nextMesh, inputImageUrl, assetName }) {
    setRefineMeshFile(nextMesh);
    if (inputImageUrl && !file) {
      try {
        const imgFile = await fetchAssetAsFile(inputImageUrl, `${assetName || "reference"}.png`);
        selectSingleFile(imgFile);
      } catch {
        /* user can pick reference image manually */
      }
    }
  }

  function clearRefineMesh() {
    setRefineMeshFile(null);
  }

  function selectMultiFile(slot, nextFile) {
    setMultiFiles((prev) => ({ ...prev, [slot]: nextFile }));
    setMultiPreviews((prev) => {
      if (prev[slot]) URL.revokeObjectURL(prev[slot]);
      return { ...prev, [slot]: URL.createObjectURL(nextFile) };
    });
  }

  function clearMultiFile(slot) {
    setMultiFiles((prev) => ({ ...prev, [slot]: null }));
    setMultiPreviews((prev) => {
      if (prev[slot]) URL.revokeObjectURL(prev[slot]);
      return { ...prev, [slot]: null };
    });
  }

  const [textureParams, setTextureParams] = useState({ texture_size: 2048, steps: 4, seed: "" });
  const isTexture = category === "texture";
  const isImageGen = category === "image_gen";
  const effectiveEngine = isTexture ? "ultratex" : isImageGen
    ? "ideogram"
    : category === "mesh_refine"
      ? "direct3d_v3"
      : category === "gsplat"
        ? "budget3d"
        : lastMeshEngine;
  const isMultiView = category === "mesh" && effectiveEngine === "pixal3d_multiview";
  const hasInput = isTexture ? Boolean(file && /\.glb$/i.test(refineMeshFile?.name || "")) : isImageGen
    ? Boolean(imageParams.prompt.trim())
    : category === "mesh_refine"
      ? Boolean(refineMeshFile && (file || clayFile))
      : isMultiView
        ? Object.values(multiFiles).some(Boolean)
        : Boolean(file);
  const isGenerating = Boolean(job && !["done", "error", "cancelled"].includes(job.status));

  async function onGenerate() {
    if (!hasInput || isGenerating || clayGenerating) return;
    setError(null);
    if (pollTimerRef.current) clearInterval(pollTimerRef.current);

    const runParams = { ...params, engine: effectiveEngine };
    if (effectiveEngine === "vecshape") {
      const vec = params.vecshape;
      Object.assign(runParams, vec, {
        simplify: vec.target_faces > 0,
        remove_bg: vec.remove_bg && backend?.engines?.vecshape?.bg_removal_ready !== false,
      });
    }
    const revision = ++generationRevision.current;
    setJob({ status: "queued", progress: 0, engine: effectiveEngine });

    try {
      const [width, height] = imageParams.canvas.split("x").map(Number);
      const { job_id } = isTexture
        ? await startTexture(refineMeshFile, file, textureParams)
        : isImageGen
        ? await startImageGenerate(imageParams.prompt, width, height, imageParams.magicPrompt)
        : category === "mesh_refine"
          ? await startRefine(refineMeshFile, file, clayFile, refineParams)
          : await startGenerate(isMultiView ? multiFiles : file, runParams);
      if (revision !== generationRevision.current) {
        await cancelJob(job_id).catch(() => {});
        return;
      }
      setJob({ job_id, status: "queued", progress: 0, engine: effectiveEngine });

      pollTimerRef.current = setInterval(async () => {
        try {
          const s = await jobStatus(job_id);
          if (revision !== generationRevision.current) return;
          setJob((j) => ({ ...j, ...s }));
          if (s.status === "done") {
            clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
            await refreshAssets(job_id);
          } else if (s.status === "cancelled") {
            clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
          } else if (s.status === "error") {
            clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
            setError(s.error);
          }
        } catch {
          if (revision !== generationRevision.current) return;
          clearInterval(pollTimerRef.current);
          pollTimerRef.current = null;
          setError(t("error.backendConnect"));
          setJob(null);
        }
      }, 700);
    } catch (e) {
      if (revision !== generationRevision.current) return;
      setError(e.message);
      setJob(null);
    }
  }

  async function onCancelGeneration() {
    generationRevision.current += 1;
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    if (job?.job_id) {
      await cancelJob(job.job_id).catch(() => {});
    }
    setJob(null);
  }

  async function handleUploadAssetFile(uploadFile) {
    const created = await uploadAsset(uploadFile);
    await refreshAssets(created?.id);
  }

  async function handleDeleteAsset(asset) {
    await deleteAsset(asset.scope, asset.filename);
    setAssets((prev) => prev.filter((item) => item.id !== asset.id));
    setActiveAsset((prev) => (prev?.id === asset.id ? null : prev));
  }

  function handleToggleFavorite(assetId) {
    setFavorites((prev) => {
      const next = { ...prev, [assetId]: !prev[assetId] };
      if (!next[assetId]) delete next[assetId];
      try {
        localStorage.setItem(FAVORITES_KEY, JSON.stringify(next));
      } catch {
        /* ignore storage quota */
      }
      return next;
    });
  }

  async function handleUseImageInGenerator(asset) {
    const imgUrl = asset.type === "image" ? asset.url : asset.input_image_url;
    if (!imgUrl) return;
    try {
      const ext = asset.type === "image" ? `.${asset.format || "png"}` : ".png";
      const loadedFile = await fetchAssetAsFile(imgUrl, `${asset.name || "asset"}${ext}`);
      if (category === "image_gen") {
        handleSelectCategory("mesh");
      }
      if (isMultiView) {
        selectMultiFile("front", loadedFile);
      } else {
        selectSingleFile(loadedFile);
      }
    } catch (e) {
      setError(e.message || "Failed to load image into generator");
    }
  }

  async function handleUseMeshInRefiner(asset) {
    if (!asset || asset.type !== "mesh") return;
    try {
      const ext = `.${asset.format || "glb"}`;
      const loadedMesh = await fetchAssetAsFile(
        asset.url,
        `${asset.name || "coarse_mesh"}${ext}`,
        "model/gltf-binary"
      );
      setRefineMeshFile(loadedMesh);
      handleSelectCategory("mesh_refine");
      if (asset.input_image_url) {
        const imgFile = await fetchAssetAsFile(asset.input_image_url, `${asset.name || "reference"}.png`);
        selectSingleFile(imgFile);
      }
    } catch (e) {
      setError(e.message || "Failed to load mesh into Direct3D-V3 refiner");
    }
  }

  const isGlbJob = job?.engine && !["budget3d", "ideogram"].includes(job.engine);
  const stageLabel =
    job?.engine === "ideogram" && job.status === "sampling"
      ? t("stage.imageSampling")
      : job?.engine === "ideogram" && job.status === "decoding"
        ? t("stage.imageDecoding")
        : job?.engine === "direct3d_v3" && job?.status === "decoding"
      ? t("stage.direct3dDecoding")
      : job?.engine === "direct3d_v3" && job?.status === "exporting"
        ? t("stage.direct3dExporting")
        : isGlbJob && job?.status === "decoding"
          ? t("stage.meshDecoding")
          : STAGE_KEYS[job?.status]
            ? t(STAGE_KEYS[job.status])
            : t("stage.processing");

  return (
    <div className="studio-shell">
      <LeftNavRail
        category={category}
        onSelectCategory={handleSelectCategory}
        backendOk={backend?.ok}
        onOpenSystem={() => setShowSystemModal(true)}
      />

      <CategorySettingsPanel
        category={category}
        params={{ ...params, engine: effectiveEngine }}
        setParams={handleSetParams}
        onMeshEngineChange={setLastMeshEngine}
        imageParams={imageParams}
        setImageParams={setImageParams}
        textureParams={textureParams}
        setTextureParams={setTextureParams}
        refineParams={refineParams}
        setRefineParams={setRefineParams}
        gpu={gpu}
        backend={backend}
        file={file}
        filePreview={filePreview}
        onSelectFile={selectSingleFile}
        onClearFile={clearSingleFile}
        clayFile={clayFile}
        clayPreview={clayPreview}
        onSelectClayFile={selectClayFile}
        onClearClayFile={clearClayFile}
        onGenerateGreyClay={handleGenerateGreyClay}
        onCancelGreyClay={handleCancelGreyClay}
        clayGenerating={clayGenerating}
        clayJob={clayJob}
        clayMagicPrompt={clayMagicPrompt}
        setClayMagicPrompt={setClayMagicPrompt}
        clayNotice={clayNotice}
        refineMeshFile={refineMeshFile}
        onSelectRefineMesh={handleSelectRefineMesh}
        onClearRefineMesh={clearRefineMesh}
        multiFiles={multiFiles}
        multiPreviews={multiPreviews}
        onSelectMultiFile={selectMultiFile}
        onClearMultiFile={clearMultiFile}
        hasInput={hasInput}
        isGenerating={isGenerating}
        onGenerate={onGenerate}
      />

      <main className="center-workspace">
        <StudioViewport
          activeAsset={activeAsset}
          onSelectAsset={setActiveAsset}
          imageMode={isImageGen}
          generation={job}
          stageLabel={stageLabel}
          error={error}
          onClearError={() => {
            setError(null);
            setJob(null);
          }}
          onCancelGeneration={onCancelGeneration}
        />

        <SaveToPcBar
          activeAsset={activeAsset}
          onUseImageInGenerator={handleUseImageInGenerator}
          onUseMeshInRefiner={handleUseMeshInRefiner}
        />
      </main>

      <AssetLibrary
        assets={assets}
        loading={assetsLoading}
        activeAsset={activeAsset}
        onSelectAsset={setActiveAsset}
        onUploadAssetFile={handleUploadAssetFile}
        onDeleteAsset={handleDeleteAsset}
        onRefresh={() => refreshAssets()}
        favorites={favorites}
        onToggleFavorite={handleToggleFavorite}
        onUseImageInGenerator={handleUseImageInGenerator}
        onUseMeshInRefiner={handleUseMeshInRefiner}
      />

      <SettingsModal
        onSetup={(tab, modelId) => {
          if (modelId === "trellis2") {
            setCategory("mesh");
            setLastMeshEngine("trellis2");
            setParams(p => ({ ...p, engine: "trellis2" }));
          } else if (modelId) {
            setCategory("gsplat");
            setParams(p => ({ ...p, engine: "budget3d", quality: gpu.recommended_preset }));
          }
          setShowSystemModal(Boolean(tab));
        }}
        open={showSystemModal}
        onClose={() => setShowSystemModal(false)}
        backend={backend}
        gpu={gpu}
        isGenerating={isGenerating}
        onModelsChanged={refreshHealth}
      />
    </div>
  );
}

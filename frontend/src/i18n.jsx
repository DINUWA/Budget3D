import React, { createContext, useCallback, useContext, useEffect, useState } from "react";

export const LANGUAGE_STORAGE_KEY = "budget3d_language_v1";
export const SUPPORTED_LANGUAGES = [
  { id: "en", label: "English" },
  { id: "si", label: "සිංහල" },
];

const TRANSLATIONS = {
  en: {
    // App stages & errors
    "stage.queued": "Queued…",
    "stage.preprocessing": "Preparing image…",
    "stage.sampling": "Running 3D diffusion sampling…",
    "stage.imageSampling": "Generating image…",
    "stage.imageDecoding": "Decoding image…",
    "stage.decoding": "Decoding Gaussians…",
    "stage.texturing": "Generating textures…",
    "stage.exporting": "Baking UV textures and building GLB…",
    "stage.done": "Ready!",
    "stage.direct3dDecoding": "Extracting high-detail mesh…",
    "stage.direct3dExporting": "Optimizing refined mesh and building GLB…",
    "stage.meshDecoding": "Decoding 3D mesh…",
    "stage.processing": "Processing…",
    "error.backendConnect": "Cannot connect to the backend",
    "clay.comingSoonNotice":
      "The Image Generation / Editing AI model has not been added to the app yet (Coming Soon). Once connected in a future update, the Grey Clay image will be generated automatically from your Color image. For now, you can copy the prompt below, generate a Grey Clay image with an external AI tool, and upload it here.",

    // Settings Modal
    "settings.title": "⚡ Budget3D Studio — Settings",
    "settings.close": "Close",
    "settings.tab.general": "General",
    "settings.tab.models": "Model Management",
    "settings.language.label": "Language",
    "settings.language.hint": "Choose app display language",
    "settings.models.desc": "Download, install, or uninstall the AI models used by the app here.",
    "settings.models.uninstallBlocked": "Uninstalling is temporarily disabled while a generation job is running.",

    // Asset Library
    "assets.dragHint": "Assets in this project appear here. Click to view, or drag into a generator step.",
    "assets.emptyFilter": "No assets match this filter.",
    "assets.emptyProject": "This project folder is empty. Generate a model/image or upload an asset.",
    "assets.noSelectionDesc": "Select an item from the Assets tab to view its properties.",

    // Projects
    "projects.title": "Projects",
    "projects.newBtn": "New Project",
    "projects.newShort": "New",
    "projects.allProjects": "Projects",
    "projects.createTitle": "Create New Project",
    "projects.createDesc": "Create a dedicated folder for this project. Every generated model, texture, and image will be saved inside it.",
    "projects.renameTitle": "Rename Project",
    "projects.renameDesc": "Update the display name for this project folder.",
    "projects.nameLabel": "Project Name",
    "projects.namePlaceholder": "e.g. Cyberpunk Sword, Chair Props…",
    "projects.nameRequired": "Please enter a project name.",
    "projects.createConfirm": "Create Project",
    "projects.renameConfirm": "Save Name",
    "projects.cancel": "Cancel",
    "projects.emptyTitle": "No Projects Yet",
    "projects.emptyDesc": "Create a project folder and give it a name before generating any 3D models or images.",
    "projects.createFirst": "Create First Project",
    "projects.deleteConfirm": "Delete project \"{name}\" and ALL files inside its folder? This cannot be undone.",
    "projects.savingTo": "Saving to project:",
    "projects.requiredHint": "Create or select a project folder before generating.",
    "projects.createToGenerate": "Create Project to Generate",
    "projects.assetCount": "{count} assets",
    "projects.assetCountOne": "1 asset",
    "projects.renameAction": "Rename project",
    "projects.deleteAction": "Delete project",

    // Category Settings Panel
    "placeholder.imageGen.desc":
      "The model or function for Image Generator has not been added to the app yet. This is kept as a placeholder.",
    "texture.info":
      "UltraTex GGUF · Match the reference to the front of the mesh. The GLB includes base color, roughness and metallic maps.",
    "engine.notReady.trellis2": "TRELLIS environment is not ready. Complete setup and reopen the app.",
    "engine.notReady.vecshape": "VecShape runtime or weights missing.",
    "vecshape.alpha": "Transparent images use their own alpha channel.",
    "vecshape.memory": "Automatic memory management · One stage on GPU at a time",
    "engine.notReady.pixal3d": "pixal3d_int8_convrot.safetensors or runtime is not ready.",
    "engine.notReady.pixal3d_multiview": "pixal3d_multiview_int8_convrot.safetensors or runtime is not ready.",
    "engine.notReady.direct3d_v3":
      "Direct3D-V3 runtime or weights are not ready. Check Settings → Model Management.",
    "mesh.hint.bgRemovalMissing": "birefnet.safetensors missing",
    "mesh.hint.bgRemovalPhotos": "Enable for photos",
    "mesh.hint.offload": "Reduces VRAM usage",
    "gsplat.budgetHint.custom": "Lower budget = faster generation, slightly lower quality",
    "gsplat.budgetHint.preset": "Select the Custom preset to edit the budget slider",
    "gsplat.hint.tritonOff": "Disabled (Triton unavailable)",
    "refine.infoBanner":
      "Direct3D-V3 (INT8) · Refines a coarse 3D mesh up to 1536 resolution based on the reference image (untextured GLB).",
    "refine.clayBtn.noFile": "Add a Color Image first",
    "refine.clayBtn.ready": "Generate a Grey Clay image from the Color image",
    "refine.clayBtn.soon": "Image Editing AI model coming soon",
    "refine.clayPromptTitle": "View / copy the Grey Clay AI prompt",
    "refine.hint.sharpEdges": "For hard-surface / buildings; off = smooth organic",
    "refine.hint.bgRemovalOpaque": "For opaque photos",
    "refine.hint.cleanCoarse": "Enable if the coarse mesh has holes / shards",
    "refine.hint.smoothNormals": "Smooth normals for refined vertices",
    "gpu.cudaMissing": "⚠️ No CUDA GPU detected. An NVIDIA GPU is required for generation.",
    "generate.missing.coarseMesh": "Select a Coarse Mesh",
    "generate.missing.colorOrClay": "Add a Color or Grey Clay Image",
    "generate.missing.multiView": "Add at least 1 view",
    "generate.missing.image": "Select an image",

    // Legacy SettingsPanel
    "legacy.bgRemovalHint":
      "Background removal is not needed for transparent PNGs; enable it for photos with regular backgrounds.",
    "legacy.surfaceCleanupHint":
      "Surface cleanup reduces irregular surfaces. 1024/1536 geometry requires more memory.",
    "legacy.qualityHeading": "Quality — how the model runs",
    "legacy.gpuRecommended": "💡 Recommended for your GPU ({vram} GB):",
    "legacy.tritonOffSuffix": " — disabled (Triton unavailable)",
    "legacy.missingMultiView": "Select at least 1 view",
    "legacy.missingImage": "Select an image first",
    "legacy.generateBtn": "🚀 Generate 3D Model",

    // DropZones
    "common.remove": "Remove",
    "dropzone.dragHint": "Drag from PC or Asset Library",
    "meshDropzone.unsupported": "Only .glb, .obj, or .ply (mesh) files are supported.",

    // Asset Drop errors
    "dropError.noSourceImage": "This 3D asset has no source image. Drag an image asset instead.",
    "dropError.splatRefineUnsupported":
      "3DGS (.ply) splats cannot be refined directly. Create a .glb first using 'Bake Textured Mesh'.",
    "dropError.notMesh": "This is not a 3D mesh. Drag a GLB mesh asset.",
    "dropError.unsupportedMeshFile": "Only .glb, .obj, or .ply (mesh) files are supported.",

    // Viewers, Viewport, Progress, Save bar
    "viewer.loadingMesh": "Loading GLB mesh…",
    "viewer.loadingSplat": "Loading 3DGS splat…",
    "viewer.splatErrorHint": "You can still save the .ply file to your PC from the Save bar below.",
    "viewport.helpDrag": "You can drag a 3D model or image here from the Asset Library.",
    "viewport.emptyDesc":
      "Create a new 3D model using Category Settings on the left, or select a cached asset from the Asset Library on the right.",
    "viewport.progressLine": "{pct}% — Preparing 3D asset",
    "viewport.errorTitle": "An error occurred",
    "viewport.errorClose": "Close",
    "progress.preparingModel": "{pct}% — Preparing 3D model",
    "saveBar.emptyDesc":
      "Generate a 3D model or image, or select one from the Asset Library to save it to your PC.",
  },
  si: {
    // App stages & errors
    "stage.queued": "Queue එකේ…",
    "stage.preprocessing": "Image සූදානම් කරමින්…",
    "stage.sampling": "3D diffusion sampling එක දුවනවා…",
    "stage.imageSampling": "Image එක සාදමින්…",
    "stage.imageDecoding": "Image එක decode කරමින්…",
    "stage.decoding": "Gaussians decode කරමින්…",
    "stage.texturing": "Textures නිර්මාණය කරමින්…",
    "stage.exporting": "UV textures bake කර GLB සකස් කරමින්…",
    "stage.done": "සූදානම්!",
    "stage.direct3dDecoding": "High-detail mesh extract කරමින්…",
    "stage.direct3dExporting": "Refined mesh optimize කර GLB සකස් කරමින්…",
    "stage.meshDecoding": "3D mesh decode කරමින්…",
    "stage.processing": "සකස් වෙමින්…",
    "error.backendConnect": "Backend එකට සම්බන්ධ විය නොහැක",
    "clay.comingSoonNotice":
      "Image Generation / Editing AI model එක තවම app එකට එකතු කර නොමැත (Coming Soon). ඉදිරියේදී AI model එක සම්බන්ධ කළ පසු Color image එකෙන් Grey Clay image එක ස්වයංක්‍රීයව සෑදෙනු ඇත. දැනට පහත prompt එක copy කර බාහිර AI tool එකකින් Grey Clay image එක සාදා මෙහි upload කළ හැක.",

    // Settings Modal
    "settings.title": "⚡ Budget3D Studio — Settings",
    "settings.close": "Close",
    "settings.tab.general": "General",
    "settings.tab.models": "Model Management",
    "settings.language.label": "Language (භාෂාව)",
    "settings.language.hint": "ඇප් එකේ භාෂාව තෝරන්න",
    "settings.models.desc": "ඇප් එකේ භාවිතා වන AI models මෙතැනින් download / install හෝ uninstall කළ හැක.",
    "settings.models.uninstallBlocked":
      "Generation job එකක් දැනට ක්‍රියාත්මක වන බැවින් uninstall කිරීම තාවකාලිකව අවහිර කර ඇත.",

    // Asset Library
    "assets.dragHint": "මෙම project එකේ assets මෙහි පෙන්වයි. View කිරීමට click කරන්න, නැතහොත් generator step එකට drag කරන්න.",
    "assets.emptyFilter": "මෙම filter එකට assets නොමැත.",
    "assets.emptyProject": "මෙම project folder එක හිස්ය. Model/image එකක් generate කරන්න හෝ asset එකක් upload කරන්න.",
    "assets.noSelectionDesc": "Properties බැලීමට Assets tab එකෙන් item එකක් select කරන්න.",

    // Projects
    "projects.title": "Projects",
    "projects.newBtn": "New Project",
    "projects.newShort": "New",
    "projects.allProjects": "Projects",
    "projects.createTitle": "අලුත් Project එකක් සාදන්න",
    "projects.createDesc": "මෙම project එක සඳහා වෙනම folder එකක් සෑදේ. Generate කරන සියලුම models, textures සහ images එම folder එක තුළ save වේ.",
    "projects.renameTitle": "Project නම වෙනස් කරන්න",
    "projects.renameDesc": "මෙම project folder එකේ නම update කරන්න.",
    "projects.nameLabel": "Project නම",
    "projects.namePlaceholder": "උදා: Cyberpunk Sword, Chair Props…",
    "projects.nameRequired": "කරුණාකර project නමක් ඇතුළත් කරන්න.",
    "projects.createConfirm": "Project එක සාදන්න",
    "projects.renameConfirm": "නම Save කරන්න",
    "projects.cancel": "Cancel",
    "projects.emptyTitle": "තවම Projects නොමැත",
    "projects.emptyDesc": "ඕනෑම 3D model හෝ image generation එකක් කිරීමට පෙර නමක් දී project folder එකක් සාදාගන්න.",
    "projects.createFirst": "පළමු Project එක සාදන්න",
    "projects.deleteConfirm": "\"{name}\" project එක සහ එම folder එක තුළ ඇති සියලුම files delete කරන්නද? මෙය නැවත ලබාගත නොහැක.",
    "projects.savingTo": "Save වන project එක:",
    "projects.requiredHint": "Generation කිරීමට පෙර project folder එකක් සාදන්න හෝ තෝරන්න.",
    "projects.createToGenerate": "Project එකක් සාදා Generate කරන්න",
    "projects.assetCount": "assets {count}",
    "projects.assetCountOne": "asset 1",
    "projects.renameAction": "Project නම වෙනස් කරන්න",
    "projects.deleteAction": "Project එක delete කරන්න",

    // Category Settings Panel
    "placeholder.imageGen.desc":
      "Image generator සඳහා අදාළ model හෝ function තවම app එකට එකතු කර නොමැත. මෙය placeholder එකක් ලෙස තබා ඇත.",
    "texture.info":
      "UltraTex GGUF · Mesh එකේ ඉදිරිපසට ගැළපෙන රූපයක් තෝරන්න. GLB එකට base color, roughness සහ metallic maps ඇතුළත් වේ.",
    "engine.notReady.trellis2": "TRELLIS environment සූදානම් නැහැ. Setup අවසන් කර app එක නැවත විවෘත කරන්න.",
    "engine.notReady.vecshape": "VecShape runtime හෝ weights සූදානම් නැහැ.",
    "vecshape.alpha": "විනිවිද පෙනෙන රූප සඳහා තිබෙන alpha channel එක භාවිත කරයි.",
    "vecshape.memory": "GPU මත එකවර එක් අදියරක් පමණක් ධාවනය වේ.",
    "engine.notReady.pixal3d": "pixal3d_int8_convrot.safetensors හෝ runtime සූදානම් නැහැ.",
    "engine.notReady.pixal3d_multiview": "pixal3d_multiview_int8_convrot.safetensors හෝ runtime සූදානම් නැහැ.",
    "engine.notReady.direct3d_v3":
      "Direct3D-V3 runtime හෝ weights සූදානම් නැත. Settings → Model Management පරීක්ෂා කරන්න.",
    "mesh.hint.bgRemovalMissing": "birefnet.safetensors නැත",
    "mesh.hint.bgRemovalPhotos": "Photos සඳහා on කරන්න",
    "mesh.hint.offload": "VRAM අඩු කරයි",
    "gsplat.budgetHint.custom": "අඩු budget = වේගය වැඩියි, ගුණාත්මකභාවය ටිකක් අඩුයි",
    "gsplat.budgetHint.preset": "Custom preset තෝරා budget slider එක edit කරන්න",
    "gsplat.hint.tritonOff": "Triton නැති නිසා off",
    "refine.infoBanner":
      "Direct3D-V3 (INT8) · Coarse 3D mesh එක reference image එකට අනුව up to 1536 resolution දක්වා geometry refine කරයි (untextured GLB).",
    "refine.clayBtn.noFile": "පළමුව Color Image එකක් දමන්න",
    "refine.clayBtn.ready": "Color image එකෙන් Grey Clay image එක සාදන්න",
    "refine.clayBtn.soon": "Image Editing AI model එක ඉදිරියේදී එකතු වේ",
    "refine.clayPromptTitle": "Grey Clay AI Prompt එක බලන්න / copy කරන්න",
    "refine.hint.sharpEdges": "Hard-surface / buildings සඳහා; off = smooth organic",
    "refine.hint.bgRemovalOpaque": "Opaque photos සඳහා",
    "refine.hint.cleanCoarse": "Coarse mesh හි holes / shards ඇත්නම් on කරන්න",
    "refine.hint.smoothNormals": "Refined vertices සඳහා smooth normals",
    "gpu.cudaMissing": "⚠️ CUDA GPU එක detect වූයේ නැත. Generation සඳහා NVIDIA GPU එකක් අවශ්‍යයි.",
    "generate.missing.coarseMesh": "Coarse Mesh එකක් තෝරන්න",
    "generate.missing.colorOrClay": "Color හෝ Grey Clay Image එකක් දමන්න",
    "generate.missing.multiView": "අවම view 1ක් දමන්න",
    "generate.missing.image": "Image එකක් තෝරන්න",

    // Legacy SettingsPanel
    "legacy.bgRemovalHint":
      "Transparent PNG නම් Background removal අවශ්‍ය නැත; සාමාන්‍ය background ඇති photos සඳහා එය on කරන්න.",
    "legacy.surfaceCleanupHint":
      "Surface cleanup අක්‍රමවත් මතුපිට අඩු කරයි. 1024/1536 geometry සඳහා වැඩි memory අවශ්‍ය වේ.",
    "legacy.qualityHeading": "Quality — model එක වැඩ කරන විදිහ",
    "legacy.gpuRecommended": "💡 ඔබේ GPU ({vram} GB) එක අනුව recommended:",
    "legacy.tritonOffSuffix": " — Triton නැති නිසා off",
    "legacy.missingMultiView": "අවම වශයෙන් view 1ක්වත් තෝරන්න",
    "legacy.missingImage": "පළමුව image එකක් තෝරන්න",
    "legacy.generateBtn": "🚀 3D Model එක හදන්න",

    // DropZones
    "common.remove": "ඉවත් කරන්න",
    "dropzone.dragHint": "PC එකෙන් හෝ Asset Library එකෙන් drag කරන්න",
    "meshDropzone.unsupported": "සහාය දක්වන්නේ .glb, .obj, හෝ .ply (mesh) files පමණි.",

    // Asset Drop errors
    "dropError.noSourceImage": "මෙම 3D asset එකට source image එකක් නොමැත. Image asset එකක් drag කරන්න.",
    "dropError.splatRefineUnsupported":
      "3DGS (.ply) splats කෙලින්ම refine කළ නොහැක. පළමුව 'Bake Textured Mesh' මගින් .glb එකක් සාදන්න.",
    "dropError.notMesh": "මෙය 3D mesh එකක් නොවේ. GLB mesh asset එකක් drag කරන්න.",
    "dropError.unsupportedMeshFile": "සහාය දක්වන්නේ .glb, .obj, හෝ .ply (mesh) files පමණි.",

    // Viewers, Viewport, Progress, Save bar
    "viewer.loadingMesh": "GLB Mesh load වෙමින්…",
    "viewer.loadingSplat": "3DGS Splat load වෙමින්…",
    "viewer.splatErrorHint": "පහළ Save bar එකෙන් .ply file එක PC එකට save කරන්න පුළුවන්.",
    "viewport.helpDrag": "Asset Library එකෙන් 3D model හෝ Image මෙතනට drag කළ හැක.",
    "viewport.emptyDesc":
      "වම්පස Category Settings මගින් අලුත් 3D model එකක් හදන්න, නැතහොත් දකුණුපස Asset Library එකෙන් cached asset එකක් තෝරන්න.",
    "viewport.progressLine": "{pct}% — 3D asset එක සකස් වෙමින් පවතී",
    "viewport.errorTitle": "දෝෂයක් සිදු විය",
    "viewport.errorClose": "හරි / Close",
    "progress.preparingModel": "{pct}% — 3D model එක සකස් වෙමින් පවතී",
    "saveBar.emptyDesc":
      "3D model එකක් හෝ image එකක් නිර්මාණය කර හෝ Asset Library එකෙන් තෝරා මෙතනින් PC එකට save කරන්න.",
  },
};

function loadInitialLanguage() {
  try {
    const saved = localStorage.getItem(LANGUAGE_STORAGE_KEY);
    if (saved && TRANSLATIONS[saved]) return saved;
  } catch {
    /* ignore storage errors */
  }
  return "en";
}

export function translate(lang, key, vars) {
  const dict = TRANSLATIONS[lang] || TRANSLATIONS.en;
  let template = dict[key] ?? TRANSLATIONS.en[key] ?? key;
  if (vars) {
    for (const [k, v] of Object.entries(vars)) {
      template = template.replaceAll(`{${k}}`, String(v));
    }
  }
  return template;
}

const LanguageContext = createContext({
  lang: "en",
  setLang: () => {},
  t: (key, vars) => translate("en", key, vars),
});

export function LanguageProvider({ children }) {
  const [lang, setLangState] = useState(loadInitialLanguage);

  const setLang = useCallback((nextLang) => {
    const normalized = TRANSLATIONS[nextLang] ? nextLang : "en";
    setLangState(normalized);
    try {
      localStorage.setItem(LANGUAGE_STORAGE_KEY, normalized);
    } catch {
      /* ignore storage errors */
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const t = useCallback((key, vars) => translate(lang, key, vars), [lang]);

  return (
    <LanguageContext.Provider value={{ lang, setLang, t }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  return useContext(LanguageContext);
}

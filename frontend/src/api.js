export const API = window.budget3d?.apiUrl || "http://127.0.0.1:8642";

export function assetUrl(pathOrUrl) {
  if (!pathOrUrl) return "";
  if (/^https?:\/\//i.test(pathOrUrl) || pathOrUrl.startsWith("blob:") || pathOrUrl.startsWith("data:")) {
    return pathOrUrl;
  }
  return `${API}${pathOrUrl.startsWith("/") ? "" : "/"}${pathOrUrl}`;
}

export async function listProjects() {
  const r = await fetch(`${API}/api/projects`);
  if (!r.ok) throw new Error("Failed to load projects");
  const data = await r.json();
  return data.projects || [];
}

export async function createProject(name) {
  const r = await fetch(`${API}/api/projects`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Failed to create project");
  }
  const data = await r.json();
  return data.project;
}

export async function renameProject(projectId, name) {
  const r = await fetch(`${API}/api/projects/${encodeURIComponent(projectId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Failed to rename project");
  }
  const data = await r.json();
  return data.project;
}

export async function deleteProject(projectId) {
  const r = await fetch(`${API}/api/projects/${encodeURIComponent(projectId)}`, {
    method: "DELETE",
  });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Failed to delete project");
  }
  return r.json();
}

export async function listAssets(projectId = null) {
  const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
  const r = await fetch(`${API}/api/assets${query}`);
  if (!r.ok) throw new Error("Failed to load cached assets");
  const data = await r.json();
  return data.assets || [];
}

export async function uploadAsset(file, projectId = null) {
  const form = new FormData();
  form.append("file", file);
  if (projectId) form.append("project_id", projectId);
  const r = await fetch(`${API}/api/assets/upload`, { method: "POST", body: form });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Asset upload failed");
  }
  const data = await r.json();
  return data.asset;
}

export async function deleteAsset(scope, filename, projectId = null) {
  const url = projectId
    ? `${API}/api/projects/${encodeURIComponent(projectId)}/assets/${encodeURIComponent(scope)}/${encodeURIComponent(filename)}`
    : `${API}/api/assets/${encodeURIComponent(scope)}/${encodeURIComponent(filename)}`;
  const r = await fetch(url, {
    method: "DELETE",
  });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Delete failed");
  }
  return r.json();
}

export async function uploadAssetThumbnail(scope, filename, blob, projectId = null) {
  const form = new FormData();
  form.append("file", blob, "preview.png");
  const url = projectId
    ? `${API}/api/projects/${encodeURIComponent(projectId)}/assets/${encodeURIComponent(scope)}/${encodeURIComponent(filename)}/thumbnail`
    : `${API}/api/assets/${encodeURIComponent(scope)}/${encodeURIComponent(filename)}/thumbnail`;
  const r = await fetch(url, { method: "POST", body: form });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Thumbnail upload failed");
  }
  return r.json();
}

export async function fetchAssetAsFile(url, fallbackName = "asset.png", fallbackType = "image/png") {
  const r = await fetch(assetUrl(url));
  if (!r.ok) throw new Error("Failed to read cached asset");
  const blob = await r.blob();
  const type = blob.type && blob.type !== "application/octet-stream" ? blob.type : fallbackType;
  return new File([blob], fallbackName, { type });
}

export async function getHealth() {
  const r = await fetch(`${API}/api/health`);
  return r.json();
}

export async function getGpu() {
  const r = await fetch(`${API}/api/gpu`);
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(e.error || "GPU API error");
  }
  return r.json();
}

export async function startGenerate(input, params, projectId = null) {
  const form = new FormData();
  if (projectId) form.append("project_id", projectId);
  if (params.engine === "pixal3d_multiview") {
    for (const view of ["front", "left", "back", "right"]) {
      if (input?.[view]) form.append(view, input[view]);
    }
  } else {
    form.append("image", input);
  }
  form.append("quality", params.quality);
  form.append("budget", params.budget);
  form.append("mode", params.mode);
  form.append("fast", params.fast);
  if (params.engine === "vecshape") {
    for (const key of ["engine", "latents", "steps", "guidance", "remove_bg", "simplify"]) {
      form.append(key, params[key]);
    }
    if (params.simplify) form.append("target_faces", params.target_faces);
  } else {
    for (const key of ["engine", "resolution", "texture_size", "offload", "steps", "target_faces", "remove_bg", "smooth_normals", "clean_surface"]) {
      if (params[key] !== undefined) form.append(key, params[key]);
    }
    if (params.engine !== "trellis2" && params.fov != null && params.fov !== "") {
      form.append("fov", params.fov);
    }
  }
  if (params.seed !== null && params.seed !== undefined && params.seed !== "") {
    form.append("seed", params.seed);
  }
  const r = await fetch(`${API}/api/generate`, { method: "POST", body: form });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Generate failed");
  }
  return r.json();
}

export async function startTexture(mesh, image, settings, projectId = null) {
  const form = new FormData();
  if (projectId) form.append("project_id", projectId);
  form.append("mesh", mesh);
  form.append("image", image);
  for (const [key, value] of Object.entries(settings)) {
    if (value !== "") form.append(key, value);
  }
  const response = await fetch(API + "/api/textures/generate", { method: "POST", body: form });
  const result = await response.json();
  if (!response.ok) throw new Error(Array.isArray(result.detail) ? result.detail[0].msg : result.detail);
  return result;
}

export async function startRefine(meshFile, colorImageFile, clayImageFile, params, projectId = null) {
  const form = new FormData();
  if (projectId) form.append("project_id", projectId);
  form.append("mesh", meshFile);
  if (colorImageFile) form.append("color_image", colorImageFile);
  if (clayImageFile) form.append("clay_image", clayImageFile);
  for (const key of [
    "resolution",
    "stage_mode",
    "steps",
    "guidance",
    "guidance_mode",
    "accel_mode",
    "max_tokens",
    "target_faces",
    "sharp_edges",
    "clean_coarse",
    "smooth_normals",
    "remove_bg",
  ]) {
    if (params[key] !== undefined && params[key] !== null) {
      form.append(key, params[key]);
    }
  }
  if (params.seed !== null && params.seed !== undefined && params.seed !== "") {
    form.append("seed", params.seed);
  }
  const r = await fetch(`${API}/api/refine`, { method: "POST", body: form });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Mesh refinement failed");
  }
  return r.json();
}

export async function startImageGenerate(prompt, width, height, magicPrompt, projectId = null) {
  const form = new FormData();
  if (projectId) form.append("project_id", projectId);
  form.append("prompt", prompt);
  form.append("width", width);
  form.append("height", height);
  form.append("magic_prompt", magicPrompt);
  const response = await fetch(`${API}/api/images/generate`, { method: "POST", body: form });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "Image generation failed");
  }
  return response.json();
}

export async function startGreyClay(colorImageFile, prompt, magicPrompt, projectId = null) {
  const form = new FormData();
  form.append("image", colorImageFile);
  if (prompt) form.append("prompt", prompt);
  form.append("magic_prompt", Boolean(magicPrompt));
  if (projectId) form.append("project_id", projectId);
  const r = await fetch(`${API}/api/refine/generate-clay/start`, { method: "POST", body: form });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Grey Clay generation failed");
  }
  return r.json();
}

export async function greyClayResult(jobId) {
  const r = await fetch(`${API}/api/refine/generate-clay/${encodeURIComponent(jobId)}/result`);
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Failed to load Grey Clay result");
  }
  return r.blob();
}

export async function generateGreyClay(colorImageFile, prompt, magicPrompt, projectId = null) {
  const form = new FormData();
  form.append("image", colorImageFile);
  if (prompt) form.append("prompt", prompt);
  form.append("magic_prompt", Boolean(magicPrompt));
  if (projectId) form.append("project_id", projectId);
  const r = await fetch(`${API}/api/refine/generate-clay`, { method: "POST", body: form });
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new Error(typeof e.detail === "string" ? e.detail : "Grey Clay generation failed");
  }
  return r.blob();
}

export async function jobStatus(jobId) {
  const r = await fetch(`${API}/api/jobs/${jobId}`);
  if (!r.ok) throw new Error("Job lookup failed");
  return r.json();
}

export function resultUrl(jobId, ext = "ply") {
  return `${API}/api/results/${jobId}.${ext}`;
}

export async function cancelJob(jobId) {
  await fetch(`${API}/api/jobs/${jobId}`, { method: "DELETE" });
}

async function exportRequest(path, options) {
  const r = await fetch(`${API}/api/exports${path}`, options);
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "Mesh export request failed");
  }
  return r.json();
}

export function startMeshExport(jobId, settings) {
  return exportRequest("", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ job_id: jobId, ...settings }),
  });
}

export const meshExportStatus = (id) => exportRequest(`/${id}`);
export const cancelMeshExport = (id) => exportRequest(`/${id}`, { method: "DELETE" });
export const meshDownloadUrl = (id) => `${API}/api/exports/${id}/download`;

async function modelRequest(path, options) {
  const r = await fetch(`${API}/api/models${path}`, options);
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "Model management request failed");
  }
  return r.json();
}

export async function listModels() {
  const data = await modelRequest("");
  return data.models || [];
}

export const installModel = (modelId, repair = false) =>
  modelRequest(`/${encodeURIComponent(modelId)}/install?repair=${repair}`, { method: "POST" });

export const pauseModelInstall = (id) =>
  modelRequest(`/${encodeURIComponent(id)}/pause`, { method: "POST" });

export const cancelModelInstall = (modelId) =>
  modelRequest(`/${encodeURIComponent(modelId)}/cancel`, { method: "POST" });

export const uninstallModel = (modelId) =>
  modelRequest(`/${encodeURIComponent(modelId)}`, { method: "DELETE" });

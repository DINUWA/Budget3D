const path = require("node:path");
const fs = require("node:fs");

module.exports = function dataDirectory(runtime, env) {
  if (env.BUDGET3D_DATA_DIR) return path.resolve(env.BUDGET3D_DATA_DIR);
  // Preserve the Phase 1 layout when an existing installation has user data.
  const legacy = [
    "third_party/Budget3D/weights", "third_party/ComfyUI/models",
    "third_party/ComfyUI-Direct3D-V3/models", "outputs", "uploads", "hub"
  ];
  if (!env.LOCALAPPDATA || legacy.some(dir => fs.existsSync(path.join(runtime, dir)))) {
    return "";
  }
  return path.join(env.LOCALAPPDATA, "Budget3D Studio", "Data");
};

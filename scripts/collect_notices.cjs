// Build an index from the verified base manifest and preserve frontend license text.
const fs = require("node:fs");
const path = require("node:path");
const [manifest, target] = process.argv.slice(2);
const frontend = path.resolve(__dirname, "../frontend");
const read = file => fs.readFileSync(file, "utf8");
const packages = JSON.parse(read(path.join(frontend, "package-lock.json"))).packages;
const names = fs.readFileSync(manifest, "utf16le").replace(/^\uFEFF/, "")
  .split(/\r?\n/).filter(Boolean).map(name => name.replaceAll("\\", "/"));
const inventory = names.filter(name => /\/[^/]+\.dist-info\/METADATA$/i.test(name));
const licenses = names.filter(name => /(^|\/)(licen[cs]es?|notice|copying|copyright)([-_.\/]|$)/i.test(name));
for (const required of ["LICENSE", "LICENSES.chromium.html",
    ...["Budget3D", "Budget3D/third_party/idol-sdk", "ComfyUI", "ComfyUI-Direct3D-V3"]
      .map(name => "resources/studio/third_party/" + name + "/LICENSE")]) {
  if (!licenses.includes(required)) throw Error("Missing required license " + required);
}
if (!inventory.length) throw Error("Missing Python distribution metadata");
const notices = [];
for (const [dir, pkg] of Object.entries(packages)) {
  if (!dir || pkg.dev) continue;
  const root = path.join(frontend, dir);
  const local = JSON.parse(read(path.join(root, "package.json")));
  if (local.version !== pkg.version) throw Error("Dependency version mismatch " + dir);
  const text = read(path.join(root, "LICENSE")).trim();
  if (!text) throw Error("Empty license " + dir);
  notices.push([local.name + " " + local.version, text].join("\n\n"));
}
fs.mkdirSync(target, {recursive: true});
fs.writeFileSync(path.join(target, "Frontend-Licenses.txt"), notices.join("\n\n--------\n\n") + "\n");
fs.writeFileSync(path.join(target, "Runtime-Index.json"), JSON.stringify({
  description: "Relative paths in the base runtime. Optional downloads are separate.",
  pythonMetadata: inventory, notices: licenses
}, null, 2) + "\n");
console.log(notices.length, "frontend licenses,", inventory.length, "Python metadata files,", licenses.length, "notice paths");

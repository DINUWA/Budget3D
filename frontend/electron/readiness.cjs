const http = require("node:http");

// Wait for this launch's API, even when a previous Studio instance owns the port.
function waitForBackend(api, child, instance, timeoutMs = 180000, retryMs = 250) {
  if (!child || child.exitCode !== null || child.killed) return Promise.resolve(false);
  return new Promise((resolve) => {
    let request, retry, finished = false;
    const failed = () => finish(false);
    const deadline = setTimeout(failed, timeoutMs);
    function finish(ready) {
      if (finished) return;
      finished = true;
      clearTimeout(deadline);
      clearTimeout(retry);
      child.off("exit", failed);
      child.off("error", failed);
      request?.destroy();
      resolve(ready);
    }
    function poll() {
      if (finished) return;
      const req = http.get(api + "/api/ready", { agent: false }, (res) => {
        res.resume();
        if (res.statusCode === 204 && res.headers["x-budget3d-instance"] === instance) {
          finish(true);
        } else {
          again();
        }
      });
      request = req;
      function again() {
        if (finished || request !== req) return;
        request = null;
        req.destroy();
        retry = setTimeout(poll, retryMs);
      }
      req.setTimeout(3000, again);
      req.on("error", again);
    }
    child.once("exit", failed);
    child.once("error", failed);
    poll();
  });
}

module.exports = { waitForBackend };

const test = require("node:test");
const assert = require("node:assert/strict");
const http = require("node:http");
const { EventEmitter } = require("node:events");
const { waitForBackend } = require("../electron/readiness.cjs");

async function fixture(t, handler) {
  const child = Object.assign(new EventEmitter(), { exitCode: null });
  const server = http.createServer(handler);
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  t.after(() => {
    server.closeAllConnections();
    server.close();
    assert.equal(child.listenerCount("exit"), 0);
    assert.equal(child.listenerCount("error"), 0);
  });
  return { url: "http://127.0.0.1:" + server.address().port, child };
}

test("only the current backend can open the desktop", async t => {
  let polls = 0;
  const { url, child } = await fixture(t, (req, res) => {
    assert.equal(req.url, "/api/ready");
    polls++;
    res.writeHead(204, { "X-Budget3D-Instance": polls === 1 ? "old" : "new" });
    res.end();
  });
  assert.equal(await waitForBackend(url, child, "new", 2000, 5), true);
  assert.equal(polls, 2);
});

test("exit interrupts a hanging response", async t => {
  const { url, child } = await fixture(t, () => child.emit("exit", 1));
  assert.equal(await waitForBackend(url, child, "test", 1000), false);
});

test("deadline bounds a stalled request", async t => {
  const { url, child } = await fixture(t, () => {});
  assert.equal(await waitForBackend(url, child, "test", 100), false);
  assert.equal(await waitForBackend(url, null, "test"), false);
});

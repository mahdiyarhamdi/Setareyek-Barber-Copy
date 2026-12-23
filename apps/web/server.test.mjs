import { test } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import { once } from "node:events";
import { createWeb } from "./server.mjs";

async function listen(t, server) {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => server.close());
  return "http://127.0.0.1:" + server.address().port;
}

test("standard web serves all artwork and a login form, without the studio adapter", async (t) => {
  const url = await listen(t, createWeb());
  const html = await (await fetch(url)).text();
  assert.match(html, /dir="rtl"/);
  assert.doesNotMatch(html, /data-studio/);
  for (const file of [
    "app.js",
    "style.css",
    "vazirmatn.woff2",
    "chair.jpg",
    "salon.jpg",
    "craft.jpg",
    "tools.jpg",
    "api/healthz",
  ]) {
    const response = await fetch(url + "/" + file);
    assert.equal(response.status, 200, file);
    await response.arrayBuffer();
  }
  for (const path of [
    "/demo/queue",
    "/demo/sina",
    "/server.mjs",
    "/package.json",
  ]) {
    assert.equal((await fetch(url + path)).status, 404);
  }
});
test("forwards booking payloads, query strings, bearer and API status", async (t) => {
  const origin = await listen(
    t,
    http.createServer(async (req, res) => {
      let data = "";
      for await (const part of req) data += part;
      res.writeHead(409, { "Content-Type": "application/json" });
      res.end(
        JSON.stringify([
          req.url,
          req.method,
          req.headers.authorization,
          JSON.parse(data),
        ]),
      );
    }),
  );
  const url = await listen(t, createWeb({ origin }));
  const path = "/api/v1/bookings?test=1";
  const payload = { slot_start_at: "2026-12-26T07:00:00Z" };
  const res = await fetch(url + path, {
    method: "POST",
    headers: {
      Authorization: "Bearer sample",
      "content-type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  assert.equal(res.status, 409);
  assert.deepEqual(await res.json(), [path, "POST", "Bearer sample", payload]);
});
test("studio is explicitly enabled on loopback", async (t) => {
  const url = await listen(t, createWeb({ studio: true }));
  assert.match(await (await fetch(url)).text(), /<html data-studio /);
});

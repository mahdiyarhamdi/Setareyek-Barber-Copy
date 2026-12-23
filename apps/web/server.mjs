import http from "node:http";
import https from "node:https";
import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";

const assets = new Map([
  ["/", ["public/index.html", "text/html; charset=utf-8"]],
  ["/app.js", ["public/app.js", "text/javascript; charset=utf-8"]],
  ["/style.css", ["public/style.css", "text/css; charset=utf-8"]],
  [
    "/vazirmatn.woff2",
    [
      "node_modules/@fontsource-variable/vazirmatn/files/vazirmatn-arabic-wght-normal.woff2",
      "font/woff2",
    ],
  ],
  ...["salon", "chair", "tools", "craft"].map((n) => [
    "/" + n + ".jpg",
    ["public/" + n + ".jpg", "image/jpeg"],
  ]),
]);

function proxy(req, res, origin, path) {
  const headers = { accept: "application/json" };
  for (const name of ["authorization", "content-type", "x-studio"]) {
    if (req.headers[name]) headers[name] = req.headers[name];
  }
  const client = origin.protocol === "https:" ? https : http;
  const upstream = client.request(
    origin,
    { method: req.method, path, headers },
    (r) => {
      res.writeHead(r.statusCode, {
        "content-type": r.headers["content-type"] || "application/json",
        "cache-control": "no-store",
      });
      r.on("error", () => res.destroy());
      r.pipe(res);
    },
  );
  upstream.setTimeout(30000, () => upstream.destroy());
  upstream.on("error", () => {
    if (res.headersSent) return res.destroy();
    res.writeHead(502, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ detail: "ارتباط با سرویس نوبت‌دهی برقرار نشد." }));
  });
  req.pipe(upstream);
}

export function createWeb({
  origin = "http://127.0.0.1:9510",
  studio = false,
} = {}) {
  const backend = new URL(studio ? "http://127.0.0.1:3148" : origin);
  if (
    !["http:", "https:"].includes(backend.protocol) ||
    backend.username ||
    backend.password ||
    backend.pathname !== "/"
  )
    throw Error("Use an HTTP(S) API origin without a path or credentials");
  return http.createServer(async (req, res) => {
    res.setHeader("X-Content-Type-Options", "nosniff");
    res.setHeader("X-Frame-Options", "DENY");
    res.setHeader("Referrer-Policy", "no-referrer");
    if (studio && req.headers.host?.split(":")[0] !== "127.0.0.1") {
      res.writeHead(403).end();
      return;
    }
    const route = req.url.split("?")[0];
    if (route === "/api/healthz") {
      res
        .writeHead(200, { "Content-Type": "application/json" })
        .end('{"ok":true}');
      return;
    }
    if (
      route.startsWith("/api/v1/") ||
      (studio && /^\/demo\/(sina|amir|mahan|niloofar|queue)$/.test(route))
    ) {
      return proxy(req, res, backend, req.url);
    }
    const asset = assets.get(route);
    if (!asset || !["GET", "HEAD"].includes(req.method)) {
      res.writeHead(404).end();
      return;
    }
    try {
      const [file, mime] = asset;
      let data = await readFile(new URL(file, import.meta.url));
      if (studio && route === "/")
        data = data.toString().replace("<html ", "<html data-studio ");
      res
        .writeHead(200, { "Content-Type": mime, "Cache-Control": "no-cache" })
        .end(data);
    } catch {
      res.writeHead(500).end();
    }
  });
}
if (
  process.argv[1] &&
  pathToFileURL(process.argv[1]).href === import.meta.url
) {
  const studio = process.argv.includes("--studio");
  const host = studio ? "127.0.0.1" : process.env.HOST || "127.0.0.1";
  const port = Number(process.env.PORT || 3000);
  createWeb({ origin: process.env.BARBER_API_ORIGIN, studio }).listen(
    port,
    host,
    () => {
      console.log(`Setareyek • http://${host}:${port}`);
    },
  );
}

// Interface build. The port is set by FPGASIM_WEB_PORT (end-to-end tests take a free one), otherwise 5173:
// this address is allowed in the build server CORS (spec section 8.6).
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

const port = Number(process.env.FPGASIM_WEB_PORT ?? 5173);

// The build server address in public/_headers (decision 173). The default matches web/src/build/client.ts.
const BUILD_URL_MARK = "__BUILD_URL__";
const buildUrl = (process.env.VITE_BUILD_URL ?? "http://localhost:8080").replace(/\/+$/, "");
// The sites that may call check_design (decision 221): FPGASIM_LAB_CALLERS of the site settings.
const LAB_CALLERS_MARK = "__LAB_CALLERS__";
const labCallers = process.env.VITE_LAB_CALLERS ?? "";
// A malformed origin fails the build: in the bridge it would stop every shared action, the examples too.
for (const origin of labCallers
  .split(",")
  .map((o) => o.trim())
  .filter(Boolean)) {
  if (!URL.canParse(origin) || new URL(origin).origin !== origin.replace(/\/+$/, "")) {
    throw new Error(`FPGASIM_LAB_CALLERS: "${origin}" is not an exact origin such as https://site.example`);
  }
}

// Headers from public/_headers for vite preview: the end-to-end test setup serves the interface with the same
// headers as Cloudflare Pages. A block applies to its path ("/x/*" is a prefix, "/*" every path), blocks apply in
// order, and "! Name" removes a header an earlier block set. The build server address in the policy is the setup
// address from FPGASIM_SERVER. Two blocks of one path are refused: Pages joins their values of one header with a
// comma, so a detach and its new value in two blocks keep the first policy too (decision 236). A path under /bridge/
// that is no file gets bridge/404.html with 404, as Pages serves it, and never the application.
function previewHeaders(): Plugin {
  return {
    name: "fpgasim-preview-headers",
    configurePreviewServer(server) {
      const blocks: { path: string; headers: [string, string | null][] }[] = [];
      for (const line of readFileSync(new URL("public/_headers", import.meta.url), "utf8").split("\n")) {
        if (line.startsWith("#") || line.trim() === "") continue;
        if (!/^\s/.test(line)) {
          if (blocks.some((b) => b.path === line.trim())) {
            throw new Error(`public/_headers: a second block of ${line.trim()}; put its headers in the first one`);
          }
          blocks.push({ path: line.trim(), headers: [] });
          continue;
        }
        const block = blocks.at(-1);
        const text = line.trim();
        if (!block) continue;
        if (text.startsWith("!")) {
          block.headers.push([text.slice(1).trim(), null]);
          continue;
        }
        const colon = text.indexOf(":");
        if (colon < 0) continue;
        const value = text.slice(colon + 1).trim();
        block.headers.push([
          text.slice(0, colon).trim(),
          value.replace(BUILD_URL_MARK, (process.env.FPGASIM_SERVER ?? buildUrl).replace(/\/+$/, "")),
        ]);
      }
      const matches = (pattern: string, path: string): boolean =>
        pattern.endsWith("/*") ? path.startsWith(pattern.slice(0, -1)) : path === pattern;
      const outDir = server.config.build.outDir.startsWith("/")
        ? server.config.build.outDir
        : `${server.config.root}/${server.config.build.outDir}`;
      server.middlewares.use((request, response, next) => {
        const path = (request.url ?? "/").split("?")[0] ?? "/";
        for (const block of blocks.filter((b) => matches(b.path, path))) {
          for (const [name, value] of block.headers) {
            if (value === null) response.removeHeader(name);
            else response.setHeader(name, value);
          }
        }
        const file = `${outDir}${decodeURIComponent(path)}`;
        if (path.startsWith("/bridge/") && !(existsSync(file) || existsSync(`${file}.html`))) {
          response.statusCode = 404;
          response.setHeader("Content-Type", "text/html; charset=utf-8");
          response.end(readFileSync(`${outDir}/bridge/404.html`));
          return;
        }
        next();
      });
    },
  };
}

// The agent lab's files at the site root (decision 219): the network, manifest and actions of agentic/site/ and the
// runtime of the vendored skill (decision 215). The manifest gets the build server address in place of the mark.
// The dev server serves them from the repository, the build copies them into the output.
const LAB_SOURCES: [string, URL][] = [
  ["/", new URL("../agentic/site/", import.meta.url)],
  ["/runtime/", new URL("../third_party/agentic-web/runtime/", import.meta.url)],
];
const LAB_TYPES: Record<string, string> = {
  js: "text/javascript; charset=utf-8",
  mjs: "text/javascript; charset=utf-8",
  json: "application/json; charset=utf-8",
  html: "text/html; charset=utf-8",
};

function labFiles(): Map<string, string> {
  const files = new Map<string, string>();
  for (const [prefix, folder] of LAB_SOURCES) {
    for (const entry of readdirSync(folder, { recursive: true, encoding: "utf8" })) {
      const extension = entry.split(".").at(-1) ?? "";
      const file = new URL(entry, folder);
      if (!(extension in LAB_TYPES) || statSync(file).isDirectory()) continue;
      const text = readFileSync(file, "utf8");
      files.set(prefix + entry, text.replaceAll(BUILD_URL_MARK, buildUrl).replaceAll(LAB_CALLERS_MARK, labCallers));
    }
  }
  return files;
}

// The agent lab without a page (decision 221): bridge/bridge-actions.js imports it from this fixed path.
const HEADLESS_PATH = "/bridge/headless.js";

function labSite(): Plugin {
  let outDir = "";
  return {
    name: "fpgasim-lab-site",
    configResolved(config) {
      outDir = config.build.outDir.startsWith("/") ? config.build.outDir : `${config.root}/${config.build.outDir}`;
    },
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const path = (request.url ?? "/").split("?")[0] ?? "/";
        if (path === HEADLESS_PATH) {
          // The development server serves the module from its source; the build writes it at this fixed path.
          response.statusCode = 302;
          response.setHeader("Location", "/src/lab/headless.ts");
          response.end();
          return;
        }
        const text = labFiles().get(path);
        if (text === undefined) {
          next();
          return;
        }
        response.setHeader("Content-Type", LAB_TYPES[path.split(".").at(-1) ?? ""] ?? "text/plain");
        response.end(text);
      });
    },
    closeBundle() {
      if (!outDir) return;
      for (const [path, text] of labFiles()) {
        const target = outDir + path;
        mkdirSync(dirname(target), { recursive: true });
        writeFileSync(target, text);
      }
    },
  };
}

// The built _headers gets the build server address of this build in place of the mark.
function buildHeaders(): Plugin {
  let outDir = "";
  return {
    name: "fpgasim-build-headers",
    apply: "build",
    configResolved(config) {
      outDir = config.build.outDir.startsWith("/") ? config.build.outDir : `${config.root}/${config.build.outDir}`;
    },
    closeBundle() {
      const path = `${outDir}/_headers`;
      writeFileSync(path, readFileSync(path, "utf8").replaceAll(BUILD_URL_MARK, buildUrl));
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), previewHeaders(), buildHeaders(), labSite()],
  // shadcn components import interface code through "@/".
  resolve: { alias: { "@": new URL("src", import.meta.url).pathname } },
  // Boards, the message table and examples are taken from the repository root (spec section 10.1).
  server: { port, strictPort: true, fs: { allow: [".."] } },
  preview: { port, strictPort: true },
  worker: { format: "es" },
  // Small font files are not inlined into styles as data: the content policy allows fonts
  // only from the own origin.
  build: {
    target: "es2022",
    assetsInlineLimit: 0,
    rolldownOptions: {
      input: { main: new URL("index.html", import.meta.url).pathname, headless: "src/lab/headless.ts" },
      // An application build drops the exports of its entries; bridge-actions.js calls the headless module's.
      preserveEntrySignatures: "exports-only",
      // The page's own files keep their hashed names; the bridge's module has a fixed one.
      output: {
        entryFileNames: (chunk) => (chunk.name === "headless" ? HEADLESS_PATH.slice(1) : "assets/[name]-[hash].js"),
      },
    },
  },
  test: { include: ["src/**/*.test.ts"], environment: "node", setupFiles: ["src/test-setup.ts"] },
});

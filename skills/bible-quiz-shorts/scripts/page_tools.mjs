// Browser helpers for a quiz page, using the explainer-video engine's own server and browser.
//
//   node page_tools.mjs meta  <quiz-dir>/index.html <out.json>      sound events, duration, music
//   node page_tools.mjs dense <quiz-dir>/index.html [step=0.2]       readcheck rules at every step, both aspects
//   node page_tools.mjs snap  <quiz-dir>/index.html <outdir> <9:16|16:9> t1 t2 ...   PNG frames
//
// Engine root: $EXPLAINER_ROOT, else ~/.cache/doorlessai/explainer-video.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const ROOT = process.env.EXPLAINER_ROOT || path.join(os.homedir(), ".cache/doorlessai/explainer-video");
const E = path.join(ROOT, "core/render");
const { startStaticServer, REPO_ROOT } = await import(`${E}/server.mjs`);
const { launchHeadlessBrowser, resolveTargetUrl } = await import(`${E}/browser.mjs`);

const [cmd, html, ...rest] = process.argv.slice(2);
if (!cmd || !html) {
  console.error("usage: node page_tools.mjs meta|dense|snap <index.html> ...");
  process.exit(2);
}
const r = resolveTargetUrl(path.resolve(html), "", REPO_ROOT);
const srv = await startStaticServer({ rootDir: REPO_ROOT, extraMount: r.extraMount });
const browser = await launchHeadlessBrowser();
const errors = [];

async function open(aspect) {
  const [w, h] = aspect === "9:16" ? [1080, 1920] : [1920, 1080];
  const ctx = await browser.newContext({ viewport: { width: w, height: h } });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto(`${srv.baseUrl}${r.urlPath}?aspect=${encodeURIComponent(aspect)}&capture=1`, { waitUntil: "networkidle" });
  await page.waitForFunction(() => window.READY === true, null, { timeout: 60000 });
  return { ctx, page };
}

let code = 0;
try {
  if (cmd === "meta") {
    const { page } = await open("16:9");
    const meta = await page.evaluate(() => ({ duration: window.DUR, events: window.EV, bgm: window.EXPLAINER_META.bgm }));
    fs.writeFileSync(rest[0], JSON.stringify(meta, null, 1));
    console.log(`duration ${meta.duration} s · ${meta.events.length} sound events · music ${meta.bgm}`);
  } else if (cmd === "dense") {
    const step = Number(rest[0] || 0.2);
    for (const aspect of ["16:9", "9:16"]) {
      const { ctx, page } = await open(aspect);
      const issues = await page.evaluate((stepS) => {
        const out = [];
        for (let t = 0; t <= window.DUR; t += stepS) {
          const rep = window.__EXPLAINER_READCHECK__(t);
          const tx = rep.texts.filter((x) => x.alpha >= 0.45);
          for (const a of tx) {
            if (a.x0 < 14 || a.y0 < 14 || a.x1 > rep.width - 14 || a.y1 > rep.height - 14) out.push(`${t.toFixed(1)}s EDGE "${a.text}"`);
          }
          for (let i = 0; i < tx.length; i++) for (let j = i + 1; j < tx.length; j++) {
            const a = tx[i], b = tx[j];
            const ix = Math.max(0, Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0));
            const iy = Math.max(0, Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0));
            const m = Math.min((a.x1 - a.x0) * (a.y1 - a.y0), (b.x1 - b.x0) * (b.y1 - b.y0));
            if (m > 0 && (ix * iy) / m > 0.32) out.push(`${t.toFixed(1)}s OVERLAP "${a.text}" / "${b.text}"`);
          }
        }
        return out;
      }, step);
      console.log(`${aspect}: ${issues.length ? issues.length + " issue(s)\n  " + issues.slice(0, 40).join("\n  ") : "no issues"}`);
      if (issues.length) code = 1;
      await ctx.close();
    }
  } else if (cmd === "snap") {
    const [outDir, aspect, ...times] = rest;
    fs.mkdirSync(outDir, { recursive: true });
    const { page } = await open(aspect);
    const canvas = await page.$("canvas");
    for (const t of times) {
      await page.evaluate((tt) => window.seekTo(tt), Number(t));
      const file = path.join(outDir, `${aspect.replace(":", "x")}-${Number(t).toFixed(1).padStart(5, "0")}.png`);
      await canvas.screenshot({ path: file });
      console.log(file);
    }
  } else {
    console.error(`unknown command ${cmd}`);
    code = 2;
  }
} finally {
  if (errors.length) {
    console.error("PAGE ERRORS:\n  " + errors.join("\n  "));
    code = code || 1;
  }
  await browser.close();
  await srv.close();
}
process.exit(code);

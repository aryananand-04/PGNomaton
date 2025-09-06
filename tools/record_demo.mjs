// Records docs/assets/demo.gif from the running app.
//   python -m http.server 8765 --directory src &
//   npm i playwright@1.49.1 && CHROME=/path/to/chrome node tools/record_demo.mjs
//   .venv/bin/python tools/frames_to_gif.py
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';

const OUT = process.env.FRAMES || 'docs/animations/media/demo-frames';
mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.CHROME || undefined });
const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 });
let n = 0;
const shot = async (hold = 1) => {
  for (let i = 0; i < hold; i++) await page.screenshot({ path: `${OUT}/${String(n++).padStart(3, '0')}.png` });
};

await page.goto(process.env.URL || 'http://localhost:8765/');
await page.waitForSelector('#build-status-text:has-text("states")', { timeout: 120000 });
await shot(4);                                           // token spec
await page.click('[data-tab="scan"]'); await page.click('#scan-btn'); await page.waitForTimeout(500);
await page.mouse.wheel(0, 380); await page.waitForTimeout(300); await shot(5);   // highlighted PGN
await page.click('[data-tab="dfa"]'); await page.waitForTimeout(2500); await shot(4);
await page.click('[data-tab="step"]'); await page.click('#btn-init'); await page.waitForTimeout(1500);
for (let i = 0; i < 12; i++) { await page.click('#btn-step'); await page.waitForTimeout(120); await shot(1); }
await shot(2);
await page.click('[data-tab="pda"]'); await page.waitForTimeout(2500);
await page.click('#pda-run'); await page.waitForTimeout(600); await shot(5);
await page.mouse.wheel(0, 1150); await page.waitForTimeout(500); await shot(6);
await browser.close();
console.log(`${n} frames in ${OUT}`);

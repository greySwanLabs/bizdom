/* Draw TheBizdom infographics from _data/infographics/<story-slug>.yml.
   Usage: node tools/infographics/make.js <story-slug> */
const fs = require("fs"), path = require("path"), yaml = require("js-yaml");
const { chromium } = require("playwright");
const slug = process.argv[2];
if (!/^[a-z0-9-]+$/.test(slug || "")) { console.error("Give a story slug."); process.exit(1); }
const items = yaml.load(fs.readFileSync(`_data/infographics/${slug}.yml`, "utf8"));
const outDir = "assets/img/uploads";
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const body = {
  timeline: g => `<ol class="timeline" style="--rows:${Math.ceil(g.rows.length / 2)}">${g.rows.map((r, i) => `<li class="${i === 0 ? "first" : i === Math.ceil(g.rows.length / 2) ? "col2" : ""}"><b class="tag">${esc(r.year)}</b><div><strong>${esc(r.title)}</strong>${r.text ? `<p>${esc(r.text)}</p>` : ""}</div></li>`).join("")}</ol>`,
  bars: g => { const max = Math.max(...g.rows.map(r => r.value)); return `<div class="bars">${g.rows.map(r => `<div><span>${esc(r.label)}</span><u><i style="width:${max ? r.value / max * 100 : 0}%"></i></u><b>${esc(r.show ?? r.value)}</b></div>`).join("")}</div>`; },
  steps: g => `<ol class="steps">${g.rows.map((r, i) => `<li><b>${i + 1}</b><div><strong>${esc(r.title)}</strong>${r.text ? `<p>${esc(r.text)}</p>` : ""}</div></li>`).join("")}</ol>`
};
const css = `
*{box-sizing:border-box;margin:0;padding:0}
body{width:var(--w);height:var(--h);background:#f7f4ed;color:#231f20;font:400 28px/1.35 Lato,Arial,sans-serif;display:flex;flex-direction:column;padding:38px 48px 30px}
.logo{align-self:flex-start;background:#b31920;color:#fff;font:700 34px/1 "Source Serif 4",Georgia,serif;padding:15px 34px 18px}
h1{font:700 50px/1.12 "Source Serif 4",Georgia,serif;margin:26px 0 8px}
.sub{color:#625d58;padding-bottom:20px;border-bottom:2px solid #d9d3c8}
main{flex:1;min-height:0;display:flex;gap:44px;padding:24px 0;overflow:hidden}
main>:first-child{flex:1;min-width:0}ol{list-style:none}strong{font-size:30px;line-height:1.25;display:block}li p{color:#625d58}
.timeline{display:grid;grid-template-columns:1fr 1fr;grid-template-rows:repeat(var(--rows),1fr);grid-auto-flow:column;gap:0 56px}
.timeline li{display:grid;grid-template-columns:150px 1fr;gap:20px;border-top:2px solid #e3ddd2;padding-top:14px}
.timeline .first,.wide .col2{border-top-color:transparent}.tag{align-self:start;background:#b31920;color:#fff;border-radius:5px;text-align:center;padding:6px 4px;white-space:nowrap}
.bars{display:flex;flex-direction:column;justify-content:space-evenly}.bars div{display:grid;grid-template-columns:230px 1fr 170px;gap:20px;align-items:center;font-weight:700}
.bars i{display:block;height:52px;background:#b31920}.bars u{text-decoration:none}.bars b{color:#b31920;white-space:nowrap}
.steps{display:flex;flex-direction:column;justify-content:space-evenly}.steps li{display:grid;grid-template-columns:62px 1fr;gap:22px}
.steps li>b{width:58px;height:58px;border:3px solid #b31920;color:#b31920;border-radius:50%;display:grid;place-items:center}
aside{flex:0 0 360px;align-self:stretch;background:#ece6d9;border-radius:8px;padding:30px;display:flex;flex-direction:column;justify-content:center}
aside big{white-space:nowrap;font:700 62px/1.05 "Source Serif 4",Georgia,serif;color:#b31920;margin:8px 0 14px}aside strong{font-size:29px}
footer{display:flex;justify-content:space-between;gap:30px;border-top:2px solid #d9d3c8;padding-top:14px;font-size:22px;color:#625d58}footer b{color:#b31920}
.tall{padding:44px 48px 36px;font-size:38px}.tall .logo{font-size:42px}.tall h1{font-size:68px}.tall .sub{font-size:38px}
.tall strong{font-size:42px}.tall main{flex-direction:column;gap:26px}.tall .timeline{display:flex;flex-direction:column;justify-content:space-between}
.tall .timeline li{grid-template-columns:190px 1fr;padding-top:10px}.tall .timeline p{display:none}.tall .bars div{grid-template-columns:250px 1fr 210px}
.tall aside{flex:none;padding:24px 30px}.tall aside big{font-size:88px;margin:0 0 6px}.tall aside strong{font-size:38px}.tall footer{font-size:32px}`;
const page = (g, tall) => `<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Lato:wght@400;700&family=Source+Serif+4:opsz,wght@8..60,700&display=block"><style>:root{--w:${tall ? 1080 : 1600}px;--h:${tall ? 1350 : 900}px}${css}</style><body class="${tall ? "tall" : "wide"}"><div class="logo">theBizdom</div><h1>${esc(g.title)}</h1><p class="sub">${esc(g.subtitle)}</p><main>${body[g.type](g)}${g.figure ? `<aside><span>${esc(g.figure.top)}</span><big>${esc(g.figure.number)}</big><strong>${esc(g.figure.text)}</strong></aside>` : ""}</main><footer><span>Source: ${esc(g.source)}</span><b>thebizdom.in</b></footer></body>`;
(async () => {
  const browser = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  let bad = 0;
  for (const g of items) {
    if (!body[g.type] || !/^[a-z0-9-]+$/.test(g.id || "") || !g.title || !g.source) { console.error("Needs id, type, title and source:", g.id); bad = 1; continue; }
    for (const tall of [false, true]) {
      const p = await browser.newPage({ viewport: tall ? { width: 1080, height: 1350 } : { width: 1600, height: 900 } });
      await p.setContent(page(g, tall), { waitUntil: "load" });
      await p.evaluate(() => document.fonts.ready);
      const over = await p.evaluate(() => {
        const m = document.querySelector("main"), box = m.getBoundingClientRect();
        const rows = [...m.querySelectorAll("li,.bars div,aside")];
        return document.body.scrollHeight > innerHeight || rows.some(r => { const q = r.getBoundingClientRect(); return q.bottom > box.bottom + 1 || q.right > box.right + 1 || r.scrollHeight > r.clientHeight + 2 || [...r.children].some(c => c.getBoundingClientRect().bottom > q.bottom + 2 || c.scrollWidth > c.clientWidth + 2); });
      });
      if (over) { console.error(`Too much text: ${g.id} (${tall ? "tall" : "wide"}).`); bad = 1; }
      const file = path.join(outDir, `${slug}-${g.id}${tall ? "-tall" : ""}.jpg`);
      await p.screenshot({ path: file, type: "jpeg", quality: 86 });
      console.log(file);
      await p.close();
    }
  }
  await browser.close();
  process.exit(bad);
})();

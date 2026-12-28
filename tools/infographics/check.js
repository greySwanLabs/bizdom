/* Checks infographics against the built story, before anything goes live.
   Usage: jekyll build, then: node tools/infographics/check.js <story-slug> [more slugs]
   Fails when:
   - a figure or date in the infographic is not in the story
   - "before" is missing, matches no heading, or is the first section heading
   - two infographics share a heading, or alt text or caption is missing
   - a bar's label does not match its length
   A number that is right but written differently in the story goes under "allow". */
const fs = require("fs"), yaml = require("js-yaml");
const entity = { amp: "&", nbsp: " ", ndash: "–", mdash: "—", rsquo: "’", lsquo: "‘", ldquo: "“", rdquo: "”", quot: '"', lt: "<", gt: ">" };
const text = h => h.replace(/<(script|style)\b[\s\S]*?<\/\1>/g, " ").replace(/<[^>]+>/g, " ")
  .replace(/&#x([0-9a-f]+);/gi, (_, n) => String.fromCodePoint(parseInt(n, 16))).replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(+n))
  .replace(/&([a-z]+);/g, (m, n) => entity[n] ?? m);
const numbers = s => (String(s).match(/\d[\d,]*(?:\.\d+)?/g) || []).map(n => n.replace(/,/g, ""));
let bad = 0;
for (const slug of process.argv.slice(2)) {
  const say = (g, m) => { console.error(`${slug} / ${g.id}: ${m}`); bad = 1; };
  const items = yaml.load(fs.readFileSync(`_data/infographics/${slug}.yml`, "utf8"));
  let html = fs.readFileSync(`_site/${slug}/index.html`, "utf8");
  /* Only the story's own words count, not the infographics, key facts or related stories. */
  html = html.slice(html.indexOf('class="bd-body'));
  html = html.slice(0, html.search(/<div class="bd-share-end|<section class="bd-block/));
  html = html.replace(/<figure class="bd-figure bd-infographic">[\s\S]*?<\/figure>/g, " ")
    .replace(/<aside class="bd-facts"[\s\S]*?<\/aside>/g, " ").replace(/<details class="bd-contents"[\s\S]*?<\/details>/g, " ");
  const known = new Set(numbers(text(html)));
  const heads = [...html.matchAll(/<h[23][^>]* id="([^"]+)"/g)].map(m => m[1]);
  const used = new Set();
  for (const g of items) {
    if (!g.before) say(g, "no before:");
    else if (!heads.includes(g.before)) say(g, `no heading has the id "${g.before}"`);
    else if (g.before === heads[0]) say(g, "sits above the first section heading");
    if (used.has(g.before)) say(g, "shares a heading with another infographic");
    used.add(g.before);
    if (!g.alt || !g.caption) say(g, "needs alt and caption");
    const rows = g.rows || g.columns.flatMap(c => [{ title: c.heading }, ...c.rows]);
    const words = [g.title, g.subtitle, g.source, g.alt, g.caption, ...Object.values(g.figure || {}),
      ...rows.flatMap(r => [r.year, r.title, r.text, r.label, r.show, r.number])].filter(v => v != null);
    const allow = new Set((g.allow || []).flatMap(numbers));
    for (const n of new Set(words.flatMap(numbers))) if (!known.has(n) && !allow.has(n)) say(g, `${n} is not in the story`);
    if (g.type === "bars") for (const r of g.rows) {
      const n = numbers(r.show);
      if (n.length && !n.some(x => +x === r.value)) say(g, `the bar "${r.label}" is ${r.value} long but says ${r.show}`);
    }
  }
}
if (!bad) console.log("All infographics match their stories.");
process.exit(bad);

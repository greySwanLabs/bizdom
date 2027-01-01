/* Browser acceptance matrix for the rebuilt story template. */
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const stories = [
  'bajaj-finance-emi-card',
  'brand-story-of-britannia',
  'naspers-the-32-million-tencent-bet-and-indias-internet',
  'royal-enfield-the-men-from-kallidaikurichi-part-1',
  'the-price-of-a-barrel-indias-history-of-oil-shocks',
  'tobacco-as-a-cure',
  'the-inox-story-the-paper-traders-who-built-a-business-around-thin-air',
  'mughal-e-azam-and-the-friday-release'
];
const widths = [320, 375, 1280, 1440];
const base = process.env.TEST_BASE || 'http://127.0.0.1:4173';
const out = path.resolve('preview-shots');
fs.mkdirSync(out, { recursive: true });
(async () => {
  const browser = await chromium.launch({ headless: true });
  const failures = [], results = [];
  for (const slug of stories) {
    for (const width of widths) {
      const page = await browser.newPage({ viewport: { width, height: 900 }, deviceScaleFactor: 1 });
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      const response = await page.goto(`${base}/${slug}/`, { waitUntil: 'networkidle', timeout: 60000 });
      const audit = await page.evaluate(() => {
        const story = document.querySelector('.bd-story');
        const body = document.querySelector('.bd-body');
        const next = [...document.querySelectorAll('.bd-next-grid > a')];
        const smallButtons = [...document.querySelectorAll('.bd-story button:not(.bd-gloss)')].filter(b => b.getBoundingClientRect().height < 43.5).length;
        const hidden = [...document.querySelectorAll('.bd-body h2,.bd-body h3')].some(h => /^Further reading/i.test(h.textContent));
        return {
          title: document.querySelector('h1')?.textContent.trim(),
          h1: document.querySelectorAll('h1').length,
          overflow: document.documentElement.scrollWidth > innerWidth,
          bodyLeft: Math.round(body?.getBoundingClientRect().left || -1),
          coverWidth: Math.round(document.querySelector('.bd-cover img')?.getBoundingClientRect().width || 0),
          bodyFont: body ? getComputedStyle(body).fontSize : null,
          bodyLine: body ? getComputedStyle(body).lineHeight : null,
          readNext: next.length,
          nextImages: next.filter(a => a.querySelector('picture source[type="image/webp"]')).length,
          smallButtons,
          furtherVisible: hidden,
          taxonomy: !!document.querySelector('.bd-taxonomy,.bd-story-atlas,.bd-read-next'),
          metadata: ['house','community','business_type','region'].every(k => document.querySelector(`[data-pagefind-filter^="${k}:"]`) || !document.querySelector('.bd-more')),
          infographics: [...document.querySelectorAll('.bd-infographic')].map(f => ({ target: f.nextElementSibling?.id, source: f.querySelector('source')?.srcset || '' }))
        };
      });
      const bad = !response || response.status() !== 200 || audit.h1 !== 1 || audit.overflow || audit.readNext !== 3 || audit.nextImages !== 3 || audit.smallButtons || audit.furtherVisible || audit.taxonomy || errors.length;
      if (bad) failures.push({ slug, width, status: response?.status(), errors, audit });
      results.push({ slug, width, ...audit, errors });
      await page.screenshot({ path: path.join(out, `${slug}-${width}.png`), fullPage: slug === stories[0] });
      if (slug === stories[0]) {
        const contents = await page.locator('.bd-contents a').count();
        if (contents !== 4) failures.push({ slug, width, contents });
        const wrong = page.locator('.bd-options button', { hasText: 'Instalment' });
        await wrong.click();
        if (!(await page.locator('.bd-note').textContent()).includes('Not that one')) failures.push({ slug, width, quiz: 'wrong answer failed' });
        await page.reload({ waitUntil: 'networkidle' });
        await page.locator('.bd-options button', { hasText: 'Identification' }).click();
        if (!(await page.locator('.bd-note').textContent()).startsWith('Right.')) failures.push({ slug, width, quiz: 'right answer failed' });
      }
      await page.close();
    }
  }
  fs.writeFileSync(path.join(out, 'results.json'), JSON.stringify({ results, failures }, null, 2));
  console.log(JSON.stringify({ checks: results.length, failures }, null, 2));
  await browser.close();
  process.exit(failures.length ? 1 : 0);
})();

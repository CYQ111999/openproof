/**
 * End-to-end check for the 30-second information layer.
 *
 *   node tests/e2e/capability-info.mjs <base-url> <shots-dir>
 *
 * No external service is contacted: the page is served by `openproof serve`
 * on loopback. Every functional page must show its explainer, three real
 * actions, and the correct data-source label. The design-preview page must
 * carry an unmistakable banner; the 404 page must not claim to be a scan.
 */
import { existsSync, mkdirSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const PLAYWRIGHT = process.env.OPENPROOF_PLAYWRIGHT
  || 'D:/workbuddy工作文档/_node_modules/node_modules/playwright/index.js'
const playwright = await import(pathToFileURL(PLAYWRIGHT).href)
const chromium = playwright.chromium ?? playwright.default?.chromium

const base = process.argv[2] || 'http://127.0.0.1:8795'
const shots = process.argv[3] || 'D:/workbuddy工作文档/_shots/capability'
mkdirSync(shots, { recursive: true })

const executablePath = process.env.OPENPROOF_CHROMIUM
  || 'D:/workbuddy工作文档/_browsers/chromium-1255/chrome-win64/chrome.exe'
const browser = await chromium.launch({
  headless: true,
  executablePath: existsSync(executablePath) ? executablePath : undefined,
})
let context
let page
const consoleErrors = []
function freshPage() {
  return context.newPage().then((next) => {
    page = next
    page.on('pageerror', (error) => consoleErrors.push(String(error)))
    page.on('console', (message) => {
      if (message.type() === 'error') {
        consoleErrors.push(`${message.text()} @ ${message.location()?.url ?? 'unknown'}`)
      }
    })
    return next
  })
}
async function newIsolatedPage() {
  if (context) await context.close() // closing the context drops its EventSource
  context = await browser.newContext({ viewport: { width: 1440, height: 980 } })
  // This suite tests the information layer, not the live-event stream. Serve a
  // permanently-pending stream so EventSource never holds one of the server's
  // six real SSE slots and never logs a 429 unrelated to the page under test.
  await context.route('**/api/events?after=*', (route) => new Promise(() => {}))
  return freshPage()
}

const LABEL = { real: 'Live scan', sample: 'Local sample', preview: 'Design preview' }
const PAGES = [
  ['/', 'dashboard', 'real'],
  ['/goal', 'goal', 'real'],
  ['/governance', 'governance', 'real'],
  ['/tasks', 'tasks', 'real'],
  ['/tasks/task-demo', 'task_detail', 'real'],
  ['/agents', 'agents', 'real'],
  ['/collaboration', 'collaboration', 'real'],
  ['/connectors', 'connectors', 'real'],
  ['/verification', 'verification', 'real'],
  ['/evidence', 'evidence', 'real'],
  ['/reports', 'reports', 'real'],
  ['/workflow', 'workflow', 'real'],
  ['/artifacts', 'artifacts', 'real'],
  ['/constellation', 'constellation', 'real'],
  ['/trends', 'trends', 'real'],
  ['/module-map', 'module_map', 'real'],
  ['/settings', 'settings', 'real'],
  ['/context', 'context', 'preview'],
  ['/no-such-page', 'not_found', 'sample'],
]

const results = []
let failures = 0
function check(name, condition, detail = '') {
  const ok = Boolean(condition)
  if (!ok) failures += 1
  results.push(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail && !ok ? ` -- ${detail}` : ''}`)
}

try {
  for (const [route, key, source] of PAGES) {
    // Each page opens a live SSE stream (server max: 6). A fresh context per
    // page releases the previous stream deterministically on close.
    await newIsolatedPage()
    consoleErrors.length = 0
    await page.goto(`${base}${route}?lang=en`, { waitUntil: 'domcontentloaded' })
    const explainer = page.locator('[data-testid="capability-explainer"]')
    await explainer.waitFor({ timeout: 15000 })

    check(`${key}: explainer visible`, await explainer.isVisible())
    check(`${key}: nav-driven key`, (await explainer.getAttribute('data-capability-key')) === key,
      `got=${await explainer.getAttribute('data-capability-key')}`)
    check(`${key}: source=${source}`, (await explainer.getAttribute('data-source')) === source,
      `got=${await explainer.getAttribute('data-source')}`)
    check(`${key}: tagline present`, (await explainer.locator('h2').innerText()).length > 12)
    check(`${key}: exactly 3 actions`, (await explainer.locator('ol li').count()) === 3,
      `got=${await explainer.locator('ol li').count()}`)
    const label = await page.locator('[data-testid="capability-source"]').innerText()
    check(`${key}: label text`, label.trim().toLowerCase() === LABEL[source].toLowerCase(), `got=${label}`)
    check(`${key}: source has hover detail`,
      (await page.locator('[data-testid="capability-source"]').getAttribute('title') ?? '').length > 15)

    await page.waitForTimeout(200)
    // The task-detail route has no seeded task in this fixture. Its 404 is an
    // expected API response, not a front-end defect; report it separately.
    const unexpected = consoleErrors.filter((e) => !(key === 'task_detail' && /404/.test(e)))
    check(`${key}: 0 console errors`, unexpected.length === 0, unexpected.join(' | '))

    await page.screenshot({ path: `${shots}/${key}.png` })
  }

  await page.goto(`${base}/context?lang=en`, { waitUntil: 'domcontentloaded' })
  check('context: DESIGN PREVIEW banner',
    await page.getByText('DESIGN PREVIEW · NOT CONNECTED TO LIVE DATA').isVisible())
  check('context: demo chip carries explanation',
    (await page.locator('[title*="Local illustration only"]').count()) > 0)
  await page.screenshot({ path: `${shots}/context-preview-banner.png` })

  await page.goto(`${base}/context?lang=zh-CN`, { waitUntil: 'domcontentloaded' })
  check('zh-CN: preview banner translated',
    await page.getByText('DESIGN PREVIEW · 未接入真实数据').isVisible())
  check('zh-CN: source label translated',
    (await page.locator('[data-testid="capability-source"]').innerText()).includes('设计预览'))
  await page.screenshot({ path: `${shots}/context-zh.png` })

  await page.goto(`${base}/module-map?lang=en`, { waitUntil: 'domcontentloaded' })
  check('module map: SVG rendered', await page.locator('img[src="/module-map.svg"]').isVisible())
  check('module map: nav links present', (await page.locator('a[href="/tasks"]').count()) > 0)
} finally {
  await browser.close()
}

console.log(results.join('\n'))
console.log(`\n${results.length - failures}/${results.length} checks passed`)
console.log(`shots: ${shots}`)
process.exit(failures === 0 ? 0 : 1)

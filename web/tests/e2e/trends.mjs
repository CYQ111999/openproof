/**
 * End-to-end check for the local trend page.
 *
 *   node tests/e2e/trends.mjs <base-url> <aggregate.json> <shots-dir>
 *
 * No external service is contacted. The document is loaded from a local file
 * through the page's real file input, and the page is served by `openproof serve`.
 */
import { existsSync, mkdirSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const PLAYWRIGHT = process.env.OPENPROOF_PLAYWRIGHT
  || 'D:/workbuddy工作文档/_node_modules/node_modules/playwright/index.js'
const playwright = await import(pathToFileURL(PLAYWRIGHT).href)
const chromium = playwright.chromium ?? playwright.default?.chromium

const base = process.argv[2] || 'http://127.0.0.1:8795'
const fixture = process.argv[3]
const shots = process.argv[4] || 'D:/workbuddy工作文档/_shots/trends'
if (!fixture || !existsSync(fixture)) {
  throw new Error(`trend aggregate fixture not found: ${fixture}`)
}
mkdirSync(shots, { recursive: true })

const executablePath = process.env.OPENPROOF_CHROMIUM
  || 'D:/workbuddy工作文档/_browsers/chromium-1255/chrome-win64/chrome.exe'
const browser = await chromium.launch({
  headless: true,
  executablePath: existsSync(executablePath) ? executablePath : undefined,
})
const context = await browser.newContext({ viewport: { width: 1440, height: 980 } })
const page = await context.newPage()
const consoleErrors = []
page.on('pageerror', (error) => consoleErrors.push(String(error)))
page.on('console', (message) => {
  if (message.type() === 'error') consoleErrors.push(message.text())
})

const results = []
let failures = 0
function check(name, condition, detail = '') {
  const ok = Boolean(condition)
  if (!ok) failures += 1
  results.push(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail && !ok ? ` -- ${detail}` : ''}`)
}

try {
  await page.goto(`${base}/trends?lang=en`, { waitUntil: 'domcontentloaded' })
  await page.locator('h1').first().waitFor({ timeout: 15000 })
  check('trends page renders a heading', await page.locator('h1').first().isVisible())
  check('nav links to trends', await page.locator('a[href="/trends"]').count() > 0)
  check('empty state is honest', await page.getByText('No trend document loaded').isVisible())
  check('no console errors on empty page', consoleErrors.length === 0, consoleErrors.join(' | '))
  await page.screenshot({ path: `${shots}/trends-empty.png`, fullPage: true })

  await page.locator('input[type="file"]').first().setInputFiles(fixture)
  await page.locator('svg[role="img"]').waitFor({ timeout: 10000 })
  const aggregate = JSON.parse((await import('node:fs')).readFileSync(fixture, 'utf8'))
  const rows = await page.locator('tbody tr').count()
  check('target rows match the aggregate', rows === aggregate.targets.length,
    `ui=${rows} expected=${aggregate.targets.length}`)
  const points = await page.locator('svg[role="img"] circle').count()
  check('timeline points match the aggregate', points === aggregate.timeline.length,
    `ui=${points} expected=${aggregate.timeline.length}`)
  check('no fake data badge', await page.getByText('DEMO', { exact: false }).count() === 0)
  check('no console errors after loading local JSON', consoleErrors.length === 0,
    consoleErrors.join(' | '))
  await page.screenshot({ path: `${shots}/trends-loaded.png`, fullPage: true })
} finally {
  await browser.close()
}

console.log(results.join('\n'))
console.log(failures === 0 ? 'ALL PASS' : `${failures} FAILURE(S)`)
process.exit(failures === 0 ? 0 : 1)

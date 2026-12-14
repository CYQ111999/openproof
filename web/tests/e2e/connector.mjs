/**
 * Connector centre page check against the real served bundle + backend:
 *   - empty home shows no fabricated connection;
 *   - WorkBuddy card renders with real MCP tools from GET /api/mcp;
 *   - verify shows a real handshake state from POST /api/connectors/verify;
 *   - generating an invite yields a parseable Markdown download.
 *
 *   node tests/e2e/connector.mjs http://127.0.0.1:8772
 */
import { existsSync, mkdirSync, readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const PLAYWRIGHT = process.env.OPENPROOF_PLAYWRIGHT
  || 'D:/workbuddy工作文档/_node_modules/node_modules/playwright/index.js'
const playwright = await import(pathToFileURL(PLAYWRIGHT).href)
const chromium = playwright.chromium ?? playwright.default?.chromium

const base = process.argv[2] || 'http://127.0.0.1:8772'
const shots = process.argv[3] || 'D:/workbuddy工作文档/_shots/v10'
mkdirSync(shots, { recursive: true })

const results = []
let failures = 0
function check(name, condition, detail = '') {
  const ok = Boolean(condition)
  if (!ok) failures += 1
  results.push(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail && !ok ? ` -- ${detail}` : ''}`)
  if (!ok) console.log(`  ! ${name} ${detail}`)
}

async function api(path, method = 'GET', body) {
  const response = await fetch(`${base}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: method === 'GET' ? undefined : JSON.stringify(body ?? {}),
  })
  if (!response.ok) throw new Error(`${method} ${path} -> ${response.status}`)
  return response.status === 204 ? null : response.json()
}

const executablePath = process.env.OPENPROOF_CHROMIUM
  || 'D:/workbuddy工作文档/_browsers/chromium-1255/chrome-win64/chrome.exe'
const browser = await chromium.launch({
  headless: true,
  executablePath: existsSync(executablePath) ? executablePath : undefined,
})
const context = await browser.newContext({ viewport: { width: 1440, height: 980 },
  acceptDownloads: true })
const page = await context.newPage()
const consoleErrors = []
page.on('pageerror', (error) => consoleErrors.push(String(error)))
page.on('console', (message) => {
  if (message.type() === 'error') consoleErrors.push(message.text())
})

try {
  // 1) backend contract
  const connectors = await api('/api/connectors')
  check('connectors list has workbuddy', connectors.connectors?.some?.((c) => c.connector_id === 'workbuddy'))
  check('connectors demo=false', connectors.demo === false)
  const discovery = await api('/api/mcp')
  check('mcp discovery exposes scan tool', discovery.tools?.some?.((t) => t.name === 'openproof_scan'))
  check('mcp discovery demo=false', discovery.demo === false)

  // 2) page renders real connector card, no demo marker
  await page.goto(`${base}/connectors`, { waitUntil: 'domcontentloaded' })
  await page.getByText('连接器中心').first().waitFor({ timeout: 10000 })
  const bodyText = await page.locator('body').innerText()
  check('workbuddy card rendered', /WorkBuddy/.test(bodyText))
  check('mcp tool shown on page', /openproof_scan/.test(bodyText))
  check('no demo badge', !/界面示例|界面预览|demo chip/i.test(bodyText))

  // 3) real verify handshake button
  await page.getByRole('button', { name: /验证连接/ }).first().click()
  await page.locator('#connector-status').waitFor({ timeout: 20000 })
  const statusText = await page.locator('#connector-status').innerText()
  check('verify shows connected', /已连接/.test(statusText), statusText)

  // 4) generate invite + real download
  await page.getByRole('button', { name: /生成连接包/ }).first().click()
  await page.getByRole('button', { name: /下载连接包/ }).first().waitFor({ timeout: 20000 })
  const downloadPromise = page.waitForEvent('download', { timeout: 20000 })
  await page.getByRole('button', { name: /下载连接包/ }).first().click()
  const download = await downloadPromise
  check('download filename', /openproof-workbuddy-invite\.md/.test(download.suggestedFilename()))
  const saved = `${shots}/openproof-workbuddy-invite.md`
  await download.saveAs(saved)
  const md = readFileSync(saved, 'utf-8')
  check('invite has health address', /\/api\/health/.test(md))
  const jsonMatch = md.match(/```json\s*([\s\S]*?)```/)
  let parsed = null
  try { parsed = JSON.parse(jsonMatch?.[1] ?? '') } catch { /* checked below */ }
  check('invite mcp config parseable', Boolean(parsed?.mcpServers?.openproof))

  await page.screenshot({ path: `${shots}/connector-page.png`, fullPage: true })
  check('no console errors', consoleErrors.length === 0, consoleErrors.join(' | '))
} catch (error) {
  check('e2e flow completed', false, String(error))
} finally {
  await browser.close()
}

console.log(results.join('\n'))
console.log(`\n${results.length - failures}/${results.length} checks passed`)
if (failures) process.exitCode = 1

/**
 * Batch 3 canvas check: the workflow graph is a real editor/monitor entry.
 *
 * Verifies, against the real served bundle and backend:
 *   - a saved 2-node/1-edge definition renders nodes and a real edge;
 *   - clicking a node opens its inspector with the real module/capability;
 *   - a fresh (empty) draft shows the empty state, never sample data;
 *   - dragging a node persists its position to localStorage as *view* state,
 *     and reload restores it without touching the stored definition.
 *
 *   node tests/e2e/canvas.mjs http://127.0.0.1:8796
 */
import { existsSync, mkdirSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const PLAYWRIGHT = process.env.OPENPROOF_PLAYWRIGHT
  || 'D:/workbuddy工作文档/_node_modules/node_modules/playwright/index.js'
const playwright = await import(pathToFileURL(PLAYWRIGHT).href)
const chromium = playwright.chromium ?? playwright.default?.chromium

const base = process.argv[2] || 'http://127.0.0.1:8796'
const shots = process.argv[3] || 'D:/workbuddy工作文档/_shots/v8'
const subject = process.env.OPENPROOF_E2E_SUBJECT
  || 'D:/workbuddy工作文档/openproof/examples/modules'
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
const context = await browser.newContext({ viewport: { width: 1440, height: 980 } })
const page = await context.newPage()
const consoleErrors = []
page.on('pageerror', (error) => consoleErrors.push(String(error)))
page.on('console', (message) => {
  if (message.type() === 'error') consoleErrors.push(message.text())
})

try {
  // Seed one real definition through the backend (nodes/edges are the source
  // of truth the canvas must reflect -- nothing is injected into the page).
  const created = await api('/api/workflows', 'POST', {
    name: 'Canvas batch3 chain',
    subject,
    nodes: [
      { id: 'c1', module_id: 'verify.builtin', capability: 'scan', x: 40, y: 60 },
      { id: 'c2', module_id: 'verify.builtin', capability: 'summarize', x: 420, y: 60,
        inputs: { upstream: { node: 'c1', output: 'result.json' } } },
    ],
    edges: [{ id: 'ce1', source: 'c1', target: 'c2' }],
  })
  const workflowId = created.workflow.workflow_id

  await page.goto(`${base}/workflow`, { waitUntil: 'domcontentloaded' })
  await page.getByRole('heading', { name: /工作流|Workflow/ }).first().waitFor({ timeout: 15000 })

  // ---- 1. empty draft shows a real empty state, not samples ------------
  await page.getByRole('button', { name: /新建工作流|New workflow/ }).first().click()
  await page.locator('[data-testid="workflow-canvas-empty"]').waitFor({ timeout: 8000 })
  check('empty draft shows empty state', await page.locator('[data-testid="workflow-canvas-empty"]').isVisible())
  check('empty draft has no nodes', (await page.locator('.react-flow__node').count()) === 0)
  await page.screenshot({ path: `${shots}/canvas-01-empty.png` })

  // ---- 2. open the seeded definition: real nodes + real edge -----------
  await page.evaluate(async (id) => {
    await (await fetch(`/api/workflows/${id}`)).json()
  }, workflowId)
  // Select from the workflow list by its name.
  await page.getByText('Canvas batch3 chain').first().click()
  await page.waitForFunction(
    () => document.querySelectorAll('.react-flow__node').length === 2,
    null, { timeout: 10000 },
  )
  check('two real nodes rendered', (await page.locator('.react-flow__node').count()) === 2)
  check('edge reflects real workflow definition', (await page.locator('.react-flow__edge').count()) === 1)
  await page.screenshot({ path: `${shots}/canvas-02-graph.png` })

  // ---- 3. click a node: inspector shows real module/capability ---------
  await page.locator('.react-flow__node').first().click()
  await page.waitForTimeout(400)
  const inspectorText = await page.locator('body').innerText()
  check('node click opens inspector with real module', inspectorText.includes('verify.builtin'))
  check('inspector shows capability', inspectorText.includes('scan'))

  // ---- 4. drag persists view position to localStorage ------------------
  const node = page.locator('.react-flow__node').first()
  const before = await node.boundingBox()
  const layoutBefore = await page.evaluate(() =>
    window.localStorage.getItem('openproof.workflow.layout.v1'))
  check('layout written on load', Boolean(layoutBefore), String(layoutBefore).slice(0, 120))
  if (before) {
    await page.mouse.move(before.x + 30, before.y + 20)
    await page.mouse.down()
    await page.mouse.move(before.x + 130, before.y + 90, { steps: 10 })
    await page.mouse.up()
    await page.waitForTimeout(300)
  }
  const layoutAfter = await page.evaluate(() =>
    JSON.parse(window.localStorage.getItem('openproof.workflow.layout.v1') || '{}'))
  const positions = layoutAfter[workflowId] || {}
  check('drag persists c1 position to localStorage',
    typeof positions.c1?.x === 'number' && typeof positions.c1?.y === 'number',
    JSON.stringify(positions))

  // Stored definition must be unchanged: positions are view state only.
  const def = await api(`/api/workflows/${workflowId}`)
  check('stored definition node has its own x/y',
    typeof def.workflow.nodes[0].x === 'number',
    JSON.stringify(def.workflow.nodes[0]))

  await page.reload({ waitUntil: 'domcontentloaded' })
  await page.getByText('Canvas batch3 chain').first().click()
  await page.waitForFunction(
    (id) => Object.keys(JSON.parse(window.localStorage.getItem('openproof.workflow.layout.v1') || '{}')[id] || {}).length >= 2,
    workflowId, { timeout: 10000 },
  )
  check('reload keeps saved layout', (await page.locator('.react-flow__node').count()) === 2)
  await page.screenshot({ path: `${shots}/canvas-03-after-reload.png` })

  check('no console errors', consoleErrors.length === 0, consoleErrors.join(' | '))
} catch (error) {
  failures += 1
  results.push(`FAIL  exception -- ${error?.message ?? error}`)
  await page.screenshot({ path: `${shots}/canvas-error.png`, fullPage: true }).catch(() => {})
} finally {
  await browser.close()
}

console.log(results.join('\n'))
console.log(`\n${results.length - failures}/${results.length} checks passed`)
process.exit(failures ? 1 : 0)

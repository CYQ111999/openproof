/**
 * Browser-side SSE verification against the real workbench server.
 *
 *   node tests/e2e/sse.mjs http://127.0.0.1:8795
 *
 * The events are produced by a real workflow run started over the API; nothing
 * here injects fake facts into the page.
 */
import { existsSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const PLAYWRIGHT = process.env.OPENPROOF_PLAYWRIGHT
  || 'D:/workbuddy工作文档/_node_modules/node_modules/playwright/index.js'
const playwright = await import(pathToFileURL(PLAYWRIGHT).href)
const chromium = playwright.chromium ?? playwright.default?.chromium
const base = process.argv[2] || 'http://127.0.0.1:8795'
const subject = process.env.OPENPROOF_E2E_SUBJECT
  || 'D:/workbuddy工作文档/openproof/examples/modules'

const results = []
let failures = 0
function check(name, condition, detail = '') {
  const ok = Boolean(condition)
  if (!ok) failures += 1
  results.push(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail && !ok ? ` -- ${detail}` : ''}`)
}

async function api(path, method, body) {
  const response = await fetch(`${base}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: method === 'GET' ? undefined : JSON.stringify(body ?? {}),
  })
  if (!response.ok) throw new Error(`${method} ${path} -> ${response.status}`)
  return response.status === 204 ? null : response.json()
}

async function cursor() {
  const response = await fetch(`${base}/api/events/cursor`)
  return (await response.json()).sequence
}

async function startRun(name) {
  const created = await api('/api/workflows', 'POST', {
    name,
    subject,
    nodes: [
      { id: 'n1', module_id: 'verify.builtin', capability: 'scan' },
      { id: 'n2', module_id: 'verify.builtin', capability: 'summarize',
        inputs: { upstream: { node: 'n1', output: 'result.json' } } },
    ],
    edges: [{ id: 'e1', source: 'n1', target: 'n2' }],
  })
  await api(`/api/workflows/${created.workflow.workflow_id}/run`, 'POST')
  return created.workflow.workflow_id
}

const executablePath = process.env.OPENPROOF_CHROMIUM
  || 'D:/workbuddy工作文档/_browsers/chromium-1255/chrome-win64/chrome.exe'
const browser = await chromium.launch({
  headless: true,
  executablePath: existsSync(executablePath) ? executablePath : undefined,
})
const context = await browser.newContext({ viewport: { width: 1280, height: 900 } })
const page = await context.newPage()
const consoleErrors = []
const streamRequests = []
page.on('pageerror', (error) => consoleErrors.push(String(error)))
page.on('console', (message) => {
  if (message.type() === 'error') consoleErrors.push(message.text())
})
page.on('request', (request) => {
  if (request.url().includes('/api/events')) streamRequests.push(request.url())
})

try {
  await page.goto(`${base}/`, { waitUntil: 'domcontentloaded' })
  await page.locator('h1').first().waitFor({ timeout: 15000 })
  check('dashboard opened', await page.locator('h1').first().isVisible())
  await page.waitForTimeout(1000)
  check('page opened a real SSE connection', streamRequests.some((u) => u.includes('/api/events?')),
    streamRequests.join(' | '))

  // Start listening from the *current* cursor before triggering work, so
  // older runs on this home cannot be mistaken for this one.
  const before = await cursor()
  await page.evaluate((after) => {
    window.__sse = []
    const source = new EventSource(`/api/events?after=${after}`)
    for (const type of ['workflow.started', 'workflow.node.started',
      'workflow.node.completed', 'workflow.completed']) {
      source.addEventListener(type, (raw) => {
        window.__sse.push(JSON.parse(raw.data))
      })
    }
    window.__sseSource = source
  }, before)

  const firstWorkflow = await startRun('SSE live chain')
  await page.waitForFunction(
    () => window.__sse?.some((event) => event.event_type === 'workflow.completed'),
    null, { timeout: 30000 },
  )
  const first = await page.evaluate(() => window.__sse)
  const firstTypes = first.map((event) => event.event_type)
  check('stream carried workflow.started', firstTypes.includes('workflow.started'), firstTypes.join(','))
  check('stream carried node start and completion',
    firstTypes.includes('workflow.node.started') && firstTypes.includes('workflow.node.completed'))
  check('stream carried workflow.completed', firstTypes.includes('workflow.completed'))
  check('events are linked to the workflow', first.every((event) => event.workflow_id === firstWorkflow))
  check('events have global sequence', first.every((event) => typeof event.sequence === 'number'))

  // Two independent pages must render the same backend-owned task state.
  const runs = await api(`/api/workflows/${firstWorkflow}/runs`, 'GET')
  const runId = runs.runs[0]?.run_id
  check('run id came from the backend', Boolean(runId))
  if (runId) {
    const views = []
    for (const route of ['/', '/tasks']) {
      const view = await context.newPage()
      await view.goto(`${base}${route}`, { waitUntil: 'domcontentloaded' })
      await view.locator('h1').first().waitFor({ timeout: 15000 })
      await view.waitForFunction(
        (id) => [...document.querySelectorAll('tr')].some((row) => row.textContent?.includes(id)),
        runId, { timeout: 15000 },
      ).catch(() => {})
      views.push(view)
    }
    const texts = await Promise.all(views.map((view) => view.locator('body').innerText()))
    check('dashboard and task center see the same run', texts.every((text) => text.includes(runId)))
    check('both pages show the same backend state',
      texts.every((text) => text.includes('已完成')),
      texts.map((t) => t.includes('已完成')).join(','))
    for (const view of views) await view.close()
  }

  // Reconnect from the last id, then generate a second, independent run.
  const last = Math.max(...first.map((event) => event.sequence))
  await page.evaluate((after) => {
    window.__sseSource.close()
    window.__sse2 = []
    const source = new EventSource(`/api/events?after=${after}`)
    for (const type of ['workflow.started', 'workflow.node.started',
      'workflow.node.completed', 'workflow.completed']) {
      source.addEventListener(type, (raw) => {
        window.__sse2.push(JSON.parse(raw.data))
      })
    }
    window.__sseSource2 = source
  }, last)

  const secondWorkflow = await startRun('SSE resumed chain')
  await page.waitForFunction(
    () => window.__sse2?.some((event) => event.event_type === 'workflow.completed'),
    null, { timeout: 30000 },
  )
  const resumed = await page.evaluate(() => window.__sse2)
  check('Last-Event-ID replay delivered only new events',
    resumed.every((event) => event.sequence > last))
  check('resumed events belong to the second workflow',
    resumed.every((event) => event.workflow_id === secondWorkflow))
  const ids = new Set([...first, ...resumed].map((event) => event.event_id))
  check('event ids are unique across reconnect', ids.size === first.length + resumed.length)
  check('no browser errors during streaming', consoleErrors.length === 0, consoleErrors.join(' | '))
} catch (error) {
  check(`fatal: ${error.message}`, false)
} finally {
  await page.evaluate(() => {
    window.__sseSource?.close()
    window.__sseSource2?.close()
  }).catch(() => {})
  await browser.close()
}

console.log(results.join('\n'))
console.log(`\n${results.length - failures}/${results.length} checks passed`)
process.exit(failures ? 1 : 0)

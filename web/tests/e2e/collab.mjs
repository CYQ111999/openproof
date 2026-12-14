/**
 * Real multi-agent collaboration page check.
 *
 * Verifies against the real served bundle + backend:
 *   - an empty home shows the empty state, never a demo/sample session;
 *   - creating a real session through the backend shows its real rounds,
 *     roles, verdicts, evidence and handoff chain on the page;
 *   - no DemoChip/ReservedChip/sample labels remain on the page.
 *
 *   node tests/e2e/collab.mjs http://127.0.0.1:8771
 */
import { existsSync, mkdirSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const PLAYWRIGHT = process.env.OPENPROOF_PLAYWRIGHT
  || 'D:/workbuddy工作文档/_node_modules/node_modules/playwright/index.js'
const playwright = await import(pathToFileURL(PLAYWRIGHT).href)
const chromium = playwright.chromium ?? playwright.default?.chromium

const base = process.argv[2] || 'http://127.0.0.1:8771'
const shots = process.argv[3] || 'D:/workbuddy工作文档/_shots/v9'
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
  // 1) Empty state has no fabricated sessions.
  const empty = await api('/api/collab/sessions')
  check('empty backend session list', Array.isArray(empty.sessions) && empty.sessions.length === 0)
  check('backend marks demo=false', empty.demo === false)

  await page.goto(`${base}/collaboration`, { waitUntil: 'domcontentloaded' })
  await page.getByText('还没有协作会话').waitFor({ timeout: 10000 })
  check('empty state rendered', true)
  const bodyText = await page.locator('body').innerText()
  check('no sample thread ids on empty page', !/th-00\d/.test(bodyText))
  check('no demo badge on empty page', !/界面预览|界面示例|demo/i.test(bodyText))

  // 2) Create a real session through the backend (no page injection).
  const created = await api('/api/collab/sessions', 'POST', {
    goal: 'verify and summarize',
    roles: ['verifier', 'summarizer'],
    reviewer: 'gate',
    subject,
  })
  const session = created.session
  check('real session completed', session.state === 'done', session.state)
  check('three real rounds', Array.isArray(session.rounds) && session.rounds.length === 3,
    JSON.stringify(session.rounds?.length))
  check('all rounds have real tasks', session.rounds.every((r) => r.task_id))
  check('all rounds have evidence', session.rounds.every((r) => r.evidence_ids.length > 0))
  check('handoff chain recorded', session.handoffs.length === 3)
  check('direction check written', session.direction_check !== 'unchecked',
    session.direction_check)

  // 3) Page reflects the real session after refresh.
  await page.reload({ waitUntil: 'domcontentloaded' })
  await page.locator(`[data-testid="collab-session-${session.session_id}"]`).waitFor({ timeout: 10000 })
  check('real session listed in UI', true)
  await page.locator(`[data-testid="collab-session-${session.session_id}"]`).click()
  await page.getByText('verify and summarize').first().waitFor({ timeout: 10000 })
  const detail = await page.locator('body').innerText()
  check('real roles shown', detail.includes('verifier') && detail.includes('summarizer')
    && detail.includes('gate'))
  check('real evidence ids shown', session.rounds.every(
    (r) => r.evidence_ids.every((e) => detail.includes(e))))
  check('real task ids shown', session.rounds.every((r) => detail.includes(r.task_id)))
  check('review verdict shown', detail.includes('PASS') || detail.includes('FAIL'))
  check('no demo labels on detail page', !/界面预览|示例消息|DemoChip|ReservedChip/i.test(detail))

  await page.screenshot({ path: `${shots}/collab-real-session.png`, fullPage: true })
  check('no page console errors', consoleErrors.length === 0, consoleErrors.join(' | '))
} catch (error) {
  check('e2e completed without exception', false, String(error))
} finally {
  console.log(results.join('\n'))
  console.log(`\n${results.length - failures}/${results.length} checks passed`)
  await browser.close()
  process.exit(failures ? 1 : 0)
}

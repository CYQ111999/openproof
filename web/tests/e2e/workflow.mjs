/**
 * End-to-end check: create a workflow in the browser, run it for real, read the
 * result back. Not a unit test -- it drives the actual served bundle against the
 * actual task store, so a failure here means the product is broken.
 *
 *   node tests/e2e/workflow.mjs http://127.0.0.1:8795
 *
 * Playwright lives in a shared tools directory, so it is imported by path rather
 * than resolved from this package.
 */
import { existsSync, mkdirSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const PLAYWRIGHT = process.env.OPENPROOF_PLAYWRIGHT
  || 'D:/workbuddy工作文档/_node_modules/node_modules/playwright/index.js'
const playwright = await import(pathToFileURL(PLAYWRIGHT).href)
const chromium = playwright.chromium ?? playwright.default?.chromium

const base = process.argv[2] || 'http://127.0.0.1:8795'
const shots = process.argv[3] || 'D:/workbuddy工作文档/_shots/v4'
mkdirSync(shots, { recursive: true })

const results = []
let failures = 0

function check(name, condition, detail = '') {
  const ok = Boolean(condition)
  if (!ok) failures += 1
  results.push(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail && !ok ? ` -- ${detail}` : ''}`)
  if (!ok) console.log(`  ! ${name} ${detail}`)
}

// The browsers live in a shared directory, not in the default ms-playwright
// cache, so point at them explicitly when the caller knows where they are.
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

const subject = process.env.OPENPROOF_E2E_SUBJECT || 'D:/workbuddy工作文档/openproof/examples/modules'

try {
  // ---- 1. the workbench loads -------------------------------------------
  // SSE keeps a long-lived connection open, so networkidle is not a reliable
  // readiness signal here. Wait for the actual UI instead.
  await page.goto(`${base}/`, { waitUntil: 'domcontentloaded' })
  await page.locator('h1').first().waitFor({ timeout: 15000 })
  check('dashboard renders a heading', await page.locator('h1').first().isVisible())
  check('no console errors on load', consoleErrors.length === 0, consoleErrors.join(' | '))
  const workflowIdsBefore = await page.evaluate(async () =>
    (await (await fetch('/api/workflows')).json()).workflows.map((w) => w.workflow_id))

  // ---- 2. open the workflow page ---------------------------------------
  await page.goto(`${base}/workflow`, { waitUntil: 'domcontentloaded' })
  await page.getByRole('heading', { name: /工作流/ }).first().waitFor({ timeout: 15000 })
  check('workflow page renders', true)
  await page.screenshot({ path: `${shots}/e2e-01-workflows.png` })

  // ---- 3. create a workflow --------------------------------------------
  await page.getByRole('button', { name: /新建工作流/ }).click()
  const nameInput = page.locator('input').first()
  await nameInput.fill('E2E scan chain')
  const subjectInput = page.locator('input').nth(1)
  await subjectInput.fill(subject)
  check('new draft is empty', (await page.locator('.react-flow__node').count()) === 0)

  // ---- 4. add two real nodes -------------------------------------------
  const palette = page.locator('button', { hasText: /^scan/ }).first()
  await palette.click()
  const digest = page.locator('button', { hasText: /^summarize/ }).first()
  await digest.click()
  const nodeCount = await page.locator('.react-flow__node').count()
  check('two nodes added', nodeCount === 2, `count=${nodeCount}`)
  await page.screenshot({ path: `${shots}/e2e-02-two-nodes.png` })

  // ---- 5. connect them -------------------------------------------------
  const sourceHandle = page.locator('.react-flow__node').first().locator('.react-flow__handle-right')
  const targetHandle = page.locator('.react-flow__node').nth(1).locator('.react-flow__handle-left')
  const from = await sourceHandle.boundingBox()
  const to = await targetHandle.boundingBox()
  if (from && to) {
    await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2)
    await page.mouse.down()
    await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 12 })
    await page.mouse.up()
  }
  const edgeCount = await page.locator('.react-flow__edge').count()
  check('edge created by dragging', edgeCount === 1, `edges=${edgeCount}`)
  await page.screenshot({ path: `${shots}/e2e-03-connected.png` })

  // ---- 6. save ---------------------------------------------------------
  await page.getByRole('button', { name: /^保存$/ }).click()
  await page.waitForFunction(
    () => /版本 \d+|revision \d+/.test(document.body.innerText),
    null,
    { timeout: 15000 },
  )
  const savedText = await page.locator('body').innerText()
  const revision = /版本 (\d+)/.exec(savedText)?.[1]
  check('saved with a revision', Boolean(revision), savedText.slice(0, 200))
  await page.screenshot({ path: `${shots}/e2e-04-saved.png` })
  const workflowIdsAfter = await page.evaluate(async () =>
    (await (await fetch('/api/workflows')).json()).workflows.map((w) => w.workflow_id))
  const freshIds = workflowIdsAfter.filter((id) => !workflowIdsBefore.includes(id))
  check('saved workflow has a backend id', freshIds.length === 1, freshIds.join(','))
  const workflowId = freshIds[0]

  // ---- 7. run for real -------------------------------------------------
  const runsOf = (id) => page.evaluate(async (workflow) =>
    (await (await fetch(`/api/workflows/${workflow}/runs`)).json()).runs.map((r) => r.run_id), id)
  const runsBefore = workflowId ? await runsOf(workflowId) : []
  await page.getByRole('button', { name: /^执行$/ }).click()
  // The page opens the previous run on load. Track the *new* backend run id so
  // an old terminal state cannot satisfy the wait before execution starts.
  let runId = null
  for (let attempt = 0; attempt < 80 && !runId; attempt += 1) {
    const current = workflowId ? await runsOf(workflowId) : []
    runId = current.find((id) => !runsBefore.includes(id)) ?? null
    if (!runId) await page.waitForTimeout(250)
  }
  check('new run id came from the backend', Boolean(runId), `workflow=${workflowId}`)
  await page.waitForFunction(
    (id) => {
      const state = document.querySelector('[data-testid="run-state"]')?.textContent ?? ''
      return (state === 'succeeded' || state === 'failed') && document.body.innerText.includes(id)
    },
    runId,
    { timeout: 90000 },
  )
  const runState = await page.locator('[data-testid="run-state"]').innerText()
  check('run reached a terminal state', runState === 'succeeded' || runState === 'failed', runState)
  const nodeText = await page.locator('.react-flow__node').first().innerText()
  check('first node reports 完成', nodeText.includes('完成'), nodeText.replace(/\n/g, ' / '))
  const runText = await page.locator('body').innerText()
  check('workflow verdict is shown', /(PASS|SKIPPED|FAIL|WARNING|ERROR)/.test(runText))
  check('run counts are filled in', !/0 完成/.test(runText))

  // The chip in the run panel must repeat the verdict the *backend* recorded,
  // translated -- not the execution state. "succeeded" and "PASS" are separate
  // signals and a UI that collapses them is lying about one of them.
  const VERDICT_LABEL = {
    PASS: '通过', WARNING: '警告', SKIPPED: '跳过', FAIL: '失败', ERROR: '错误',
  }
  const lastRun = await page.evaluate(async ({ workflow, run }) => {
    const response = await fetch(`/api/workflows/${workflow}/runs`)
    return (await response.json()).runs.find((item) => item.run_id === run)
  }, { workflow: workflowId, run: runId })
  const chip = (await page.locator('[data-testid="run-verdict"]').innerText()).trim()
  const expected = VERDICT_LABEL[lastRun?.verdict] ?? '未得出'
  check(
    'run verdict chip repeats the backend verdict',
    chip === expected,
    `chip=${chip} expected=${expected} backend=${lastRun?.verdict} state=${lastRun?.state}`,
  )
  check(
    'run verdict is not the execution state',
    !(lastRun?.state === 'succeeded' && chip === '完成'),
    `chip=${chip} state=${lastRun?.state}`,
  )

  // ---- 8. node result detail ------------------------------------------
  const runRows = page.locator('.react-flow__node')
  check('both nodes still on canvas', (await runRows.count()) === 2)
  // click the second node to see what it consumed
  await page.locator('.react-flow__node').nth(1).click()
  await page.waitForTimeout(600)
  const inspector = await page.locator('body').innerText()
  check('inspector shows the consumed input', inspector.includes('upstream'))
  check('inspector lists checks or evidence', /检查项|证据/.test(inspector))
  await page.screenshot({ path: `${shots}/e2e-05-run-result.png`, fullPage: true })

  // ---- 9. language switch ---------------------------------------------
  await page.getByRole('button', { name: /EN/ }).first().click()
  await page.waitForFunction(
    () => /Workflow/.test(document.body.innerText) && /Run/.test(document.body.innerText),
    null,
    { timeout: 10000 },
  )
  const english = await page.locator('body').innerText()
  check('english switch applies', /Workflow/.test(english))
  // The language switch keeps its own label in the target language -- that is
  // the control, not content, so a lone "中" is expected and anything else is a
  // translation gap.
  const leftover = (english.match(/[^\n]*[\u4e00-\u9fff][^\n]*/g) ?? [])
    .filter((line) => line.trim() !== '中')
  check('english has no leftover chinese', leftover.length === 0, leftover.slice(0, 6).join(' || '))
  await page.screenshot({ path: `${shots}/e2e-06-english.png` })

  check('no console errors during the run', consoleErrors.length === 0, consoleErrors.join(' | '))
} catch (error) {
  failures += 1
  results.push(`FAIL  exception -- ${error?.message ?? error}`)
  await page.screenshot({ path: `${shots}/e2e-error.png`, fullPage: true }).catch(() => {})
} finally {
  await browser.close()
}

console.log(results.join('\n'))
console.log(`\n${results.length - failures}/${results.length} checks passed`)
process.exit(failures ? 1 : 0)

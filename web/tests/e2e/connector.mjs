/**
 * Connector centre page check against the real served bundle + backend:
 *   - real MCP initialize with clientInfo allocates a session and attributes
 *     later tools/call records; a call without the session header stays
 *     unattributed;
 *   - the page shows real MCP sessions, calls and never claims to store AI chats;
 *   - HTTP transport selection drives a real HTTP verify handshake;
 *   - invite generation uses the actual served port and yields a real download.
 *
 *   node tests/e2e/connector.mjs http://127.0.0.1:8772
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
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

async function apiRaw(path, method = 'GET', body, headers = {}) {
  const response = await fetch(`${base}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', ...headers },
    body: method === 'GET' ? undefined : JSON.stringify(body ?? {}),
  })
  if (!response.ok) throw new Error(`${method} ${path} -> ${response.status}`)
  const json = response.status === 204 ? null : await response.json()
  return { json, headers: response.headers }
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
const verifyRequests = []
const callRequests = []
page.on('pageerror', (error) => consoleErrors.push(String(error)))
page.on('console', (message) => {
  if (message.type() === 'error') consoleErrors.push(message.text())
})
page.on('request', (request) => {
  if (request.url().includes('/api/connectors/verify')) {
    verifyRequests.push(request.postData() || '{}')
  }
  if (request.method() === 'GET' && request.url().includes('/api/connector/calls')) {
    callRequests.push(request.url())
  }
})

try {
  // 1) backend contract
  const connectors = await api('/api/connectors')
  check('connectors list has workbuddy', connectors.connectors?.some?.((c) => c.connector_id === 'workbuddy'))
  check('connectors demo=false', connectors.demo === false)
  const discovery = await api('/api/mcp')
  const discoveryNames = discovery.tools?.map?.((t) => t.name) ?? []
  check('mcp discovery exposes scan tool', discoveryNames.includes('openproof_scan'))
  check('mcp discovery exposes readonly tools',
    ['openproof_task_list', 'openproof_task_get', 'openproof_governance_timeline']
      .every((name) => discoveryNames.includes(name)),
    JSON.stringify(discoveryNames))
  check('mcp discovery demo=false', discovery.demo === false)

  // 2) create a real subject, a real MCP session and real tools/call records
  const subject = `${shots}/connector-subject`
  mkdirSync(subject, { recursive: true })
  writeFileSync(`${subject}/app.py`, "# TODO: verify me\nprint('hello')\n", 'utf-8')

  const initialized = await apiRaw('/api/mcp', 'POST', {
    jsonrpc: '2.0', id: 1, method: 'initialize',
    params: { clientInfo: { name: 'WorkBuddy', version: 'e2e-2.0' } },
  })
  const sessionId = initialized.headers.get('mcp-session-id') || ''
  check('initialize returns real session id', /^mcp-[0-9a-f]{24}$/.test(sessionId), sessionId)
  await apiRaw('/api/mcp', 'POST', {
    jsonrpc: '2.0', method: 'notifications/initialized', params: {},
  }, { 'Mcp-Session-Id': sessionId })

  const called = await apiRaw('/api/mcp', 'POST', {
    jsonrpc: '2.0', id: 2, method: 'tools/call',
    params: { name: 'openproof_scan', arguments: { subject } },
  }, { 'Mcp-Session-Id': sessionId })
  const callResult = called.json?.result?.structuredContent
  check('real mcp call has task id', Boolean(callResult?.task_id))
  check('real mcp call has evidence', Number(callResult?.evidence_ids?.length) >= 1)

  // A second real call without the session header must stay unattributed.
  await api('/api/mcp', 'POST', {
    jsonrpc: '2.0', id: 3, method: 'tools/call',
    params: { name: 'openproof_scan', arguments: { subject } },
  })

  const sessions = await api('/api/connector/sessions?limit=10')
  const sessionRecord = sessions.sessions?.find((s) => s.session_id === sessionId)
  check('session history reads real initialize', Boolean(sessionRecord), JSON.stringify(sessionRecord ?? null))
  check('session carries self-declared client',
    sessionRecord?.client_name === 'WorkBuddy' && sessionRecord?.client_version === 'e2e-2.0',
    JSON.stringify(sessionRecord ?? null))
  check('session counts attributed call', sessionRecord?.call_count === 1, sessionRecord?.call_count)

  const history = await api('/api/connector/calls?limit=10')
  const attributed = history.calls?.find?.((c) => c.task_id === callResult?.task_id)
  check('call history attributes session', attributed?.session_id === sessionId, attributed?.session_id)
  check('call history carries client info',
    attributed?.client_name === 'WorkBuddy' && attributed?.client_version === 'e2e-2.0',
    JSON.stringify(attributed ?? null))
  const record = history.calls?.find?.((c) => c.tool === 'openproof_scan' && c.client_name === 'unattributed')
  check('call without session header stays unattributed', Boolean(record?.task_id), JSON.stringify(record ?? null))
  check('call history marks transport', attributed?.transport === 'streamable_http', attributed?.transport)

  // 2b) read-only MCP tools over the same real session: real data, N/A verdict,
  // zero evidence on the call itself, real error for a missing task id.
  const listRes = await apiRaw('/api/mcp', 'POST', {
    jsonrpc: '2.0', id: 4, method: 'tools/call',
    params: { name: 'openproof_task_list', arguments: { limit: 5 } },
  }, { 'Mcp-Session-Id': sessionId })
  const listData = listRes.json?.result?.structuredContent
  check('task list read returns real task',
    listData?.verdict === 'N/A'
      && listData?.tasks?.some?.((t) => t.task_id === callResult?.task_id),
    JSON.stringify(listData ?? null).slice(0, 240))

  const getRes = await apiRaw('/api/mcp', 'POST', {
    jsonrpc: '2.0', id: 5, method: 'tools/call',
    params: { name: 'openproof_task_get', arguments: { task_id: callResult?.task_id } },
  }, { 'Mcp-Session-Id': sessionId })
  const getData = getRes.json?.result?.structuredContent
  check('task get read returns real evidence metadata',
    getData?.verdict === 'N/A'
      && getData?.task?.task_id === callResult?.task_id
      && getData?.evidence?.length >= 1
      && getData?.evidence?.[0]?.integrity === 'ok',
    JSON.stringify(getData ?? null).slice(0, 240))

  const timelineRes = await apiRaw('/api/mcp', 'POST', {
    jsonrpc: '2.0', id: 6, method: 'tools/call',
    params: { name: 'openproof_governance_timeline', arguments: { limit: 10 } },
  }, { 'Mcp-Session-Id': sessionId })
  const timelineData = timelineRes.json?.result?.structuredContent
  check('governance timeline read returns real nodes',
    timelineData?.verdict === 'N/A'
      && Array.isArray(timelineData?.nodes)
      && Number(timelineData?.total) >= 1,
    JSON.stringify(timelineData ?? null).slice(0, 240))

  const missingRes = await apiRaw('/api/mcp', 'POST', {
    jsonrpc: '2.0', id: 7, method: 'tools/call',
    params: { name: 'openproof_task_get', arguments: { task_id: 't-missing-e2e' } },
  }, { 'Mcp-Session-Id': sessionId })
  check('task get missing id is real error', missingRes.json?.result?.isError === true)

  const readonlyHistory = await api('/api/connector/calls?limit=20')
  for (const tool of ['openproof_task_list', 'openproof_task_get', 'openproof_governance_timeline']) {
    const records = readonlyHistory.calls?.filter?.((c) => c.tool === tool) ?? []
    check(`readonly ${tool} recorded as N/A with session source`,
      records.length > 0 && records.every((c) => c.verdict === 'N/A'
        && c.evidence_count === 0
        && c.session_id === sessionId
        && c.call_source === 'mcp_jsonrpc_tools_call'
        && c.client_name === 'WorkBuddy'
        && c.transport === 'streamable_http'),
      JSON.stringify(records).slice(0, 300))
  }

  // 3) page renders real connector card, sessions and calls, no fabricated transcript
  await page.goto(`${base}/connectors`, { waitUntil: 'domcontentloaded' })
  await page.getByText('连接器中心').first().waitFor({ timeout: 10000 })
  const bodyText = await page.locator('body').innerText()
  check('workbuddy card rendered', /WorkBuddy/.test(bodyText))
  check('mcp tool shown on page', /openproof_scan/.test(bodyText))
  check('readonly tools shown on page',
    ['openproof_task_list', 'openproof_task_get', 'openproof_governance_timeline']
      .every((name) => bodyText.includes(name)),
    bodyText.slice(0, 400))
  check('no demo badge', !/界面示例|界面预览|demo chip/i.test(bodyText))
  check('no fake transcript claim', !/对话记录已同步|transcript.*synced/i.test(bodyText))
  await page.locator('#mcp-sessions').waitFor({ timeout: 10000 })
  const sessionsText = await page.locator('#mcp-sessions').innerText()
  check('page shows real session record', sessionsText.includes(sessionId.slice(0, 12)), sessionsText.slice(0, 240))
  check('page shows session client and transport',
    /WorkBuddy/.test(sessionsText) && /streamable_http/.test(sessionsText), sessionsText.slice(0, 240))
  await page.locator('#mcp-calls').waitFor({ timeout: 10000 })
  const callsText = await page.locator('#mcp-calls').innerText()
  check('page shows real call record', callsText.includes(callResult?.task_id ?? '__none__'), callsText.slice(0, 260))
  check('page shows call session attribution',
    callsText.includes(sessionId.slice(0, 12)) && /WorkBuddy/.test(callsText), callsText.slice(0, 260))
  check('page shows readonly tool calls',
    ['openproof_task_list', 'openproof_task_get', 'openproof_governance_timeline']
      .every((name) => callsText.includes(name)),
    callsText.slice(0, 320))
  check('page shows call source value', /mcp_jsonrpc_tools_call/.test(callsText), callsText.slice(0, 320))
  check('page marks unattributed client', /未标注来源|Unattributed/.test(callsText), callsText.slice(0, 260))

  // The source column shows call_source, never the client name again.
  const callRows = page.locator('#mcp-calls tbody tr')
  const rowCount = await callRows.count()
  let sourceColumnOk = rowCount > 0
  for (let index = 0; index < rowCount; index += 1) {
    const cells = callRows.nth(index).locator('td')
    const count = await cells.count()
    const sourceCell = count > 6 ? (await cells.nth(6).innerText()).trim() : ''
    if (!sourceCell || /WorkBuddy/.test(sourceCell)
      || !(sourceCell.includes('mcp_jsonrpc_tools_call') || /未标注来源|Unattributed/.test(sourceCell))) {
      sourceColumnOk = false
    }
  }
  check('calls table source column shows call_source not client', sourceColumnOk)

  // 3b) manual refresh re-reads the canonical call history; a newer call lands first
  const refreshButton = page.locator('#calls-refresh')
  await refreshButton.waitFor({ timeout: 10000 })
  check('refresh button visible', await refreshButton.isVisible())
  const beforeRefresh = callRequests.length
  const second = await api('/api/mcp', 'POST', {
    jsonrpc: '2.0', id: 2, method: 'tools/call',
    params: { name: 'openproof_scan', arguments: { subject } },
  })
  const secondTask = second?.result?.structuredContent?.task_id
  check('second real mcp call has task id', Boolean(secondTask))
  await refreshButton.click()
  await page.waitForFunction((tid) => {
    const el = document.querySelector('#mcp-calls')
    return Boolean(el && tid && el.innerText.includes(tid))
  }, secondTask, { timeout: 20000 })
  check('refresh triggers real calls request', callRequests.length > beforeRefresh,
    `${beforeRefresh} -> ${callRequests.length}`)
  const refreshedText = await page.locator('#mcp-calls').innerText()
  const newestAt = refreshedText.indexOf(secondTask ?? '__none__')
  const olderAt = refreshedText.indexOf(callResult?.task_id ?? '__none__')
  check('refreshed view puts newest call first', newestAt >= 0 && olderAt >= 0 && newestAt < olderAt,
    refreshedText.slice(0, 240))

  // 4) HTTP transport selection drives an HTTP verify handshake
  await page.getByRole('button', { name: 'Streamable HTTP' }).first().click()
  await page.getByRole('button', { name: /验证连接/ }).first().click()
  await page.locator('#connector-status').waitFor({ timeout: 20000 })
  const statusText = await page.locator('#connector-status').innerText()
  check('verify shows connected', /已连接|Connected/.test(statusText), statusText)
  check('verify uses http transport', /streamable_http/.test(statusText), statusText)
  const verifyBodies = verifyRequests.map((raw) => { try { return JSON.parse(raw) } catch { return {} } })
  check('verify request carries http transport',
    verifyBodies.some((body) => body.transport === 'streamable_http'),
    JSON.stringify(verifyBodies))

  // 5) generate invite + real download on the actual served port
  await page.getByRole('button', { name: /生成连接包/ }).first().click()
  await page.getByRole('button', { name: /下载连接包/ }).first().waitFor({ timeout: 20000 })
  const downloadPromise = page.waitForEvent('download', { timeout: 20000 })
  await page.getByRole('button', { name: /下载连接包/ }).first().click()
  const download = await downloadPromise
  check('download filename', /openproof-workbuddy-invite\.md/.test(download.suggestedFilename()))
  const saved = `${shots}/openproof-workbuddy-invite.md`
  await download.saveAs(saved)
  const md = readFileSync(saved, 'utf-8')
  const currentPort = new URL(base).port || '80'
  const healthMatch = md.match(/健康检查：GET http:\/\/[^/\s:]+:(\d+)\/api\/health/)
  check('invite port matches current service', healthMatch?.[1] === currentPort,
    `${healthMatch?.[1]} != ${currentPort}`)
  const jsonMatch = md.match(/```json\s*([\s\S]*?)```/)
  let parsed = null
  try { parsed = JSON.parse(jsonMatch?.[1] ?? '') } catch { /* checked below */ }
  check('invite mcp config parseable', Boolean(parsed?.mcpServers?.openproof))
  check('invite http config uses current port',
    parsed?.mcpServers?.openproof?.url === `${base}/api/mcp`,
    parsed?.mcpServers?.openproof?.url)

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

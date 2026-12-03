// Runs stream server-sent events from a POST (or a GET for replays), so we read the body ourselves.
async function stream(path, init, onEvent) {
  const res = await fetch(path, init)
  if (!res.ok || !res.body) {
    const data = await res.json().catch(() => ({}))
    throw new Error(data.detail || `The run didn't start (${res.status})`)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let cut
    while ((cut = buffer.indexOf('\n\n')) >= 0) {
      const chunk = buffer.slice(0, cut)
      buffer = buffer.slice(cut + 2)
      const line = chunk.split('\n').find((l) => l.startsWith('data: '))
      if (line) onEvent(JSON.parse(line.slice(6)))
    }
  }
}

async function post(path, body) {
  const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${res.status})`)
  return data
}

export const health = () => fetch('/api/health').then((r) => r.json()).catch(() => ({}))
export const readSite = (url) => post('/api/profile', { url })
export const runAnalysis = (body, onEvent) =>
  stream('/api/run', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }, onEvent)
export const replay = (runId, onEvent) => stream(`/api/replay/${runId}`, {}, onEvent)
export const act = (runId, index) => post('/api/act', { run_id: runId, index })
export const watch = (runId) => post('/api/watch', { run_id: runId })
export const watchFeed = (runId) => fetch(`/api/watch/${runId}`).then((r) => r.json())
export const sales = (runId) => fetch(`/api/sales/${runId}`).then((r) => r.json())
export const askClaus = (runId, message, history) => post('/api/ask', { run_id: runId, message, history })
export const agentDo = (runId, action) => post('/api/agent/do', { run_id: runId, action })
export const briefing = (runId) => fetch(`/api/watch/${runId}/briefing`).then((r) => r.json())

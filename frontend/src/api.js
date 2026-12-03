// Runs stream server-sent events from a POST (or a GET for replays), so we read the body ourselves.
async function stream(path, init, onEvent) {
  const res = await fetch(path, init)
  if (!res.ok || !res.body) {
    const data = await res.json().catch(() => ({}))
    throw new Error(typeof data.detail === 'string' ? data.detail : "The report didn't start. Please try again.")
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

// Watch is paid per browser: a random id kept here says who the subscriber is. A private
// window or another browser gets its own id, so it has to subscribe on its own.
function subscriber() {
  let id = localStorage.getItem('precedent-subscriber')
  if (!/^[a-f0-9]{32}$/.test(id || '')) {
    id = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join('')
    localStorage.setItem('precedent-subscriber', id)
  }
  return id
}
const who = () => ({ 'X-Precedent-Subscriber': subscriber() })

async function post(path, body) {
  const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', ...who() }, body: JSON.stringify(body) })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Something went wrong. Please try again.')
  return data
}

export const health = () => fetch('/api/health').then((r) => r.json()).catch(() => ({}))
export const readSite = (url) => post('/api/profile', { url })
export const runAnalysis = (body, onEvent) =>
  stream('/api/run', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }, onEvent)
export const replay = (runId, onEvent) => stream(`/api/replay/${runId}`, {}, onEvent)
export const act = (runId, index) => post('/api/act', { run_id: runId, index })
export const watch = (runId) => post('/api/watch', { run_id: runId })
export const watchFeed = (runId) => fetch(`/api/watch/${runId}`, { headers: who() }).then((r) => r.json())
export const getRun = (runId) => fetch(`/api/runs/${runId}`).then((r) => (r.ok ? r.json() : null))
export const verifyWatch = (runId, checkoutId) => post('/api/watch/verify', { run_id: runId, checkout_id: checkoutId })
export const portal = (runId) => fetch(`/api/watch/${runId}/portal`, { headers: who() }).then((r) => r.json())
export const myMoves = (runId) => fetch(`/api/actions/${runId}`).then((r) => r.json())
export const findCompetitor = (draftId, query) => post('/api/competitor', { draft_id: draftId, query })
export const briefing = (runId) => fetch(`/api/watch/${runId}/briefing`, { headers: who() }).then((r) => r.json())

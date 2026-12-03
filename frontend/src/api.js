// The run is a POST that streams server-sent events, so we read the body ourselves.
export async function streamRun(brief, onEvent) {
  const res = await fetch('/api/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(brief),
  })
  if (!res.ok || !res.body) throw new Error(`The run didn't start (${res.status})`)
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
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`)
  return data
}

export const wrapGift = (runId) => post('/api/gift/wrap', { run_id: runId })
export const demoOpen = (runId) => post('/api/gift/demo-open', { run_id: runId })
export const giftStats = (runId) => fetch(`/api/gift/${runId}`).then((r) => r.json())
export const health = () => fetch('/api/health').then((r) => r.json()).catch(() => ({}))

const key = 'campusgpt.token'
const origin = (import.meta.env.VITE_API_URL || '').trim().replace(/\/(api\/?)?$/, '')
const apiBase = origin + '/api'
export const getToken = () => sessionStorage.getItem(key)
export function setToken(value) {
  if (value) sessionStorage.setItem(key, value)
  else sessionStorage.removeItem(key)
}

export async function request(path, { body, method, signal, raw } = {}) {
  const headers = {}
  const token = getToken()
  if (token) headers.Authorization = 'Bearer ' + token
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(body)
  }
  let response
  try {
    response = await fetch(apiBase + path, {
      method: method || (body ? 'POST' : 'GET'),
      body,
      headers,
      signal,
      cache: 'no-store',
    })
  } catch (err) {
    if (err.name === 'AbortError') throw err
    throw new Error('Could not reach CampusGPT. Check your connection and try again.')
  }
  if (!response.ok) {
    if (response.status === 401 && token && getToken() === token) {
      setToken(null)
      window.dispatchEvent(new Event('signed-out'))
    }
    const { detail } = await response.json().catch(() => ({}))
    const message = Array.isArray(detail)
      ? detail.map((e) => String(e.loc.at(-1)).replaceAll('_', ' ') + ' — ' + e.msg).join('. ')
      : detail
    throw new Error(message || 'The server is unavailable. Please try again.')
  }
  return raw ? response : response.json()
}

export async function list(path, signal) {
  const records = []
  while (true) {
    const page = await request(path + '?limit=100&offset=' + records.length, { signal })
    records.push(...page)
    if (page.length < 100) return records
  }
}

export async function streamAnswer(body, signal, onEvent) {
  const res = await request('/student/query', { body, signal, raw: true })
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) throw new Error('The response ended early. Please try again.')
      buffer += value
      const blocks = buffer.split(/\r?\n\r?\n/)
      buffer = blocks.pop()
      for (const block of blocks) {
        if (!block.startsWith('data:')) continue
        const event = JSON.parse(block.slice(5))
        if (event.step === 'error') throw new Error(event.message)
        if (event.step === 'final') return event
        onEvent(event)
      }
    }
  } finally {
    await reader.cancel()
  }
}

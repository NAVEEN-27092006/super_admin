// The Vercel rewrite keeps the backend's Strict session cookie first-party.
const render = 'https://super-admin-dlu4.onrender.com/api'
const local = ['localhost','127.0.0.1'].includes(location.hostname) && location.protocol === 'http:'
const defaultBase = local ? 'http://'+location.hostname+':8002/api' :
  location.protocol === 'https:' ? '/api' : render
const base = (window.API_BASE_URL || defaultBase).replace(/\/$/, '')
let bearer = ''
let generation = 0
let timer

export function endSession() {
  clearTimeout(timer)
  generation++
  bearer = ''
  window.dispatchEvent(new Event('admin-logout'))
}

export async function login(data, employee = false) {
  const result = await request(employee ? 'employee/login' : 'auth/login', 'POST', data)
  if (!result?.expires_in) throw Error('Unexpected login response')
  generation++
  bearer = result.token || ''
  clearTimeout(timer)
  timer = setTimeout(endSession, result.expires_in * 1000)
}

export async function request(path, method = 'GET', data) {
  const current = generation
  const headers = {}
  if (bearer) headers.Authorization = 'Bearer ' + bearer
  if (data !== undefined) headers['Content-Type'] = 'application/json'
  let response
  for (let attempt = 0; attempt < 2; attempt++) {
    if (current !== generation) throw Error('Session changed.')
    try {
      response = await fetch(base + '/' + path, {
        method, headers, credentials:'include', redirect:'error', cache:'no-store',
        signal:AbortSignal.timeout(60000), body:JSON.stringify(data)
      })
    } catch {
      if (method !== 'GET') throw Error('No response. Check the current state before trying again.')
      if (attempt) throw Error('Cannot reach the API. Check your connection and refresh.')
    }
    if (method !== 'GET' || attempt || (response && ![502,503,504].includes(response.status))) break
    await new Promise(resolve => setTimeout(resolve, 600))
  }
  if (current !== generation) throw Error('Session changed.')
  if (response.status === 401 && !['auth/login','employee/login','auth/session','auth/change-password'].includes(path)) endSession()
  if (response.status === 204) return
  const result = await response.json().catch(() => {
    throw Error(response.status >= 500 ? 'Service unavailable.' : 'Unexpected server response.')
  })
  if (!response.ok) {
    const detail = result?.detail
    const message = Array.isArray(detail) ? detail.map(d => d.loc.slice(1).join(' ')+' '+d.msg).join(', ') : detail
    throw Object.assign(Error(message || 'Request failed ('+response.status+')'), {status:response.status})
  }
  return result
}

export async function load() {
  const keys = ['resources','dashboard','groups','employees','invitations']
  return Object.fromEntries(await Promise.all(keys.map(async key => [key, await request(key)])))
}

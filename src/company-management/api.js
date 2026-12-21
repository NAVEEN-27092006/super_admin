const base = (import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000/api' : '')).replace(/\/$/, '')

export async function request(path, method='GET', data) {
  if (import.meta.env.PROD && !/^https:\/\/[\w.-]+(:\d+)?\/api$/.test(base))
    throw Error('Configure an HTTPS API URL before publishing.')
  let response
  try {
    response = await fetch(base + '/' + path, {
      method, signal: AbortSignal.timeout(20000),
      ...(data === undefined ? {} : {headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
    })
  } catch {
    throw Error('Cannot reach the API. Check the server and connection, then refresh.')
  }
  if (response.status === 204) return
  const result = await response.json().catch(() => {throw Error('Unexpected server response')})
  if (!response.ok) {
    const detail = result.detail
    throw Error(Array.isArray(detail) ? detail.map(d=>d.loc.slice(1).join(' ')+' '+d.msg).join(', ') :
      detail || 'Request failed ('+response.status+')')
  }
  return result
}

export async function load() {
  const keys = ['resources','dashboard','groups','employees','invitations']
  const data = await Promise.all(keys.map(key=>request(key)))
  return Object.fromEntries(keys.map((key,i)=>[key,data[i]]))
}

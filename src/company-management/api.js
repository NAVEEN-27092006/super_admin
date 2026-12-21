const base = (import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000/api' : '')).replace(/\/$/, '')

let token = ''
let expiry
export const demo = import.meta.env.DEV && import.meta.env.VITE_LOCAL_DEMO === 'true'

function clearLogin(){
  clearTimeout(expiry)
  token = ''
  if(typeof window !== 'undefined') window.dispatchEvent(new Event('admin-logout'))
}

export async function login(username, password){
  const result = await request('auth/login','POST',{username,password})
  if(!result?.token) throw Error('Unexpected login response')
  token = result.token
  clearTimeout(expiry)
  expiry = setTimeout(clearLogin, result.expires_in * 1000)
}

export async function logout(){
  const pending = request('auth/logout','POST')
  clearLogin()
  await pending
}

export async function request(path, method='GET', data) {
  if (import.meta.env.PROD && !/^https:\/\/[\w.-]+(:\d+)?\/api$/.test(base))
    throw Error('Configure an HTTPS API URL before publishing.')
  const current = token
  let response
  // Retry a transient gateway error once. Writes may have committed before the reply was lost.
  for (let attempt=0; attempt<2; attempt++) {
    try {
      response = await fetch(base + '/' + path, {
        method, redirect:'error', cache:'no-store', signal: AbortSignal.timeout(60000),
        headers:{...(current ? {Authorization:'Bearer '+current} : {}),
                 ...(data === undefined ? {} : {'Content-Type':'application/json'})},
        body:JSON.stringify(data)
      })
    } catch {
      throw Error(method==='GET' ? 'Cannot reach the API. Check the server and connection, then refresh.'
        : 'No response from the server. Check the current state before trying again.')
    }
    if (method!=='GET' || attempt || ![502,503,504].includes(response.status)) break
    await new Promise(resolve=>setTimeout(resolve,600))
    if (current!==token) throw Error('Session changed. Refresh to continue.')
  }
  if(response.status===401 && current && current===token) clearLogin()
  if (response.status === 204) return
  const result = await response.json().catch(() => {
    throw Error(response.status>=500?'Service unavailable. Try again shortly.':'Unexpected server response')
  })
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

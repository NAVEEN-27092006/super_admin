// Keep the HttpOnly cookie first-party through Vercel's /api rewrite.
const base = typeof window!=='undefined' && !demoMode() ? '/api' :
  (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api').replace(/\/$/, '')

function demoMode(){return import.meta.env.DEV && import.meta.env.VITE_LOCAL_DEMO === 'true'}

let token = ''
let expiry
export const demo = demoMode()

function clearLogin(){
  clearTimeout(expiry)
  token = ''
  if(typeof window !== 'undefined') window.dispatchEvent(new Event('admin-logout'))
}

export async function login(username, password, remember_me=false){
  const result = await request('auth/login','POST',{username,password,remember_me})
  if(!result?.expires_in) throw Error('Unexpected login response')
  token = typeof window==='undefined' ? result.token : ''
  clearTimeout(expiry)
  expiry = setTimeout(clearLogin, result.expires_in * 1000)
}

export async function logout(all=false){
  await request(all?'auth/logout-all':'auth/logout','POST')
  clearLogin()
}

export async function request(path, method='GET', data) {
  const current = token
  let response
  // Retry a transient gateway error once. Writes may have committed before the reply was lost.
  for (let attempt=0; attempt<2; attempt++) {
    try {
      response = await fetch(base + '/' + path, {
        method, credentials:'include', redirect:'error', cache:'no-store', signal: AbortSignal.timeout(60000),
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
  if(response.status===401 && path!=='auth/login' && current===token) clearLogin()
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

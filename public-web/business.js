import {request} from './api.js'
import {el,box,button,form,field,message} from './ui.js'

function json(value) {
  return el('pre',JSON.stringify(value,null,2))
}

function parameters(raw) {
  if (!raw) return []
  if (Array.isArray(raw)) return raw.map(p => typeof p === 'string' ? p : p?.name).filter(Boolean)
  return typeof raw === 'object' ? Object.keys(raw.properties || raw) : []
}

function objectValue(text,label) {
  const value = JSON.parse(text || '{}')
  if (!value || Array.isArray(value) || typeof value !== 'object') throw Error(label+' must be a JSON object.')
  return value
}

function methodBadge(method) {
  const badge = el('span',method)
  badge.className = 'http-method'
  badge.dataset.method = method
  return badge
}

function responsePanel() {
  const badge = el('span','Ready')
  badge.className = 'response-code'
  badge.setAttribute('role','status')
  const output = el('pre','Execute an operation to see its response.')
  const copy = button('Copy JSON',async () => {
    const text = output.textContent
    try {
      await navigator.clipboard.writeText(text)
      if (output.textContent === text) copy.textContent = 'Copied'
    } catch {
      const range = document.createRange()
      range.selectNodeContents(output)
      const selection = window.getSelection()
      selection.removeAllRanges()
      selection.addRange(range)
      copy.textContent = 'Copy manually'
    }
  },null,'plain')
  copy.disabled = true
  const view = el('section',box('response-head',el('h3','Live Response'),badge,copy),output)
  function show(label,value,code) {
    const phrases = {200:'OK',201:'Created',202:'Accepted',204:'No Content',400:'Bad Request',
      401:'Unauthorized',403:'Forbidden',404:'Not Found',409:'Conflict',422:'Unprocessable Content',
      429:'Too Many Requests',500:'Internal Server Error',502:'Bad Gateway',503:'Service Unavailable',504:'Gateway Timeout'}
    const status = Number(code)
    badge.textContent = Number.isInteger(status) && status >= 100 && status < 600
      ? [status,phrases[status]].filter(Boolean).join(' ') : label
    badge.dataset.state = label === 'Error' || status >= 400 ? 'error' : label
    copy.disabled = value === undefined
    copy.textContent = 'Copy JSON'
    output.textContent = copy.disabled ? 'Waiting for response…' : JSON.stringify(value,null,2)
  }
  return {view,show}
}

function editor(endpoint) {
  const title = endpoint.method+' '+endpoint.path
  const pathNames = new Set([...parameters(endpoint.path_parameters),
    ...Array.from(endpoint.path.matchAll(/\{([^}]+)\}/g),m => m[1])])
  const response = responsePanel()
  const feedback = el('div')
  const submit = button('Execute',null,'next')
  const options = {rows:4,spellcheck:false,autocomplete:'off'}
  const controls = form(async values => {
    if (submit.disabled) return
    feedback.replaceChildren()
    try {
      const path_parameters = objectValue(values.path,'Path parameters')
      const query_parameters = objectValue(values.query,'Query parameters')
      const request_body = JSON.parse(values.body?.trim() || 'null')
      for (const key of pathNames) {
        if (!Object.hasOwn(path_parameters,key) || path_parameters[key] == null || path_parameters[key] === '') {
          throw Error('Provide a value for '+key+'.')
        }
      }
      if (!['GET','HEAD','OPTIONS'].includes(endpoint.method) && !confirm('Execute '+title+'? This may change data.')) return
      submit.disabled = true
      response.show('Executing')
      const result = await request('business/execute/'+encodeURIComponent(endpoint.id),'POST',
        {path_parameters,query_parameters,request_body})
      response.show('Completed',result ?? null,result?.status_code ?? result?.http_status ?? result?.status)
    } catch (error) {
      if (submit.disabled) response.show('Error',{error:error.message},error.status)
      else feedback.replaceChildren(message(error instanceof SyntaxError ? 'Check the JSON in each field.' : error.message,'alert'))
    } finally {
      submit.disabled = false
    }
  },el('h3','Execute Operation'),box('endpoint-title',methodBadge(endpoint.method),el('code',endpoint.path)),
    el('details',el('summary','Endpoint ID, parameters and request schema'),json(endpoint)),
    box('parameter-pair',field('Path Parameters (JSON)','path',JSON.stringify(Object.fromEntries([...pathNames].map(k=>[k,''])),null,2),'textarea',options),
      field('Query Parameters (JSON)','query','{}','textarea',options)),
    endpoint.method !== 'GET' && field('Request Body (JSON)','body','null','textarea',options),submit,feedback)
  return box('execution',controls,response.view)
}

function explorer(endpoints,catalog) {
  const names = new Map()
  for (const [resource,operations] of Object.entries(catalog)) {
    for (const op of operations) names.set(op,resource)
  }
  const groups = new Map()
  for (const item of endpoints) {
    const name = names.get(item.method+' '+item.path) ||
      item.path.split('/').find(part => part && !/^(api|v\d+|\{.*\})$/i.test(part)) || 'Root'
    if (!groups.has(name)) groups.set(name,[])
    groups.get(name).push(item)
  }
  const search = el('input')
  search.type = 'search'
  search.placeholder = 'Search resources'
  search.setAttribute('aria-label',search.placeholder)
  const results = box('resource-list')
  const sidebar = el('section',el('h3','API Resources'),search,results)
  const pills = box('operation-pills')
  const panel = box('operation-editor')
  let active
  function choose(name) {
    if (active === name) return
    active = name
    filter()
    const items = groups.get(name)
    function select(item) {
      for (const [index,pill] of Array.from(pills.children).entries()) {
        pill.setAttribute('aria-pressed',String(items[index] === item))
      }
      panel.replaceChildren(editor(item))
    }
    pills.replaceChildren(...items.map(item => {
      const pill = button([methodBadge(item.method),el('code',item.path)],() => {
        if (pill.getAttribute('aria-pressed') !== 'true') select(item)
      },null,'plain')
      return pill
    }))
    select(items[0])
  }
  function filter() {
    const query = search.value.trim().toLowerCase()
    const rows = []
    for (const [name,items] of groups) {
      if (!name.toLowerCase().includes(query)) continue
      const row = button([el('span',name),el('small',items.length)],() => choose(name),null,'plain')
      row.setAttribute('aria-pressed',String(active === name))
      rows.push(row)
    }
    results.replaceChildren(...rows.length ? rows : [message('No matching resources.')])
  }
  search.oninput = filter
  choose(groups.keys().next().value)
  return box('operation-layout',sidebar,box('operation-main',el('section',el('h3','Approved Operations'),pills),panel))
}

export function business({employee=false,data}={}) {
  const list = el('div',message('Loading approved endpoints…'))
  const view = box('business',employee && el('h2','Business Operations'),list)
  request('business/operations').then(endpoints => {
    if (!endpoints.length) return list.replaceChildren(message('No executable endpoints assigned.'))
    list.replaceChildren(explorer(endpoints,data?.resources?.resources ?? {}))
  }).catch(error => list.replaceChildren(message(error.message,'alert')))
  return view
}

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

function editor(endpoint) {
  const title = endpoint.method+' '+endpoint.path
  const pathNames = new Set([...parameters(endpoint.path_parameters),
    ...Array.from(endpoint.path.matchAll(/\{([^}]+)\}/g),m => m[1])])
  const output = el('div')
  output.setAttribute('aria-live','polite')
  const submit = button('Execute',null,'next')
  const options = {rows:4,spellcheck:false,autocomplete:'off'}
  return form(async values => {
    if (submit.disabled) return
    try {
      const path_parameters = objectValue(values.path,'Path parameters')
      const query_parameters = objectValue(values.query,'Query parameters')
      const request_body = JSON.parse(values.body.trim() || 'null')
      for (const key of pathNames) {
        if (!Object.hasOwn(path_parameters,key) || path_parameters[key] == null || path_parameters[key] === '') {
          throw Error('Provide a value for '+key+'.')
        }
      }
      if (!['GET','HEAD','OPTIONS'].includes(endpoint.method) && !confirm('Execute '+title+'? This may change data.')) return
      submit.disabled = true
      output.replaceChildren(message('Executing…'))
      const result = await request('business/execute/'+encodeURIComponent(endpoint.id),'POST',
        {path_parameters,query_parameters,request_body})
      output.replaceChildren(el('h3','Response'),json(result ?? null))
    } catch (error) {
      output.replaceChildren(message(error instanceof SyntaxError ? 'Check the JSON in each field.' : error.message,'alert'))
    } finally {
      submit.disabled = false
    }
  },el('h3',title),el('details',el('summary','Endpoint ID, parameters and request schema'),json(endpoint)),
    box('grid',field('Path parameters (JSON)','path',JSON.stringify(Object.fromEntries([...pathNames].map(k=>[k,''])),null,2),'textarea',options),
      field('Query parameters (JSON)','query','{}','textarea',options)),
    field('Request body (JSON)','body','null','textarea',options),submit,output)
}

export function business({employee=false}={}) {
  const list = el('div',message('Loading approved endpoints…'))
  const view = box('business',employee && el('h2','Business Operations'),list)
  request('business/operations').then(endpoints => {
    if (!endpoints.length) return list.replaceChildren(message('No executable endpoints assigned.'))
    const select = el('select')
    for (const item of endpoints) select.add(new Option(item.method+' '+item.path,item.id))
    const panel = el('div')
    const render = () => panel.replaceChildren(editor(endpoints[select.selectedIndex]))
    select.onchange = render
    list.replaceChildren(el('label','Approved endpoint',select),panel)
    render()
  }).catch(error => list.replaceChildren(message(error.message,'alert')))
  return view
}

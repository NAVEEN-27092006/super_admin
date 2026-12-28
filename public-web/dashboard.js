import {request} from './api.js'
import {el,box,button,form,field,select,table,message,icon,identity} from './ui.js'

const themes = ['slate','midnight','emerald','sunset']
const last = 'cm:appearance'
const key = c => last+':'+(c.company_id ?? c.id ?? JSON.stringify([c.name,c.email]))
const root = document.documentElement

export function applyTheme(company,choice) {
  let value = choice
  try {
    value ||= localStorage.getItem(company ? key(company) : last)
    if (themes.includes(value)) {
      localStorage.setItem(last,value)
      if (company) localStorage.setItem(key(company),value)
    }
  } catch { /* Storage may be unavailable in private browsing. */ }
  root.dataset.theme = themes.includes(value) ? value : 'slate'
  for (const b of document.querySelectorAll('.swatches button, .dots button')) {
    const selected = b.dataset.theme === root.dataset.theme
    b.setAttribute('aria-pressed',String(selected))
    b.querySelector('svg')?.remove()
    if (selected && !b.closest('.dots')) b.append(icon('check'))
  }
}

export function toggle(company) {
  return box('dots',themes.map(name => {
    const b = button('',() => applyTheme(company,name))
    b.title = name+' theme'
    b.dataset.theme = name
    b.setAttribute('aria-label',b.title)
    b.setAttribute('aria-pressed',String(root.dataset.theme === name))
    return b
  }))
}

export function settings({data,save,go,logout}) {
  const c = data.dashboard.company
  const swatches = box('swatches',themes.map(name => {
    const b = button(name,() => applyTheme(c,name))
    b.dataset.theme = name
    b.prepend(Object.assign(el('span'),{className:'swatch'}))
    return b
  }))
  swatches.setAttribute('role','group')
  swatches.setAttribute('aria-label','Company theme')
  return el('div',box('line',button('Change password',() => go('change-password'),'settings'),
    button('Sign out everywhere',() => logout(true),'logout','plain')),
    form(values => save('settings','PUT',values),el('h3','Appearance'),swatches,
      box('grid',field('Company name','name',c.name,'text',{required:true,maxLength:120}),
        field('Contact email','email',c.email,'email',{required:true}),
        field('Address','address',c.address,'text',{maxLength:500}),
        field('Logo reference','logo',c.logo,'text',{maxLength:500}),
        field('Description','description',c.description,'textarea',{maxLength:2000}),
        select('Date format','date_format',[['ISO','YYYY-MM-DD'],['UK','DD/MM/YYYY'],['US','MM/DD/YYYY']],c.date_format)),
      el('p','Subscription · Business, monthly (mock)'),button('Save settings',null,'save')))
}

export function dashboard({data,go}) {
  const d = data.dashboard, c = d.company
  const stats = [['Employees',d.employees,'employees'],['Active employees',d.active,'employees'],
    ['Groups',d.groups,'groups'],['Pending invitations',d.pending,'invitations']]
  const welcome = box('welcome',box('intro',el('small','Welcome back'),identity(c.name)),
    box('actions',button('Invite employee',() => go('invitations'),'add'),
      button('View groups',() => go('groups'),'groups')))
  return el('div',welcome,el('section',el('h2',c.name),el('p',c.description),[c.email,c.address].filter(Boolean).join(' · ')),
    box('stats',stats.map(([label,count,target]) => {
      const b = button(el('span',label),() => go(target),target)
      b.append(el('strong',count))
      if (target !== 'groups') {
        const invites = target === 'invitations'
        const total = invites ? data.invitations.length : d.employees
        const part = invites ? d.pending : d.active
        const bar = box('meter',el('i'))
        bar.firstChild.style.width = (total ? 100*part/total : 0)+'%'
        b.append(box('breakdown',bar,el('small',invites ? part+' pending of '+total :
          d.active+' active / '+(total-d.active)+' inactive')))
      } else b.append(box('breakdown',el('small','Manage groups'),icon('next')))
      return b
    })),
    box('grid',el('section',el('h3','Connected apps · Mock'),'Inventory, Orders'),
      el('section',el('h3','Subscription · Mock'),'Business · Monthly')),
    el('h3','Recent administrative activity'),monitoring({data},true))
}

export function monitoring({data},recent = false) {
  const {employees,groups} = data
  const actions = ['register','verify-email','login','logout','logout-all','password-reset','password-changed',
    'list','read','create','update','delete','assign','permissions','accept','cancel','expire']
  const all = ['', 'All']
  const options = items => [all,...items.map(i => [i.id,i.name])]
  const label = (items,id) => items.find(i => i.id === id)?.name || id || '—'
  const results = el('div')
  const limit = recent ? 5 : 50
  let revision = 0
  const controls = box('line',select('Employee','employee',options(employees)),select('Group','group',options(groups)),
    select('Action','action',[all,...actions]),select('Status','status',[all,'success','denied','failed']),
    field('Date (UTC)','date','','date'),button('Clear',() => {
      for (const control of controls.querySelectorAll('[name]')) control.value = ''
      update()
    },null,'plain'))
  controls.onchange = () => update()

  async function update(offset = 0) {
    const current = ++revision
    const params = new URLSearchParams({limit,offset})
    for (const control of controls.querySelectorAll('[name]')) {
      if (control.value) params.set(control.name,control.value)
    }
    results.replaceChildren(message('Loading activity…'))
    try {
      const rows = await request('monitoring?'+params)
      if (revision !== current) return
      results.replaceChildren(table(['Actor','Employee','Groups','Operation','Status','UTC'],rows.map(r => [
        label(employees,r.actor_id),label(employees,r.employee_id),
        r.group_ids.map(id => label(groups,id)).join(', ') || '—',r.operation_id || r.action,r.status,
        r.created_at.slice(0,19).replace('T',' ')])))
      if (!recent) {
        const prev = button('Previous',() => update(offset-limit),'back')
        const next = button('Next',() => update(offset+limit),'next')
        prev.disabled = !offset
        next.disabled = rows.length < limit
        results.append(box('line',prev,next))
      }
    } catch (error) {
      if (revision === current) results.replaceChildren(message(error.message,'alert'))
    }
  }
  update()
  return el('div',!recent && controls,results)
}

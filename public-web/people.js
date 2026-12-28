import {el,box,button,form,field,select,choices,table,identity} from './ui.js'

const required = {required:true}
const nameOptions = {required:true,maxLength:120}
const summary = permissions => Object.entries(permissions).filter(([,ops]) => ops.length)
  .map(([key,ops]) => key+' ('+ops.join(', ')+')').join(' · ') || 'None'
const names = (groups,item) => groups.filter(g => item.groups.includes(g.id)).map(g => g.name).join(', ') || '—'
const tag = status => Object.assign(el('span',status),{className:'tag '+status})
const saveButton = label => button(label,null,'save')
const manage = (open,id) => button('Manage',() => open(id),'edit','plain')
const back = (open,title) => button(title,() => open(''),'back','plain')

function list(items,headers,render,...extra) {
  const controls = box('line',field('Search','search','','search'),...extra)
  const results = el('div')
  function update() {
    const read = key => controls.querySelector('[name="'+key+'"]')?.value || ''
    const q = read('search').trim().toLowerCase()
    const status = read('status'), group = read('group')
    const matches = items.filter(i => [i.name,i.email].join(' ').toLowerCase().includes(q)
      && (!status || i.status === status) && (!group || i.groups.includes(group)))
    results.replaceChildren(table(headers,matches.map(render)))
  }
  controls.oninput = update
  update()
  return el('div',controls,results)
}

function matrix(resources,selected = {}) {
  const keys = Object.keys(resources)
  return {
    view:box('grid',keys.map(key => choices(key,'operation:'+key,
      resources[key].map(id => ({id,name:id})),selected[key]))),
    read:values => Object.fromEntries(keys.map(k => [k,values.getAll('operation:'+k)]))
  }
}

function access(employee,groups,resources,path,save) {
  if (employee.is_owner) return el('p','Owners have all approved operations while active.')
  const assigned = groups.filter(g => employee.groups.includes(g.id))
  const allowed = Object.fromEntries(Object.entries(resources).map(([key,ops]) =>
    [key,ops.filter(op => assigned.some(g => g.permissions[key]?.includes(op)))])
    .filter(([,ops]) => ops.length))
  const limits = matrix(allowed,employee.restrictions ?? allowed)
  const inherit = Object.assign(el('input'),{type:'checkbox',checked:employee.restrictions === null})
  const sync = () => {
    for (const input of limits.view.querySelectorAll('input')) input.disabled = inherit.checked
  }
  inherit.onchange = sync
  sync()
  return form((_,values) => save(path+'/permissions','PUT',{restrictions:inherit.checked ? null : limits.read(values)}),
    el('h3','Individual permissions'),el('p','Current access · ',summary(employee.effective)),
    el('label',inherit,'Inherit all approved group permissions'),
    el('p','Turn off inheritance to restrict access to checked operations. Uncheck all operations to deny all.'),
    limits.view,saveButton('Save access'))
}

export function employees({data,record,open,go,date,save}) {
  const {employees,groups,resources} = data
  const item = employees.find(e => e.id === record)
  if (!item) return list(employees,['Employee','Email','Groups','Status','Joined','Details'],
    e => [identity(e.name),e.email,names(groups,e),tag(e.status),date(e.created_at),manage(open,e.id)],
    select('Status','status',[['','All statuses'],'active','inactive']),
    select('Group','group',[['','All groups'],...groups.map(g => [g.id,g.name])]),
    button('Invite employee',() => go('invitations'),'add'))

  const path = 'employees/'+encodeURIComponent(item.id)
  return el('div',back(open,'Employees'),el('h2',item.name),
    el('p','Joined ',date(item.created_at),' · Save one section at a time. Saving reloads all sections.'),
    form(values => {
      if (values.status === 'inactive' && item.status === 'active' && !confirm('Deactivate this employee?')) return
      save(path,'PUT',values)
    },box('line',field('Name','name',item.name,'text',nameOptions),
      field('Email','email',item.email,'email',required),
      select('Account status','status',['active','inactive'],item.status),saveButton('Save profile'))),
    form((_,values) => save(path+'/groups','PUT',values.getAll('groups')),
      choices('Assigned groups','groups',groups,item.groups),saveButton('Save groups')),
    access(item,groups,resources.resources,path,save),
    button('Remove employee',() => {
      if (confirm('Remove '+item.email+' and all memberships?')) save(path,'DELETE',undefined,true)
    },'remove','danger'))
}

export function groups({data,record,open,save}) {
  const {groups,employees,resources} = data
  const item = groups.find(g => g.id === record)
  if (!item && record !== 'new') return list(groups,['Group','Members','Permissions','Details'],
    g => [g.name,g.members.length,summary(g.permissions),manage(open,g.id)],
    button('Create group',() => open('new'),'add'))

  const permissions = matrix(resources.resources,item?.permissions)
  const path = item ? 'groups/'+encodeURIComponent(item.id) : 'groups'
  const editor = form(({name},values) => save(path,item ? 'PUT' : 'POST',
    {name,permissions:permissions.read(values)},true),
    field('Group name','name',item?.name,'text',nameOptions),el('h3','Group permissions'),
    resources.fixture && el('p','Development resource fixture'),permissions.view,saveButton('Save group'))
  const view = el('div',back(open,'Groups'),editor)
  if (!item) return view

  const members = list(employees,['Employee','Email','Membership'],e => {
    const has = e.groups.includes(item.id)
    return [identity(e.name),e.email,button(has ? 'Remove member' : 'Add member',() => {
      if (has && !confirm('Remove this member from the group?')) return
      save('employees/'+encodeURIComponent(e.id)+'/groups','PUT',
        has ? e.groups.filter(id => id !== item.id) : [...e.groups,item.id])
    },has ? 'remove' : 'add','plain')]
  })
  view.append(el('section',el('h3','Members ('+item.members.length+')'),
    el('p','Membership changes save immediately and reload this page. Save permission edits first.'),members,
    button('Delete group',() => {
      if (confirm('Delete this group? Employees and invitations will lose the assignment.')) save(path,'DELETE',undefined,true)
    },'remove','danger')))
  return view
}

function invitationBox(link) {
  const input = Object.assign(el('input'),{type:'text',value:link,readOnly:true,autocomplete:'off'})
  input.setAttribute('aria-label','Invitation link')
  const status = el('span')
  status.setAttribute('role','status')
  status.hidden = true
  const copy = button('Copy Link',async () => {
    try {
      await navigator.clipboard.writeText(link)
      status.textContent = 'Link copied.'
    } catch {
      input.focus()
      input.select()
      status.textContent = 'Link selected. Copy it manually.'
    }
    status.hidden = false
  })
  const panel = el('section',el('h3','Invitation created'),
    el('p','Share this single-use link with the employee; it is shown only once.'),
    input,el('br'),box('line',copy,button('Dismiss',() => panel.remove(),null,'plain'),status))
  return panel
}

export function invitations({data,date,save,inviteLink}) {
  const {groups,invitations} = data
  const sorted = [...invitations].sort((a,b) => b.created_at.localeCompare(a.created_at))
  return el('div',inviteLink && invitationBox(inviteLink),
    form(({email},values) => save('invitations','POST',{email,groups:values.getAll('groups')}),
    el('h3','Invite employee'),el('p','Invitations expire after seven days.'),
    field('Work email','email','','email',required),choices('Starting groups','groups',groups),
    button('Create invitation',null,'invitations')),
    el('h3','Invitation history'),
    list(sorted,['Email','Groups','Created','Expires','Status','Actions'],i => [
      i.email,names(groups,i),date(i.created_at),date(i.expires_at),tag(i.status),
      i.status === 'pending' ? button('Cancel',() => {
        if (confirm('Cancel invitation for '+i.email+'?')) save('invitations/'+encodeURIComponent(i.id),'PATCH',{status:'cancelled'})
      },'remove','danger') : '—'
    ],select('Status','status',[['','All statuses'],'pending','accepted','cancelled','expired'])))
}

import React,{useState} from 'react'
import {demo} from './api'
import {ArrowLeft,Pencil,Plus,Save,Send,Trash2,UserPlus} from 'lucide-react'
import {Field,Select,Choices,Table,Limits,Matrix,Summary} from './controls'

const match=(q,...fields)=>fields.join(' ').toLowerCase().includes(q.trim().toLowerCase())
const names=(groups,item)=>groups.filter(g=>item.groups.includes(g.id)).map(g=>g.name).join(', ')||'—'
const status=value=><span className={'tag '+value}>{value}</span>
const search=(value,set)=><Field label="Search" type="search" value={value} set={set}/>
function ask(message,withName=false) {
  return new Promise(resolve=>{
    const dialog=document.createElement('dialog')
    const form=document.createElement('form')
    form.method='dialog'
    const label=document.createElement('label')
    label.textContent=message
    const input=document.createElement('input')
    if(withName){
      input.required=true
      input.maxLength=120
      input.pattern='.*\\S.*'
      label.append(input)
    }
    const cancel=document.createElement('button')
    cancel.type='button'
    cancel.className='plain'
    cancel.textContent='Back'
    cancel.onclick=()=>dialog.close()
    const accept=document.createElement('button')
    accept.value='confirm'
    accept.textContent=withName?'Accept invitation':'Confirm'
    form.append(label,cancel,accept)
    dialog.append(form)
    dialog.setAttribute('aria-label',message)
    dialog.onclose=()=>{
      dialog.remove()
      resolve(dialog.returnValue==='confirm' && (withName?input.value.trim():true))
    }
    document.querySelector('.cm').append(dialog)
    dialog.showModal()
  })
}
const remove=async(save,path,message)=>{if(await ask(message))save(path,'DELETE')}

function Profile({item,groups,save}) {
  const [name,setName]=useState(item.name)
  const [email,setEmail]=useState(item.email)
  const [state,setState]=useState(item.status)
  const [ids,setIds]=useState(item.groups)
  const path='employees/'+item.id
  async function submit(e) {
    e.preventDefault()
    if(state==='inactive' && item.status==='active' && !await ask('Deactivate this employee?'))return
    save(path,'PUT',{name,email,status:state})
  }
  return <>
    <form onSubmit={submit}><div className="line">
      <Field required maxLength={120} label="Name" value={name} set={setName}/>
      <Field required label="Email" type="email" value={email} set={setEmail}/>
      <Select label="Account status" options={['active','inactive']} value={state} set={setState}/>
      <button><Save/>Save profile</button>
    </div></form>
    <section><Choices label="Assigned groups" items={groups} value={ids} set={setIds}/>
      <button onClick={()=>save(path+'/groups','PUT',ids)}><Save/>Save groups</button></section>
    <Limits employee={item} groups={groups} save={save}/>
    <button className="danger" onClick={()=>remove(save,path,'Remove '+item.email+' and all memberships?')}><Trash2/>Remove employee</button>
  </>
}

export function Employees({employees,groups,save,date,open,select,go}) {
  const [q,set]=useState('')
  const [filter,statusFilter]=useState('')
  const [group,setGroup]=useState('')
  const item=employees.find(e=>e.id===open)
  if(item)return <><button className="plain" onClick={()=>select('')}><ArrowLeft/>Employees</button>
    <h2>{item.name}</h2><p>Joined {date(item.created_at)} · Save one section at a time. Saving reloads all sections.</p>
    <Profile item={item} groups={groups} save={save}/></>
  return <><div className="line">{search(q,set)}
    <Select label="Status" options={[[ '', 'All statuses'],'active','inactive']} value={filter} set={statusFilter}/>
    <Select label="Group" options={[[ '', 'All groups'],...groups.map(g=>[g.id,g.name])]} value={group} set={setGroup}/>
    <button onClick={()=>go('Invitations')}><UserPlus/>Invite employee</button></div>
    <Table heads={['Employee','Email','Groups','Status','Joined','Details']}
      rows={employees.filter(e=>match(q,e.name,e.email)&&(!filter||filter===e.status)&&(!group||e.groups.includes(group)))
        .map(e=>[e.id,e.name,e.email,names(groups,e),status(e.status),date(e.created_at),
          <button className="plain" onClick={()=>select(e.id)}><Pencil/>Manage</button>])}/>
  </>
}

function GroupEditor({item,employees,resources,save,select}) {
  const [name,setName]=useState(item?.name||'')
  const [value,set]=useState(item?.permissions||{})
  const [q,query]=useState('')
  function submit(e){
    e.preventDefault()
    save(item?'groups/'+item.id:'groups',item?'PUT':'POST',{name,permissions:value},true)
  }
  return <><button className="plain" onClick={()=>select('')}><ArrowLeft/>Groups</button>
    <form onSubmit={submit}><Field label="Group name" required maxLength={120} value={name} set={setName}/>
      <h3>Group permissions</h3><p>{resources.fixture && 'Development resource fixture'}</p>
      <div className="grid"><Matrix resources={resources.resources} value={value} set={set}/></div>
      <button><Save/>Save group</button></form>
    {item&&<section><h3>Members ({item.members.length})</h3>
      <p>Membership changes save immediately and reload this page. Save permission edits first.</p>
      {search(q,query)}
      <Table heads={['Employee','Email','Membership']} rows={employees.filter(e=>match(q,e.name,e.email)).map(e=>{
        const has=e.groups.includes(item.id)
        return [e.id,e.name,e.email,<button className="plain" onClick={async()=>{
          if(!has||await ask('Remove this member from the group?'))
            save('employees/'+e.id+'/groups','PUT',has?e.groups.filter(id=>id!==item.id):[...e.groups,item.id])
        }}>{has?'Remove member':'Add member'}</button>]
      })}/>
      <button className="danger" onClick={()=>remove(save,'groups/'+item.id,'Delete this group? Employees and invitations will lose the assignment.')}><Trash2/>Delete group</button>
    </section>}</>
}

export function Groups(props) {
  const [q,set]=useState('')
  const {groups,open,select}=props
  const item=groups.find(g=>g.id===open)
  if(item||open==='new')return <GroupEditor {...props} item={item}/>
  return <><div className="line">{search(q,set)}<button onClick={()=>select('new')}><Plus/>Create group</button></div>
    <Table heads={['Group','Members','Permissions','Details']} rows={groups.filter(g=>match(q,g.name))
      .map(g=>[g.id,g.name,g.members.length,<Summary permissions={g.permissions}/>,<button className="plain" onClick={()=>select(g.id)}><Pencil/>Manage</button>])}/></>
}

export function Invitations({groups,invitations,save,date}) {
  const [email,setEmail]=useState('')
  const [ids,set]=useState([])
  const [q,query]=useState('')
  const [filter,setFilter]=useState('')
  function actions(i){
    const path='invitations/'+i.id
    return i.status==='pending'?<div className="line">
      {demo && <button className="plain" onClick={async()=>{
        const name=await ask('Development only · Enter the new employee name',true)
        if(name)save(path+'/mock-accept','POST',{name})
      }}>Mock accept</button>}
      <button className="danger" onClick={async()=>await ask('Cancel invitation for '+i.email+'?')&&save(path,'PATCH',{status:'cancelled'})}>Cancel</button>
    </div>:'—'
  }
  return <><form onSubmit={e=>{e.preventDefault();save('invitations','POST',{email,groups:ids})}}>
    <h3><UserPlus/>Invite employee</h3><p>Invitations expire after seven days. {demo && 'Local demo uses mock acceptance.'}</p>
    <Field required type="email" label="Work email" value={email} set={setEmail}/>
    <Choices label="Starting groups" items={groups} value={ids} set={set}/>
    <button><Send/>Create invitation</button></form>
    <h3>Invitation history</h3><div className="line">{search(q,query)}
      <Select label="Status" options={[['','All statuses'],'pending','accepted','cancelled','expired']} value={filter} set={setFilter}/></div>
    <Table heads={['Email','Groups','Created','Expires','Status','Actions']} rows={[...invitations]
      .filter(i=>match(q,i.email)&&(!filter||filter===i.status)).sort((a,b)=>b.created_at.localeCompare(a.created_at))
      .map(i=>[i.id,i.email,names(groups,i),date(i.created_at),date(i.expires_at),status(i.status),actions(i)])}/>
  </>
}

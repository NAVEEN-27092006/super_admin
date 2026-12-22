import {createServer} from 'vite'
import React from 'react'
import {renderToStaticMarkup} from 'react-dom/server'
import assert from 'node:assert/strict'
const vite=await createServer({server:{middlewareMode:true,hmr:false},appType:'custom',
  optimizeDeps:{noDiscovery:true}})
try{
  const {Matrix,employeeMax,Limits}=await vite.ssrLoadModule('/controls.jsx')
  const {Feedback}=await vite.ssrLoadModule('/CompanyManagement.jsx')
  const {request}=await vite.ssrLoadModule('/api.js')
  const render=(component,props)=>renderToStaticMarkup(React.createElement(component,props))
  const {default:Account}=await vite.ssrLoadModule('/Account.jsx')
  for(const page of ['login','register','forgot-password','verify-email','reset-password','change-password']){
    const form=render(Account,{initial:{page}})
    assert.match(form,/<form/)
    if(page==='login')assert.match(form,/remember_me/)
    if(page==='register')assert.match(form,/company_name/)
    if(page==='reset-password')assert.match(form,/confirm_password/)
  }
  const html=render(Matrix,{resources:{custom:['inspect','ship'],payments:['view']},value:{custom:['ship']}})
  assert.match(html,/inspect/)
  assert.equal(html.match(/checkbox/g).length,3)
  assert.equal(html.match(/checked/g).length,1)
  assert.doesNotMatch(html,/delete/)
  const groups=['view','edit','delete'].map(id=>({id,permissions:{sample:[id]}}))
  const employee={groups:['view','edit'],effective:{},restrictions:{}}
  assert.deepEqual(employeeMax(groups,employee),{sample:['view','edit']})
  assert.doesNotMatch(render(Limits,{groups,employee}),/delete/)
  assert.match(render(Feedback,{busy:true}),/role="status"/)
  assert.match(render(Feedback,{error:'Offline'}),/role="alert".*Offline/)
  if(process.argv.includes('--live')){
    const {load,login,logout,demo}=await vite.ssrLoadModule('/api.js')
    if(!demo){
      const chunks=[]
      for await(const chunk of process.stdin)chunks.push(chunk)
      await login('admin',Buffer.concat(chunks).toString().trim())
    }
    const {pages}=await vite.ssrLoadModule('/CompanyManagement.jsx')
    const data=await load()
    const props={...data,date:s=>s.slice(0,10),open:''}
    for(const [name,page] of Object.entries(pages)){
      const html=render(page,props)
      assert.ok(html.length>50,name)
    }
    const editor=render(pages.Groups,{...props,open:'new'})
    for(const resource of Object.keys(data.resources.resources))
      assert.ok(editor.includes(resource))
    const selected=data.employees[0]||{...employee,id:'fixture',name:'Test',email:'test@example.com',
        created_at:'2026-01-01',status:'active',groups:[]}
    const detail=render(pages.Employees,{...props,open:selected.id,employees:[selected]})
    console.log('Employee detail source:',data.employees.length?'API':'empty company fixture')
    assert.match(detail,/Individual permissions/)
    assert.equal(data.dashboard.employees,data.employees.length)
    assert.equal(data.dashboard.groups,data.groups.length)
    assert.equal(data.dashboard.pending,data.invitations.filter(i=>i.status==='pending').length)
    if(!demo)await logout()
    console.log('Six pages and two permission editors rendered. API counts agree.')
  }
  global.fetch=async()=>new Response(JSON.stringify({detail:'Database unavailable'}),{status:503})
  await assert.rejects(request('dashboard'),/Database unavailable/)
  let attempts=0
  global.fetch=async()=>++attempts===1?new Response('busy',{status:502}):new Response('{}')
  assert.deepEqual(await request('dashboard'),{})
  assert.equal(attempts,2)
  attempts=0
  await assert.rejects(request('groups','POST',{}),/Service unavailable/)
  assert.equal(attempts,1)
  global.fetch=async()=>{throw Error()}
  await assert.rejects(request('dashboard'),/Cannot reach/)
  console.log('Permission controls, feedback and request failures passed')
} finally { await vite.close() }

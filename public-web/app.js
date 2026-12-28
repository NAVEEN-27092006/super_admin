import {request,load,endSession} from './api.js'
import {el,box,button,brand,message,identity,showcase} from './ui.js'
import {account,titles} from './account.js'
import {employees,groups,invitations} from './people.js'
import {dashboard,monitoring,settings,applyTheme,toggle} from './dashboard.js'
import {business} from './business.js'

const app = document.getElementById('app')
const pages = {dashboard,employees,groups,invitations,monitoring,business,settings}
const labels = {dashboard:'Overview',employees:'Employees',groups:'Groups',invitations:'Invitations',
  monitoring:'Monitoring',business:'Business Operations',settings:'Settings'}
const links = ['accept-invite','reset-password','verify-email']
let revision = 0
let data
let writing = false

function go(target,notice = '',replace = false) {
  const hash = '#/'+target
  if (location.hash !== hash) history[replace ? 'replaceState' : 'pushState'](null,'',hash)
  route(notice)
}

function mobileMenu(nav) {
  const menu = button('',() => setOpen(!nav.classList.contains('expanded')),null,'menu-toggle')
  function setOpen(open) {
    nav.classList.toggle('expanded',open)
    menu.setAttribute('aria-expanded',String(open))
    menu.setAttribute('aria-label',open ? 'Close menu' : 'Open menu')
  }
  setOpen(false)
  nav.querySelector('.brand').append(menu)
  nav.addEventListener('keydown',event => {
    if (event.key === 'Escape' && nav.classList.contains('expanded')) {
      setOpen(false)
      menu.focus()
    }
  })
  nav.addEventListener('click',event => {
    if (event.target.closest('nav > button')) setOpen(false)
  })
  return nav
}

function workspace(page,record,inviteLink) {
  const company = data.dashboard.company
  const feedback = el('div')
  const nav = el('nav',brand(),identity(company.name),Object.keys(pages).map(key => {
    const b = button(labels[key],() => go(key),key === 'business' ? 'next' : key)
    if (key === page) b.setAttribute('aria-current','page')
    return b
  }),el('footer',button('Sign out',() => logout(false),'logout'),toggle(company)))
  nav.setAttribute('aria-label','Company management')
  const open = id => go(page+(id ? '?record='+encodeURIComponent(id) : ''))
  const refresh = () => {
    data = null
    route()
  }
  const date = value => {
    const [y,m,d] = value.slice(0,10).split('-')
    return {UK:[d,m,y].join('/'),US:[m,d,y].join('/')}[company.date_format] || value.slice(0,10)
  }
  async function save(path,method,body,close = false) {
    if (writing) return
    writing = true
    app.inert = true
    feedback.replaceChildren(message('Saving…'))
    try {
      const result = await request(path,method,body)
      if (path.startsWith('auth/logout')) return endSession()
      if (path === 'settings') applyTheme(result,document.documentElement.dataset.theme)
      data = null
      if (close && nav.isConnected) open('')
      else route('',false,path === 'invitations' && method === 'POST' ? result?.invite_link : undefined)
    } catch (error) {
      feedback.replaceChildren(message(error.message,'alert'),button('Refresh data',refresh,'refresh','plain'))
      feedback.scrollIntoView({block:'nearest'})
    } finally {
      app.inert = false
      writing = false
    }
  }
  function logout(all) {
    return save(all ? 'auth/logout-all' : 'auth/logout','POST')
  }
  const content = el('fieldset',pages[page]({data,go,save,record,open,date,logout,inviteLink}))
  content.className = 'content'
  app.className = 'cm workspace'
  app.replaceChildren(mobileMenu(nav),el('main',box('line',el('h1',labels[page]),
    button('Refresh',refresh,'refresh','plain')),feedback,content))
  applyTheme(company)
}

function employeeView(profile) {
  const feedback = el('div')
  async function check(operation) {
    feedback.replaceChildren(message('Checking access…'))
    try {
      await request('employee/operations/'+encodeURIComponent(operation))
      feedback.replaceChildren(message('Access confirmed for '+operation))
    } catch (error) {
      if (error.status === 403) return route('Your permissions changed.')
      feedback.replaceChildren(message(error.message,'alert'))
    }
  }
  async function logout() {
    try {
      await request('employee/logout','POST')
      endSession()
    } catch (error) {
      feedback.replaceChildren(message(error.message,'alert'))
    }
  }
  const nav = el('nav',brand(),identity(profile.company),button('My access',() => route(),'dashboard'),
    el('footer',button('Sign out',logout,'logout'),toggle({company_id:profile.company_id ?? profile.company})))
  nav.querySelector('button').setAttribute('aria-current','page')
  const cards = profile.operations.filter(op => !op.includes(' /')).map(op => el('section',el('h3',op),
    button('Check access',() => check(op),'check','plain')))
  app.className = 'cm workspace'
  applyTheme({company_id:profile.company_id ?? profile.company})
  app.replaceChildren(mobileMenu(nav),el('main',box('line',el('h1','My access'),
    button('Refresh',() => route(),'refresh','plain')),
    el('section',el('h2',profile.name),profile.company),feedback,
    cards.length ? box('grid',cards) : null,
    profile.operations.length ? business({employee:true}) : message('No operations assigned. Contact your administrator.')))
}

async function route(notice = '',initial = false,inviteLink) {
  const current = ++revision
  const [hash,query] = location.hash.slice(2).split('?')
  const params = new URLSearchParams(query)
  const search = new URLSearchParams(location.search)
  const path = location.pathname.slice(1)
  let page = hash || (links.includes(path) ? path : search.has('token') ? 'accept-invite' : 'dashboard')
  if (!Object.hasOwn(pages,page) && !Object.hasOwn(titles,page)) page = 'dashboard'
  const token = params.get('token') || search.get('token') || ''
  if (links.includes(path) || search.has('token') || params.has('token')) {
    history.replaceState(null,'',new URL('./',location.href).pathname+'#/'+page)
  } else if (!hash) history.replaceState(null,'','#/'+page)

  document.title = (labels[page] || titles[page])+' · Super Admin'
  const protectedPage = Object.hasOwn(pages,page) || page === 'change-password'
  app.className = 'cm account'
  app.replaceChildren(message('Checking session…'))
  try {
    if (page === 'employee') {
      data = null
      const profile = await request('employee/dashboard')
      if (current === revision) employeeView(profile)
      return
    }
    if (!data && (protectedPage || (initial && page === 'login'))) {
      await request('auth/session')
      if (current !== revision) return
      if (page === 'login') return go('dashboard','',true)
    }
    if (Object.hasOwn(titles,page)) {
      if (!protectedPage) data = null
      app.replaceChildren(showcase(),account(page,token,notice,go))
      return
    }
    if (!data) {
      app.replaceChildren(message('Loading company data…'))
      const loaded = await load()
      if (current !== revision) return
      data = loaded
    }
    workspace(page,params.get('record'),inviteLink)
  } catch (error) {
    if (current !== revision) return
    if (error.status === 401) return go('login','',true)
    app.replaceChildren(el('section',message(error.message,'alert'),
      button('Refresh data',() => route(),'refresh'),button('Sign in',() => go('login'),null,'plain')))
  }
}

window.addEventListener('admin-logout',() => {
  data = null
  go(location.hash === '#/employee' ? 'employee-login' : 'login','',true)
})
window.addEventListener('hashchange',() => route())
window.addEventListener('pageshow',event => {
  if (event.persisted) {
    data = null
    route()
  }
})
applyTheme()
route('',true)

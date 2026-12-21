import React, {useState} from 'react'

export function Field({label,value,set,...props}) {
  return <label>{label}<input {...props} value={value} onChange={e=>set(e.target.value)}/></label>
}

export function Select({label,value,set,options}) {
  return <label>{label}<select value={value} onChange={e=>set(e.target.value)}>
    {options.map(item=>{const [id,name]=Array.isArray(item)?item:[item,item]
      return <option key={id} value={id}>{name}</option>})}
  </select></label>
}

export function Table({heads,rows}) {
  return rows.length ? <div className="scroll"><table><thead><tr>{heads.map(h=><th key={h}>{h}</th>)}</tr></thead>
    <tbody>{rows.map(([key,...cells])=><tr key={key}>{cells.map((cell,i)=><td key={i}>{cell}</td>)}</tr>)}</tbody>
  </table></div> : <p>No matching records.</p>
}

function toggle(list,id) {
  return list.includes(id)?list.filter(x=>x!==id):[...list,id]
}

export function Choices({label,items,value,set}) {
  return <fieldset><legend>{label}</legend><div className="line">
    {items.map(i=><label key={i.id}><input type="checkbox" checked={value.includes(i.id)}
      onChange={()=>set(toggle(value,i.id))}/>{i.name}</label>)}
    {!items.length && 'No options available.'}
  </div></fieldset>
}

export function Matrix({resources,value,set}) {
  return Object.entries(resources).map(([name,ops])=>
    <Choices key={name} label={name} items={ops.map(id=>({id,name:id}))} value={value[name]||[]}
      set={list=>set({...value,[name]:list})}/>)
}

export function employeeMax(groups,employee) {
  const allowed={}
  for (const g of groups.filter(g=>employee.groups.includes(g.id))) {
    for (const [r,ops] of Object.entries(g.permissions))
      allowed[r]=[...new Set([...(allowed[r]||[]),...ops])]
  }
  return allowed
}

export function Summary({permissions}) {
  return <span>{Object.entries(permissions).filter(([,ops])=>ops.length)
    .map(([r,ops])=>r+' ('+ops.join(', ')+')').join(' · ')||'None'}</span>
}

export function Limits({employee,groups,save}) {
  const max=employeeMax(groups,employee)
  const [limited,setLimited]=useState(employee.restrictions!==null)
  const [value,set]=useState(employee.restrictions===null?max:employee.effective)
  return <section><h3>Individual permissions</h3>
    <p>Current access · <Summary permissions={employee.effective}/></p>
    <label><input type="checkbox" checked={limited} onChange={()=>setLimited(!limited)}/>Restrict group access</label>
    {limited?<><p>Only checked operations are allowed. Leave all unchecked to deny all. Saving removes any restrictions outside current grants.</p>
      <Matrix resources={max} value={value} set={set}/></>:<p>Inherit all assigned group permissions.</p>}
    <button onClick={()=>save('employees/'+employee.id+'/permissions','PUT',{restrictions:limited?value:null})}>Save access</button>
  </section>
}

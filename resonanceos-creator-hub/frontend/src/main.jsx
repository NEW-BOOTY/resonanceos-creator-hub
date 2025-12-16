import React, { useState, useEffect } from 'react'
import ReactDOM from 'react-dom/client'

const App = () => {
  const [token, setToken] = useState(localStorage.getItem('token'))
  const [assets, setAssets] = useState([])
  const [logs, setLogs] = useState([])
  const log = (m) => setLogs(p => [m, ...p])

  const api = async (path, method='GET', body=null) => {
    const opts = { method, headers: { 'Content-Type': 'application/json' } }
    if(token) opts.headers['Authorization'] = 'Bearer ' + token
    if(body) opts.body = JSON.stringify(body)
    return fetch('/api'+path, opts).then(r => r.json())
  }

  const login = async () => {
    const res = await api('/auth/login', 'POST', {email: 'buyer@demo.com', password: 'password'})
    setToken(res.token)
    localStorage.setItem('token', res.token)
    log('Logged in as Buyer. Balance: ' + res.user.balance)
    loadAssets()
  }

  const loadAssets = async () => {
    const data = await api('/assets/list')
    setAssets(data)
  }

  const buy = async (id) => {
    const res = await api('/marketplace/buy?asset_id='+id, 'POST')
    if(res.license) log('Bought Asset! License: ' + res.license.substring(0,15) + '...')
    else log('Error buying')
  }

  return (
    <div style={{background:'#111', color:'#eee', minHeight:'100vh', padding:20, fontFamily:'monospace'}}>
      <h1>ResonanceOS Creator Hub</h1>
      {!token && <button onClick={login}>Simulate Login (Buyer)</button>}
      {token && <button onClick={() => {setToken(null); localStorage.clear()}}>Logout</button>}
      
      <div style={{display:'grid', gridTemplateColumns:'1fr 1fr', gap:20, marginTop:20}}>
        <div style={{border:'1px solid #333', padding:20}}>
          <h2>Marketplace</h2>
          {assets.map(a => (
            <div key={a.id} style={{borderBottom:'1px solid #333', padding:10, display:'flex', justifyContent:'space-between'}}>
              <div>
                <b>{a.title}</b><br/>
                <small>{a.provenance_hash.substring(0,10)}...</small>
              </div>
              <div>
                <span>${a.price_cents/100}</span>
                <button onClick={() => buy(a.id)} style={{marginLeft:10}}>Buy</button>
              </div>
            </div>
          ))}
        </div>
        <div style={{border:'1px solid #333', padding:20, background:'#000'}}>
          <h2>System Logs</h2>
          {logs.map((l,i) => <div key={i} style={{color:'#0f0'}}>{'>'} {l}</div>)}
        </div>
      </div>
    </div>
  )
}

ReactDOM.createRoot(document.getElementById('root')).render(<App />)

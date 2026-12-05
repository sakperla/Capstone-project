import { useEffect, useRef, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import {
  Activity, AlertCircle, ArrowDownRight, ArrowUpRight, CheckCircle2,
  CircleDot, Database, LayoutDashboard, LoaderCircle, Network, Plus,
  RefreshCw, Router, Search, Server, ShieldCheck, X,
} from 'lucide-react'
import Analytics from './Analytics'
import LoginPage from './LoginPage'
import { useAuth } from './auth-context'
import type { DashboardData, DeviceFilters, DeviceInput, DeviceStatus, DeviceType } from './api'
import './App.css'

const emptyForm = { device_id: '', name: '', device_type: '', ip_address: '' }
const emptyFilters = { search: '', status: '', device_type: '' }
const deviceIcons: Record<DeviceType, typeof Router> = { router: Router, switch: Network, server: Server }

function isValidIPv4(value: string) {
  const parts = value.split('.')
  return parts.length === 4 && parts.every((part) => /^(0|[1-9]\d{0,2})$/.test(part) && Number(part) <= 255)
}

function RegistrationDialog({ onClose, onRegistered }: { onClose: () => void, onRegistered: (name: string) => void }) {
  const { session } = useAuth()
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [form, setForm] = useState(emptyForm)
  const [errors, setErrors] = useState<Partial<Record<keyof DeviceInput, string>>>({})
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!dialogRef.current?.open) dialogRef.current?.showModal()
  }, [])

  function update(event: ChangeEvent<HTMLInputElement | HTMLSelectElement>) {
    const { name, value } = event.target
    setForm((current) => ({ ...current, [name]: value }))
    setErrors((current) => ({ ...current, [name]: '' }))
    setError('')
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const nextErrors: Partial<Record<keyof DeviceInput, string>> = {}
    if (!form.device_id.trim()) nextErrors.device_id = 'Enter a device ID.'
    if (!form.name.trim()) nextErrors.name = 'Enter a device name.'
    if (!form.device_type) nextErrors.device_type = 'Choose a device type.'
    if (!isValidIPv4(form.ip_address.trim())) nextErrors.ip_address = 'Enter a valid IPv4 address.'
    if (Object.keys(nextErrors).length) {
      setErrors(nextErrors)
      return
    }
    setSubmitting(true)
    setError('')
    try {
      if (!session) throw new Error('Your session has ended.')
      await session.api.registerDevice({
        device_id: form.device_id.trim(),
        name: form.name.trim(),
        device_type: form.device_type,
        ip_address: form.ip_address.trim(),
      })
      onRegistered(form.name.trim())
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'The request could not be completed.')
      setSubmitting(false)
    }
  }

  return (
    <dialog ref={dialogRef} className="dialog" onCancel={(event) => { event.preventDefault(); if (!submitting) onClose() }} aria-labelledby="dialog-title">
      <div className="dialog-heading">
        <div><span className="eyebrow">INVENTORY</span><h2 id="dialog-title">Add a device</h2><p>Register a device to your network inventory.</p></div>
        <button className="icon-button" type="button" aria-label="Close" title="Close" disabled={submitting} onClick={onClose}><X size={19} /></button>
      </div>
      <form onSubmit={submit} noValidate aria-busy={submitting}>
        <div className="form-grid">
          <label>Device name <input name="name" value={form.name} onChange={update} placeholder="e.g. Main office router" autoFocus required disabled={submitting} aria-invalid={Boolean(errors.name)} aria-describedby={errors.name ? 'name-error' : undefined} />{errors.name && <small id="name-error" className="field-error">{errors.name}</small>}</label>
          <label>Device ID <input name="device_id" value={form.device_id} onChange={update} placeholder="e.g. router-01" required disabled={submitting} aria-invalid={Boolean(errors.device_id)} aria-describedby={errors.device_id ? 'device-id-error' : undefined} />{errors.device_id && <small id="device-id-error" className="field-error">{errors.device_id}</small>}</label>
          <label>Device type <select name="device_type" value={form.device_type} onChange={update} required disabled={submitting} aria-invalid={Boolean(errors.device_type)} aria-describedby={errors.device_type ? 'device-type-error' : undefined}><option value="">Select a type</option><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select>{errors.device_type && <small id="device-type-error" className="field-error">{errors.device_type}</small>}</label>
          <label>IP address <input name="ip_address" value={form.ip_address} onChange={update} placeholder="e.g. 192.168.1.10" inputMode="decimal" required disabled={submitting} aria-invalid={Boolean(errors.ip_address)} aria-describedby={errors.ip_address ? 'ip-address-error' : undefined} />{errors.ip_address && <small id="ip-address-error" className="field-error">{errors.ip_address}</small>}</label>
        </div>
        {error && <div className="form-alert" role="alert"><AlertCircle size={17} />{error}</div>}
        <div className="dialog-actions"><button type="button" className="button secondary" onClick={onClose} disabled={submitting}>Cancel</button><button type="submit" className="button primary" disabled={submitting}>{submitting ? <LoaderCircle className="spin" size={17} /> : <Plus size={17} />}{submitting ? 'Adding device...' : 'Add device'}</button></div>
      </form>
    </dialog>
  )
}

function Dashboard() {
  const { session, logout } = useAuth()
  const [data, setData] = useState<DashboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [showDialog, setShowDialog] = useState(false)
  const [filters, setFilters] = useState<DeviceFilters>(emptyFilters)
  const [refreshVersion, setRefreshVersion] = useState(0)
  const [updatingDevice, setUpdatingDevice] = useState('')
  const requestId = useRef(0)

  function refresh() {
    requestId.current += 1
    setRefreshing(true)
    setRefreshVersion((version) => version + 1)
  }

  function updateFilter(event: ChangeEvent<HTMLInputElement | HTMLSelectElement>) {
    const { name, value } = event.target
    requestId.current += 1
    setRefreshing(true)
    setFilters((current) => ({ ...current, [name]: value }))
  }

  function clearFilters() {
    requestId.current += 1
    setRefreshing(true)
    setFilters({ ...emptyFilters })
  }

  useEffect(() => {
    let active = true
    const currentRequest = ++requestId.current
    if (!session) return
    session.api.getDashboard(filters).then((result) => {
      if (active && currentRequest === requestId.current) {
        setData(result)
        setError('')
      }
    }).catch((requestError) => {
      if (active && currentRequest === requestId.current) setError(requestError instanceof Error ? requestError.message : 'The request could not be completed.')
    }).finally(() => {
      if (active && currentRequest === requestId.current) {
        setLoading(false)
        setRefreshing(false)
      }
    })
    return () => { active = false }
  }, [filters, refreshVersion, session])

  async function changeStatus(deviceId: string, status: DeviceStatus) {
    if (!session || updatingDevice) return
    setUpdatingDevice(deviceId)
    setError('')
    try {
      await session.api.updateDeviceStatus(deviceId, status)
      refresh()
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Unable to update device status.')
    } finally {
      setUpdatingDevice('')
    }
  }

  function selectStatus(deviceId: string, value: string) {
    if (value === 'online' || value === 'offline') void changeStatus(deviceId, value)
  }

  function registered(name: string) {
    setShowDialog(false)
    setSuccess(`${name} was added to your inventory.`)
    refresh()
  }

  const summary = data?.summary
  const devices = data?.devices ?? []
  const hasFilters = Object.values(filters).some(Boolean)
  const onlinePercent = summary?.total_devices ? Math.round((summary.online_count / summary.total_devices) * 100) : 0

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-icon"><Activity size={21} strokeWidth={2.5} /></div><div><strong>NetPulse</strong><span>NETWORK MONITOR</span></div></div>
        <div className="nav-label">WORKSPACE</div>
        <div className="nav-active"><LayoutDashboard size={18} /><span>Overview</span><span className="active-mark" /></div>
        <div className="sidebar-bottom"><div className="sidebar-status"><span className={`status-dot ${error ? 'offline' : 'online'}`} /><div><strong>{error ? 'Connection unavailable' : loading ? 'Connecting' : 'System operational'}</strong><small>Network workspace</small></div></div></div>
      </aside>
      <div className="main-shell">
        <header className="topbar"><div className="breadcrumbs">Workspace <span>/</span> <strong>Overview</strong></div><div className="topbar-right"><span className="environment"><span className={`status-dot ${error ? 'offline' : 'online'}`} />{error ? 'Unavailable' : loading ? 'Connecting' : 'Connected'}</span><span className="user-profile"><strong>{session?.profile.username}</strong><small>{session?.profile.role}</small></span><button className="button secondary logout-button" onClick={logout}>Log out</button></div></header>
        <main className="content">
          <div className="page-heading"><div><div className="eyebrow heading-eyebrow"><span /> NETWORK OVERVIEW</div><h1>Dashboard</h1><p>A clear view of your network devices and their status.</p></div>{session?.profile.role === 'admin' && <button className="button primary add-button" onClick={() => { setSuccess(''); setShowDialog(true) }}><Plus size={18} /> Add device</button>}</div>
          {success && <div className="notice success" role="status"><CheckCircle2 size={18} /><span>{success}</span><button className="icon-button" onClick={() => setSuccess('')} aria-label="Dismiss message"><X size={16} /></button></div>}
          {error && <div className="notice error" role="alert"><AlertCircle size={18} /><span>{error}{data ? ' Summary may be out of date.' : ''}</span><button className="text-button" onClick={refresh}>Try again</button></div>}
          <div className="section-heading"><div><h2>At a glance</h2><p>Your current network inventory</p></div><span className="live-label"><span className={`status-dot ${error ? 'offline' : 'online'}`} /> INVENTORY STATUS</span></div>
          <div className="stats-grid">
            <div className="stat-card"><div className="stat-top"><span>Total devices</span><div className="stat-icon blue"><Database size={19} /></div></div><div className="stat-number">{loading || !summary ? '—' : summary.total_devices}</div><div className="stat-footer"><CircleDot size={15} /> Registered in inventory</div></div>
            <div className="stat-card"><div className="stat-top"><span>Online devices</span><div className="stat-icon green"><ArrowUpRight size={20} /></div></div><div className="stat-number">{loading || !summary ? '—' : summary.online_count}</div><div className="stat-footer"><span className="status-dot online" /> {summary ? `${onlinePercent}% of total devices` : 'Currently available'}</div></div>
            <div className="stat-card"><div className="stat-top"><span>Offline devices</span><div className="stat-icon coral"><ArrowDownRight size={20} /></div></div><div className="stat-number">{loading || !summary ? '—' : summary.offline_count}</div><div className="stat-footer"><span className="status-dot offline" /> Devices requiring attention</div></div>
          </div>
          <section className="inventory" aria-labelledby="inventory-title">
            <div className="inventory-heading"><div><div className="inventory-title"><h2 id="inventory-title">Device inventory</h2><span className="count-badge">{summary ? summary.total_devices : '—'}</span></div><p>All registered devices in your network</p></div><button className="button secondary refresh-button" onClick={() => refresh()} disabled={refreshing} title="Refresh inventory"><RefreshCw size={16} className={refreshing ? 'spin' : ''} /><span>Refresh</span></button></div>
            <div className="inventory-filters">
              <label className="search-control"><span className="visually-hidden">Search devices</span><Search size={16} aria-hidden="true" /><input name="search" value={filters.search} onChange={updateFilter} placeholder="Search name or IP address" /></label>
              <label className="filter-control"><span>Status</span><select name="status" value={filters.status} onChange={updateFilter}><option value="">All</option><option value="online">Online</option><option value="offline">Offline</option></select></label>
              <label className="filter-control"><span>Device type</span><select name="device_type" value={filters.device_type} onChange={updateFilter}><option value="">All</option><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label>
              <button className="button secondary clear-filters" onClick={clearFilters} disabled={!hasFilters}>Clear filters</button>
            </div>
            {loading || refreshing ? <div className="empty-state" role="status"><LoaderCircle className="spin" size={25} /><strong>Loading devices</strong></div> : error && !data ? <div className="empty-state"><AlertCircle size={25} /><strong>Inventory unavailable</strong><span>Check your connection and try again.</span></div> : devices.length === 0 ? hasFilters ? <div className="empty-state"><div className="empty-icon"><Search size={25} /></div><strong>No matching devices</strong><span>Try a different search or clear the filters.</span><button className="button secondary" onClick={clearFilters}>Clear filters</button></div> : <div className="empty-state"><div className="empty-icon"><Network size={25} /></div><strong>No devices yet</strong><span>{session?.profile.role === 'admin' ? 'Add your first device to start building your inventory.' : 'No devices are registered in the inventory.'}</span>{session?.profile.role === 'admin' && <button className="button secondary" onClick={() => setShowDialog(true)}><Plus size={16} /> Add device</button>}</div> : <div className="table-wrap"><table><thead><tr><th scope="col">DEVICE NAME</th><th scope="col">DEVICE ID</th><th scope="col">TYPE</th><th scope="col">IP ADDRESS</th><th scope="col">STATUS</th>{session?.profile.role === 'admin' && <th scope="col">CHANGE STATUS</th>}</tr></thead><tbody>{devices.map((device) => { const Icon = deviceIcons[device.device_type]; return <tr key={device.device_id}><td><div className="device-name"><div className="device-icon"><Icon size={18} /></div><strong>{device.name}</strong></div></td><td className="device-id">{device.device_id}</td><td className="type-cell">{device.device_type}</td><td className="ip-cell">{device.ip_address}</td><td><span className={`status-badge ${device.status}`}><span className={`status-dot ${device.status}`} />{device.status}</span></td>{session?.profile.role === 'admin' && <td><select className="status-select" aria-label={`Change status for ${device.name} (${device.device_id})`} value={device.status} disabled={Boolean(updatingDevice)} onChange={(event) => selectStatus(device.device_id, event.target.value)}><option value="online">Online</option><option value="offline">Offline</option></select></td>}</tr> })}</tbody></table></div>}
            {!loading && !refreshing && !error && data && devices.length > 0 && <div className="table-footer">Showing {devices.length} {devices.length === 1 ? 'device' : 'devices'} <span><ShieldCheck size={15} /> Inventory synced</span></div>}
          </section>
          <Analytics key={refreshVersion} />
          <footer className="page-footer"><span>NETPULSE <span className="footer-separator">/</span> NETWORK MONITOR</span><span>Network overview</span></footer>
        </main>
      </div>
      {showDialog && <RegistrationDialog onClose={() => setShowDialog(false)} onRegistered={registered} />}
    </div>
  )
}

export default function App() {
  const { session } = useAuth()
  return session ? <Dashboard /> : <LoginPage />
}
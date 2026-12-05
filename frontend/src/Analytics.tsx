import { useEffect, useState } from 'react'
import { AlertCircle, LoaderCircle } from 'lucide-react'
import { useAuth } from './auth-context'
import type { DeviceAnalytics, DeviceStatus, DeviceType } from './api'

const deviceTypes: DeviceType[] = ['router', 'switch', 'server']

function getGroupCount(data: DeviceAnalytics, type: DeviceType, status: DeviceStatus): number {
  return data.counts_by_type_and_status
    .filter((group) => group.device_type === type && group.status === status)
    .reduce((sum, group) => sum + group.count, 0)
}

export default function Analytics() {
  const { session } = useAuth()
  const [data, setData] = useState<DeviceAnalytics | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [retryVersion, setRetryVersion] = useState(0)

  useEffect(() => {
    let active = true
    if (!session) return
    session.api.getDeviceAnalytics().then((result) => {
      if (active) {
        setData(result)
        setError('')
      }
    }).catch((failure) => {
      if (active) setError(failure instanceof Error ? failure.message : 'Unable to load analytics.')
    }).finally(() => {
      if (active) setLoading(false)
    })
    return () => { active = false }
  }, [retryVersion, session])

  function retry() {
    setLoading(true)
    setError('')
    setRetryVersion((version) => version + 1)
  }

  return (
    <div className="analytics-sections">
      {loading ? (
        <div className="analytics-state" role="status"><LoaderCircle className="spin" size={20} /> Loading analytics</div>
      ) : error || !data ? (
        <div className="analytics-state analytics-error" role="alert">
          <AlertCircle size={20} /> <span>Analytics unavailable. {error}</span>
          <button type="button" className="text-button" onClick={retry}>Try again</button>
        </div>
      ) : (
        <>
          <section className="analytics-panel" aria-labelledby="device-analytics-title">
            <div className="analytics-heading">
              <div><h2 id="device-analytics-title">Device analytics</h2><p>Device status by type across your inventory</p></div>
              <div className="analytics-legend"><span><i className="status-dot online" /> Online</span><span><i className="status-dot offline" /> Offline</span></div>
            </div>
            {data.total_devices === 0 ? <p className="analytics-empty">No devices to analyze yet.</p> : (
              <div className="analytics-bars">
                {deviceTypes.map((type) => {
                  const online = getGroupCount(data, type, 'online')
                  const offline = getGroupCount(data, type, 'offline')
                  const total = online + offline
                  return (
                    <div className="analytics-bar-row" key={type}>
                      <div className="analytics-bar-label"><strong>{type}</strong><span>{online} online / {offline} offline</span></div>
                      <div className="analytics-track" role="img" aria-label={`${type}: ${online} online, ${offline} offline`}>
                        {total > 0 && <><span className="analytics-online" style={{ width: `${online / total * 100}%` }} /><span className="analytics-offline" style={{ width: `${offline / total * 100}%` }} /></>}
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </section>
          <section className="analytics-panel" aria-labelledby="alert-analytics-title">
            <div className="analytics-heading"><div><h2 id="alert-analytics-title">Alert analytics</h2><p>Offline alerts across your network</p></div></div>
            <div className="alert-totals">
              <div><span>Total alerts</span><strong>{data.total_alerts}</strong></div>
              <div><span>Devices with repeated alerts</span><strong>{data.repeated_alert_devices.length}</strong></div>
            </div>
            <div className="alert-details">
              <div className="alert-detail">
                <h3>Repeated-alert devices</h3>
                {data.repeated_alert_devices.length === 0 ? <p className="analytics-empty">No devices with repeated alerts.</p> : (
                  <div className="table-wrap"><table><thead><tr><th scope="col">DEVICE ID</th><th scope="col">ALERTS</th></tr></thead><tbody>
                    {data.repeated_alert_devices.map((device) => <tr key={device.device_id}><td className="device-id">{device.device_id}</td><td>{device.alert_count}</td></tr>)}
                  </tbody></table></div>
                )}
              </div>
              <div className="alert-detail">
                <h3>Latest alerts</h3>
                {data.latest_alerts.length === 0 ? <p className="analytics-empty">No alerts for current devices.</p> : (
                  <div className="alert-cards">{data.latest_alerts.map((alert) => (
                    <article className="alert-card" key={alert.device_id}>
                      <strong>{alert.device_id}</strong><p>{alert.message}</p><time dateTime={alert.timestamp}>{alert.timestamp}</time>
                    </article>
                  ))}</div>
                )}
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  )
}

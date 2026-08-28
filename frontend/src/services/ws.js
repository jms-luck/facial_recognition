import { useEffect, useRef } from 'react'
import { WS_BASE } from './api.js'

export function useLiveSocket(onMessage) {
  const handlerRef = useRef(onMessage)
  handlerRef.current = onMessage

  useEffect(() => {
    let socket
    let reconnectTimer
    let closed = false

    const connect = () => {
      socket = new WebSocket(`${WS_BASE}/ws`)
      socket.onmessage = (evt) => {
        try {
          const data = JSON.parse(evt.data)
          handlerRef.current?.(data)
        } catch {
          // ignore malformed frames
        }
      }
      socket.onclose = () => {
        if (!closed) reconnectTimer = setTimeout(connect, 2000)
      }
      socket.onerror = () => socket.close()
    }

    connect()
    return () => {
      closed = true
      clearTimeout(reconnectTimer)
      socket?.close()
    }
  }, [])
}

import {useEffect, useState} from "react"
import {studentService} from "../services/endpoints"
import {buildTicketPayload, enrichTicket, mapNotifications, mapServiceGroups} from "../adapters/ticketAdapter"
import {useSession} from "./useSession"

export function useDashboardData() {
  const {user, refreshUser} = useSession()
  const [state, setState] = useState({loading: true, error: "", me: user, summary: null, active: [], notes: [], services: []})

  useEffect(() => {
    let alive = true
    let timer
    async function load() {
      try {
        const [me, summary, tickets, services, notes] = await Promise.all([
          refreshUser(),
          studentService.summary(),
          studentService.tickets("active"),
          studentService.services(),
          studentService.notifications(false),
        ])
        if (!alive) return
        setState({
          loading: false,
          error: "",
          me,
          summary,
          services,
          active: tickets.map((t) => enrichTicket(t, services, summary)),
          notes: mapNotifications(notes.slice(0, 5)),
        })
        timer = setTimeout(load, 8000)
      } catch (err) {
        if (!alive) return
        setState((s) => ({...s, loading: false, error: err.message}))
      }
    }
    load()
    return () => { alive = false; clearTimeout(timer) }
  }, [])

  return state
}

export function useSubmissionData() {
  const [services, setServices] = useState([])
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState(null)

  useEffect(() => {
    studentService.services()
      .then(setServices)
      .catch((err) => setError(err.message))
  }, [])

  const groups = mapServiceGroups(services)

  async function submit(service, formElement) {
    setBusy(true)
    setError("")
    try {
      const {payload, files} = buildTicketPayload(service, formElement)
      const ticket = await studentService.createTicket(payload, files)
      const enriched = enrichTicket(ticket, services, null)
      setCreated(enriched)
      return enriched
    } catch (err) {
      setError(err.message)
      return null
    } finally {
      setBusy(false)
    }
  }

  return {services, groups, error, setError, busy, created, submit}
}

export function useTicketDetail(ticketId) {
  const [state, setState] = useState({loading: true, error: "", ticket: null, busy: false})
  const [rev, setRev] = useState(0)

  useEffect(() => {
    let alive = true
    async function load() {
      try {
        const [services, summary] = await Promise.all([
          studentService.services(),
          studentService.summary(),
        ])
        let targetId = ticketId
        if (!targetId) {
          const active = await studentService.tickets("active")
          targetId = active[0]?.ticket_id || (await studentService.tickets("history"))[0]?.ticket_id
        }
        if (!targetId) {
          if (alive) setState({loading: false, error: "", ticket: null, busy: false})
          return
        }
        const detail = await studentService.ticketDetail(targetId)
        if (!alive) return
        setState({loading: false, error: "", ticket: enrichTicket(detail, services, summary), busy: false})
      } catch (err) {
        if (!alive) return
        setState({loading: false, error: err.message, ticket: null, busy: false})
      }
    }
    load()
    return () => { alive = false }
  }, [ticketId, rev])

  async function cancel() {
    if (!state.ticket) return false
    setState((s) => ({...s, busy: true, error: ""}))
    try {
      await studentService.cancelTicket(state.ticket.ticket_id, state.ticket.version)
      setRev((n) => n + 1)
      return true
    } catch (err) {
      setState((s) => ({...s, busy: false, error: err.message}))
      return false
    }
  }

  return {...state, cancel, reload: () => setRev((n) => n + 1)}
}

export function useHistoryData() {
  const [state, setState] = useState({loading: true, error: "", items: []})

  useEffect(() => {
    Promise.all([studentService.tickets("history"), studentService.services()])
      .then(([tickets, services]) => {
        setState({loading: false, error: "", items: tickets.map((t) => enrichTicket(t, services, null))})
      })
      .catch((err) => setState({loading: false, error: err.message, items: []}))
  }, [])

  return state
}

export function useNotificationsData() {
  const [state, setState] = useState({loading: true, error: "", items: []})
  const [rev, setRev] = useState(0)

  useEffect(() => {
    studentService.notifications(false)
      .then((notes) => setState({loading: false, error: "", items: mapNotifications(notes)}))
      .catch((err) => setState({loading: false, error: err.message, items: []}))
  }, [rev])

  async function markRead(notification) {
    if (!notification.read_at) {
      await studentService.markNotificationRead(notification.notification_id)
      setRev((n) => n + 1)
    }
    if (notification.ticket_id) {
      window.location.hash = `tiket/${notification.ticket_id}`
    }
  }

  return {...state, markRead}
}

import {useEffect, useState} from "react"
import {adminService} from "../services/endpoints"
import {loadAdminTable, mapVisualisasiStages, mutateAdminRow} from "../adapters/adminAdapter"

export function useAdminSummary() {
  const [state, setState] = useState({loading: true, error: "", report: null, agents: [], queue: null})

  useEffect(() => {
    let alive = true
    Promise.all([adminService.report(), adminService.agents(), adminService.queue()])
      .then(([report, agents, queue]) => {
        if (alive) setState({loading: false, error: "", report, agents, queue})
      })
      .catch((err) => {
        if (alive) setState({loading: false, error: err.message, report: null, agents: [], queue: null})
      })
    return () => { alive = false }
  }, [])

  return state
}

export function useAdminTable(id) {
  const [state, setState] = useState({loading: true, error: "", judul: id, kolom: [], baris: [], records: [], catatan: []})
  const [rev, setRev] = useState(0)

  useEffect(() => {
    let alive = true
    loadAdminTable(id)
      .then((tbl) => { if (alive) setState({loading: false, error: "", ...tbl}) })
      .catch((err) => { if (alive) setState((s) => ({...s, loading: false, error: err.message})) })
    return () => { alive = false }
  }, [id, rev])

  async function mutate(jenis, rowIndex, values) {
    setState((s) => ({...s, error: ""}))
    try {
      await mutateAdminRow(id, jenis, state.records[rowIndex], values)
      if (jenis !== "PDF" && jenis !== "Excel") setRev((n) => n + 1)
      return true
    } catch (err) {
      setState((s) => ({...s, error: err.message}))
      return false
    }
  }

  return {...state, mutate, reload: () => setRev((n) => n + 1)}
}

export function useAdminVisualisasi() {
  const [state, setState] = useState({loading: true, error: "", stages: []})

  useEffect(() => {
    let alive = true
    Promise.all([adminService.queue(), adminService.simulate({max_concurrency: 3, enable_aging: true})])
      .then(([queue, sim]) => {
        if (alive) setState({loading: false, error: "", stages: mapVisualisasiStages(queue, sim)})
      })
      .catch((err) => {
        if (alive) setState({loading: false, error: err.message, stages: []})
      })
    return () => { alive = false }
  }, [])

  return state
}

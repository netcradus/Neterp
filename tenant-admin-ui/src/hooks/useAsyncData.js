import { useCallback, useEffect, useRef, useState } from 'react'

export function useAsyncData(loader, deps = []) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [tick, setTick] = useState(0)
  const loaderRef = useRef(loader)

  useEffect(() => {
    loaderRef.current = loader
  })

  const depsKey = JSON.stringify(deps)

  const reload = useCallback(() => {
    setLoading(true)
    setError('')
    setTick((n) => n + 1)
  }, [])

  useEffect(() => {
    let active = true
    Promise.resolve()
      .then(() => loaderRef.current())
      .then((result) => {
        if (!active) return
        setData(result)
        setError('')
        setLoading(false)
      })
      .catch((err) => {
        if (!active) return
        setError(err?.message || 'Unable to load data.')
        setLoading(false)
      })
    return () => {
      active = false
    }
  }, [depsKey, tick])

  return { data, setData, loading, error, reload }
}

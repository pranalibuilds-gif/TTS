import { useEffect, useState } from 'react'
import { api, ApiError } from '../api/client'

function excerpt(text) {
  return text.replace(/\s+/gu, ' ').trim()
}

export default function HistoryPanel({ token, refreshKey, onPlay, activeId }) {
  const [filter, setFilter] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)
  const [result, setResult] = useState(null)
  const [busyId, setBusyId] = useState('')
  const queryKey = `${token}:${filter}:${refreshKey}:${reloadKey}`
  const visibleResult = result?.key === queryKey ? result : null
  const items = visibleResult?.items || []
  const total = visibleResult?.total || 0
  const loading = visibleResult === null
  const error = visibleResult?.error || ''

  useEffect(() => {
    let active = true
    api
      .listGenerations(token, filter)
      .then((response) => {
        if (!active) return
        setResult({
          key: queryKey,
          items: response.generations,
          total: response.total,
          error: '',
        })
      })
      .catch((requestError) => {
        if (!active) return
        setResult({
          key: queryKey,
          items: [],
          total: 0,
          error: requestError instanceof ApiError ? requestError.message : 'History could not load.',
        })
      })
    return () => {
      active = false
    }
  }, [filter, queryKey, token])

  async function toggleFavorite(item) {
    setBusyId(item.id)
    try {
      await api.toggleFavorite(token, item.id, !item.is_favorite)
      setReloadKey((key) => key + 1)
    } catch (requestError) {
      setResult({
        key: queryKey,
        items,
        total,
        error: requestError instanceof ApiError ? requestError.message : 'Favorite could not update.',
      })
    } finally {
      setBusyId('')
    }
  }

  async function remove(item) {
    setBusyId(item.id)
    try {
      await api.deleteGeneration(token, item.id)
      if (activeId === item.id) onPlay(null)
      setReloadKey((key) => key + 1)
    } catch (requestError) {
      setResult({
        key: queryKey,
        items,
        total,
        error: requestError instanceof ApiError ? requestError.message : 'Generation could not delete.',
      })
    } finally {
      setBusyId('')
    }
  }

  return (
    <section className="history-card" aria-labelledby="history-heading">
      <div className="section-heading history-heading">
        <div>
          <span className="step-label">YOUR LIBRARY</span>
          <h2 id="history-heading">Recent listens <span className="count-pill">{total}</span></h2>
        </div>
        <div className="filter-tabs" role="tablist" aria-label="Generation filter">
          <button
            aria-selected={!filter}
            className={!filter ? 'filter-tab active' : 'filter-tab'}
            onClick={() => setFilter(false)}
            role="tab"
            type="button"
          >
            All
          </button>
          <button
            aria-selected={filter}
            className={filter ? 'filter-tab active' : 'filter-tab'}
            onClick={() => setFilter(true)}
            role="tab"
            type="button"
          >
            <span aria-hidden="true">★</span> Favorites
          </button>
        </div>
      </div>
      {error && <p className="inline-error" role="alert">{error}</p>}
      {loading ? (
        <div className="history-empty">Loading your library…</div>
      ) : items.length === 0 ? (
        <div className="history-empty">
          <span aria-hidden="true">◌</span>
          <strong>{filter ? 'No favorites yet' : 'A little quiet in here'}</strong>
          <p>{filter ? 'Favorite a generation to keep it close.' : 'Create your first audio to see it here.'}</p>
        </div>
      ) : (
        <ul className="history-list">
          {items.map((item) => (
            <li className={activeId === item.id ? 'history-item selected' : 'history-item'} key={item.id}>
              <button
                aria-label={`Play generation from ${new Date(item.created_at).toLocaleDateString()}`}
                className="history-play"
                onClick={() => onPlay(item)}
                type="button"
              >
                {activeId === item.id ? 'Ⅱ' : '▶'}
              </button>
              <button className="history-copy" onClick={() => onPlay(item)} type="button">
                <span className="history-excerpt">{excerpt(item.text)}</span>
                <span className="history-details">
                  {item.language_code} · {item.char_count.toLocaleString()} chars ·{' '}
                  {new Date(item.created_at).toLocaleDateString()}
                </span>
              </button>
              <button
                aria-label={item.is_favorite ? 'Remove from favorites' : 'Add to favorites'}
                className={item.is_favorite ? 'icon-button favorite active' : 'icon-button favorite'}
                disabled={busyId === item.id}
                onClick={() => toggleFavorite(item)}
                title={item.is_favorite ? 'Remove favorite' : 'Add favorite'}
                type="button"
              >
                {item.is_favorite ? '★' : '☆'}
              </button>
              <button
                aria-label="Delete generation"
                className="icon-button delete-button"
                disabled={busyId === item.id}
                onClick={() => remove(item)}
                title="Delete generation"
                type="button"
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

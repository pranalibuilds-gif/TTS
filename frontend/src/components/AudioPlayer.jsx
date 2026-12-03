import { useEffect, useState } from 'react'
import { api, ApiError } from '../api/client'

export default function AudioPlayer({ generation, token }) {
  const [audioResult, setAudioResult] = useState(null)
  const generationId = generation?.id
  const audioUrl = generationId && audioResult?.id === generationId ? audioResult.url : ''
  const error = generationId && audioResult?.id === generationId ? audioResult.error : ''
  const loading = Boolean(generationId && audioResult?.id !== generationId)

  useEffect(() => {
    if (!generationId || !token) return undefined

    let cancelled = false
    let createdUrl = ''
    api
      .fetchGenerationAudioBlob(token, generationId)
      .then((blob) => {
        if (cancelled) return
        createdUrl = URL.createObjectURL(blob)
        setAudioResult({ id: generationId, url: createdUrl, error: '' })
      })
      .catch((requestError) => {
        if (cancelled) return
        setAudioResult({
          id: generationId,
          url: '',
          error:
            requestError instanceof ApiError
              ? requestError.message
              : 'Audio could not be loaded.',
        })
      })

    return () => {
      cancelled = true
      if (createdUrl) URL.revokeObjectURL(createdUrl)
    }
  }, [generationId, token])

  function download() {
    if (!audioUrl || !generation) return
    const link = document.createElement('a')
    link.href = audioUrl
    link.download = `tts-${generation.id}.mp3`
    document.body.appendChild(link)
    link.click()
    link.remove()
  }

  if (!generation) {
    return (
      <section className="player-card player-empty" aria-label="Audio player">
        <div className="player-empty-icon" aria-hidden="true">♫</div>
        <div>
          <span className="step-label">YOUR AUDIO</span>
          <p>Your next listen will appear here.</p>
        </div>
      </section>
    )
  }

  return (
    <section className="player-card" aria-label="Audio player">
      <div className="player-head">
        <div className="player-art" aria-hidden="true">
          <span>♫</span>
        </div>
        <div className="player-meta">
          <span className="step-label">NOW PLAYING</span>
          <h2>{generation.language_code} · {generation.voice_name}</h2>
          <span className="player-date">
            {new Date(generation.created_at).toLocaleString()}
          </span>
        </div>
        <span className="provider-tag">
          <span className={generation.provider_mode === 'fake' ? 'status-dot demo' : 'status-dot'} />
          {generation.provider_mode === 'fake' ? 'Fake test audio' : 'Google TTS'}
        </span>
      </div>
      {generation.provider_mode === 'fake' && (
        <p className="demo-notice player-notice">
          This is the offline MP3 fixture. Switch to Google TTS in backend settings for real speech.
        </p>
      )}
      {loading && <div className="audio-loading">Loading private audio…</div>}
      {error && <p className="inline-error" role="alert">{error}</p>}
      {audioUrl && (
        <div className="audio-controls">
          <audio controls preload="metadata" src={audioUrl}>
            Your browser does not support audio playback.
          </audio>
          <button className="button button-secondary download-button" onClick={download} type="button">
            <span aria-hidden="true">↓</span> Download MP3
          </button>
        </div>
      )}
    </section>
  )
}

import { useEffect, useState } from 'react'
import { api, ApiError } from '../api/client'

const LANGUAGES = [
  ['en-US', 'English (US)'],
  ['hi-IN', 'Hindi'],
  ['mr-IN', 'Marathi'],
  ['gu-IN', 'Gujarati'],
  ['es-ES', 'Spanish'],
  ['fr-FR', 'French'],
  ['de-DE', 'German'],
]

export default function VoiceSelector({ token, text, onGenerated }) {
  const [language, setLanguage] = useState('en-US')
  const [voiceResult, setVoiceResult] = useState(null)
  const [voiceName, setVoiceName] = useState('')
  const [generating, setGenerating] = useState(false)
  const [voiceError, setVoiceError] = useState('')

  useEffect(() => {
    let active = true
    api
      .getVoices(token, language)
      .then((result) => {
        if (!active) return
        setVoiceResult({
          language,
          voices: result.voices,
          providerMode: result.provider_mode,
        })
        setVoiceName((current) =>
          result.voices.some((voice) => voice.voice_name === current)
            ? current
            : result.voices[0]?.voice_name || '',
        )
      })
      .catch((error) => {
        if (!active) return
        setVoiceError(error instanceof ApiError ? error.message : 'Could not load voices.')
        setVoiceResult({ language, voices: [], providerMode: 'fake' })
      })
    return () => {
      active = false
    }
  }, [language, token])

  const currentResult = voiceResult?.language === language ? voiceResult : null
  const voices = currentResult?.voices || []
  const providerMode = currentResult?.providerMode || 'fake'
  const loadingVoices = currentResult === null

  function changeLanguage(nextLanguage) {
    setVoiceError('')
    setLanguage(nextLanguage)
  }

  async function generate() {
    setVoiceError('')
    setGenerating(true)
    try {
      const generation = await api.createGeneration(token, {
        text,
        language_code: language,
        voice_name: voiceName,
      })
      onGenerated(generation)
    } catch (error) {
      setVoiceError(
        error instanceof ApiError ? error.message : 'Speech could not be generated.',
      )
    } finally {
      setGenerating(false)
    }
  }

  const canGenerate =
    Boolean(text.trim()) &&
    Array.from(text).length <= 5000 &&
    new TextEncoder().encode(text).length <= 5000 &&
    Boolean(voiceName) &&
    !loadingVoices &&
    !generating

  return (
    <section className="voice-card" aria-labelledby="voice-heading">
      <div className="section-heading compact">
        <div>
          <span className="step-label">02 / VOICE</span>
          <h2 id="voice-heading">Set the tone</h2>
        </div>
        <span className="provider-tag">
          <span className={providerMode === 'fake' ? 'status-dot demo' : 'status-dot'} />
          {providerMode === 'fake' ? 'Offline demo' : 'Google Cloud'}
        </span>
      </div>
      <div className="voice-fields">
        <div className="field">
          <label htmlFor="language">Language</label>
          <select
            id="language"
            onChange={(event) => changeLanguage(event.target.value)}
            value={language}
          >
            {LANGUAGES.map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="voice">Voice</label>
          <select
            disabled={loadingVoices || voices.length === 0}
            id="voice"
            onChange={(event) => setVoiceName(event.target.value)}
            value={voiceName}
          >
            {loadingVoices ? (
              <option value="">Loading voices…</option>
            ) : voices.length === 0 ? (
              <option value="">No voices available</option>
            ) : (
              voices.map((voice) => (
                <option key={voice.voice_name} value={voice.voice_name}>
                  {voice.display_name} · {voice.gender.toLowerCase()}
                </option>
              ))
            )}
          </select>
        </div>
      </div>
      {providerMode === 'fake' && (
        <p className="demo-notice">
          Demo mode is on. Generated audio is a playable silent fixture, not synthesized speech.
        </p>
      )}
      {voiceError && <p className="inline-error" role="alert">{voiceError}</p>}
      <button
        className="button button-primary generate-button"
        disabled={!canGenerate}
        onClick={generate}
        type="button"
      >
        {generating ? (
          <>
            <span className="spinner" /> Creating audio…
          </>
        ) : (
          <>
            <span aria-hidden="true">◖</span> Generate speech
          </>
        )}
      </button>
    </section>
  )
}

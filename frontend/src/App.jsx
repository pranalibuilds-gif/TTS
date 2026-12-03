import { useCallback, useEffect, useState } from 'react'
import { api } from './api/client'
import AuthForm from './components/AuthForm'
import AudioPlayer from './components/AudioPlayer'
import HistoryPanel from './components/HistoryPanel'
import TextEditor from './components/TextEditor'
import VoiceSelector from './components/VoiceSelector'
import { useAuth } from './context/useAuth'

function Brand({ inverse = false }) {
  return (
    <span className={inverse ? 'brand brand-inverse' : 'brand'} aria-label="Voxa">
      <span className="brand-mark" aria-hidden="true">
        <span />
        <span />
        <span />
        <span />
      </span>
      <span>voxa<span className="brand-period">.</span></span>
    </span>
  )
}

function SignInScreen() {
  return (
    <main className="auth-page">
      <div className="auth-art" aria-hidden="true">
        <div className="art-topline">
          <Brand inverse />
          <span className="art-label">A LITTLE MORE HUMAN, BY DESIGN</span>
        </div>
        <div className="art-copy">
          <span className="eyebrow light">WORDS, MEET SOUND</span>
          <h2>Listen to<br />what matters.</h2>
          <p>Turn the things you read into a moment you can hear, wherever the day takes you.</p>
        </div>
        <div className="sound-art">
          <div className="sound-orbit orbit-one" />
          <div className="sound-orbit orbit-two" />
          <div className="sound-core">♫</div>
          <div className="sound-caption">a quieter way to take it in</div>
        </div>
        <span className="art-footer">VOXA · YOUR PERSONAL READING STUDIO</span>
      </div>
      <div className="auth-side">
        <div className="mobile-brand"><Brand /></div>
        <AuthForm />
        <p className="auth-footnote">Made for the words you want to keep.</p>
      </div>
    </main>
  )
}

function Studio() {
  const { token, user, logout } = useAuth()
  const [text, setText] = useState('')
  const [activeGeneration, setActiveGeneration] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [apiStatus, setApiStatus] = useState('checking')
  const [welcome, setWelcome] = useState(true)

  useEffect(() => {
    let active = true
    api
      .health()
      .then(() => {
        if (active) setApiStatus('online')
      })
      .catch(() => {
        if (active) setApiStatus('offline')
      })
    return () => {
      active = false
    }
  }, [])

  const handlePlay = useCallback((generation) => {
    setActiveGeneration(generation)
  }, [])

  function handleGenerated(generation) {
    setActiveGeneration(generation)
    setRefreshKey((key) => key + 1)
    setWelcome(false)
  }

  return (
    <div className="studio-page">
      <header className="topbar">
        <div className="topbar-inner">
          <Brand />
          <div className="topbar-right">
            <span className="connection-status">
              <span className={`status-dot ${apiStatus === 'offline' ? 'offline' : ''}`} />
              {apiStatus === 'checking' ? 'Connecting' : apiStatus === 'online' ? 'All systems ready' : 'API unavailable'}
            </span>
            <span className="topbar-divider" />
            <div className="account-chip">
              <span className="avatar">{user?.email?.[0]?.toUpperCase() || 'U'}</span>
              <span className="account-email">{user?.email}</span>
            </div>
            <button className="logout-button" onClick={logout} type="button">Sign out</button>
          </div>
        </div>
      </header>

      <main className="studio-main">
        <section className="welcome-row">
          <div>
            <span className="eyebrow">YOUR PERSONAL READING STUDIO</span>
            <h1>{welcome ? 'Give your words a voice.' : 'Make something worth hearing.'}</h1>
            <p>Settle in, paste your text, and let it find its rhythm.</p>
          </div>
          <div className="welcome-decoration" aria-hidden="true">
            <span>listen</span><span>closer</span><span>◖</span>
          </div>
        </section>

        <div className="studio-grid">
          <div className="compose-column">
            <TextEditor text={text} onChange={setText} />
            <VoiceSelector token={token} text={text} onGenerated={handleGenerated} />
            <AudioPlayer generation={activeGeneration} token={token} />
          </div>
          <HistoryPanel
            activeId={activeGeneration?.id}
            onPlay={handlePlay}
            refreshKey={refreshKey}
            token={token}
          />
        </div>
        <footer className="studio-footer">
          <span>Voxa <span className="brand-period">·</span> A quieter way to take it in.</span>
          <span>Private by default. Your audio is yours.</span>
        </footer>
      </main>
    </div>
  )
}

export default function App() {
  const { token } = useAuth()
  return token ? <Studio /> : <SignInScreen />
}

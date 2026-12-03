const MAX_CHARS = 5000
const MAX_BYTES = 5000

export default function TextEditor({ text, onChange }) {
  const charCount = Array.from(text).length
  const byteCount = new TextEncoder().encode(text).length
  const wordCount = text.trim() ? text.trim().split(/\s+/u).length : 0
  const nearByteLimit = byteCount >= MAX_BYTES * 0.8
  const overLimit = charCount > MAX_CHARS || byteCount > MAX_BYTES

  return (
    <section className="editor-card" aria-labelledby="editor-heading">
      <div className="section-heading">
        <div>
          <span className="step-label">01 / YOUR TEXT</span>
          <h2 id="editor-heading">What would you like to hear?</h2>
        </div>
        <button
          className="text-button"
          disabled={!text}
          onClick={() => onChange('')}
          type="button"
        >
          Clear text
        </button>
      </div>
      <label className="sr-only" htmlFor="speech-text">
        Text to turn into speech
      </label>
      <textarea
        className={overLimit ? 'text-area over-limit' : 'text-area'}
        id="speech-text"
        onChange={(event) => onChange(event.target.value)}
        placeholder="Paste an article, your notes, or a thought you want to hear out loud…"
        value={text}
      />
      <div className="editor-footer">
        <span className="word-count">{wordCount} words</span>
        <div className="limit-counts" aria-live="polite">
          <span className={charCount > MAX_CHARS ? 'counter over' : 'counter'}>
            {charCount.toLocaleString()} / {MAX_CHARS.toLocaleString()} chars
          </span>
          <span className={nearByteLimit ? 'counter bytes near' : 'counter bytes'}>
            {byteCount.toLocaleString()} / {MAX_BYTES.toLocaleString()} bytes
          </span>
        </div>
      </div>
      {overLimit && (
        <p className="inline-error" role="alert">
          This text is over the limit. Shorten it before generating speech.
        </p>
      )}
    </section>
  )
}

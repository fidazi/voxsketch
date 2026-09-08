import { useAudioRecorder } from "../hooks/useAudioRecorder";

export function VoiceRecorder({ busy, onSubmit }: { busy: boolean; onSubmit: (blob: Blob) => void }) {
  const audio = useAudioRecorder();
  return <section className="panel">
    <h2>Witness voice description</h2>
    <p>Describe only what you remember: approximate age, face shape, hair, eyes and visible marks.</p>
    {audio.error && <p className="alert" role="alert">{audio.error}</p>}
    <p role="status" className="recording-status">{audio.status === "recording" ? "● Recording" : audio.status} · {Math.floor(audio.seconds / 60)}:{String(audio.seconds % 60).padStart(2, "0")}</p>
    {audio.url && (
  <>
    <audio
      key={audio.url}
      controls
      preload="metadata"
      src={audio.url}
      aria-label="Preview your recorded description"
    />

    {audio.blob && (
      <p className="muted">
        Recording size: {(audio.blob.size / 1024).toFixed(1)} KB
        {" · "}
        Format: {audio.blob.type || "unknown"}
      </p>
    )}
  </>
)}
    <div className="actions">
      {(audio.status === "idle" || audio.status === "requesting") && <button className="primary-button" disabled={busy || audio.status === "requesting"} onClick={() => void audio.start()}>Start Recording</button>}
      {audio.status === "recording" && <button className="primary-button" onClick={audio.stop}>Stop Recording</button>}
      {audio.status === "ready" && <><button disabled={busy} onClick={audio.reset}>Re-record</button><button className="primary-button" disabled={busy || !audio.blob} onClick={() => audio.blob && onSubmit(audio.blob)}>Submit Recording</button></>}
    </div>
    <p className="muted">Stop and play back your recording before submitting. Maximum upload: 25 MB.</p>
  </section>;
}

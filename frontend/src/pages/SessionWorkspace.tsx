import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AttributeForm, AttributeSummary } from "../components/AttributeForm";
import { VoiceRecorder } from "../components/VoiceRecorder";
import { fileUrl, workflowApi } from "../services/api";
import type { FacialAttributes, WorkflowState } from "../types/workflow";

const stages = ["voice", "transcript", "attributes", "result"];
const labels = ["Voice", "Transcript", "AI Attributes", "Generate"];

export function SessionWorkspace() {
  const { id = "", stage = "voice" } = useParams();
  const navigate = useNavigate();
  const [state, setState] = useState<WorkflowState | null>(null);
  const [text, setText] = useState("");
  const [draft, setDraft] = useState<FacialAttributes | null>(null);
  const [resolved, setResolved] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const path = (next: string) => `/sessions/${id}/${next}`;

  function accept(next: WorkflowState) {
    setState(next); setText(next.transcript?.corrected_text ?? next.transcript?.raw_text ?? "");
    setDraft(next.attributes?.attributes_json ?? null); setResolved(false);
  }
  useEffect(() => {
    let active = true;
    setState(null); setError(null);
    workflowApi.state(id).then(next => { if (active) accept(next); }).catch(err => { if (active) setError(err instanceof Error ? err.message : "Unable to load session"); });
    return () => { active = false; };
  }, [id]);
  useEffect(() => {
    if (state?.status !== "generating") return;
    const timer = window.setInterval(() => {
      workflowApi.state(id).then(accept).catch(err => setError(err instanceof Error ? err.message : "Unable to refresh generation status"));
    }, 4000);
    return () => clearInterval(timer);
  }, [id, state?.status]);

  async function run(label: string, action: () => Promise<void>) {
    setBusy(label); setError(null); setNotice("");
    try { await action(); }
    catch (err) {
      setError(err instanceof Error ? err.message : "The operation failed. Please retry.");
      // Preserve local edits on failure; refresh only persisted workflow references.
      try { setState(await workflowApi.state(id)); } catch { /* Keep the original actionable error. */ }
    } finally { setBusy(""); }
  }
  const locked = Boolean(busy) || state?.status === "generating";
  const transcript = state?.transcript;
  const attributes = state?.attributes;
  const transcriptDirty = text !== (transcript?.corrected_text ?? transcript?.raw_text ?? "");
  const attributesDirty = JSON.stringify(draft) !== JSON.stringify(attributes?.attributes_json);
  function cleanAttributes(value: FacialAttributes): FacialAttributes {
    const next = structuredClone(value);
    for (const key of ["accessories", "visible_marks", "free_text_notes"] as const) next[key] = next[key].map(item => item.trim()).filter(Boolean);
    return next;
  }
  async function extract() { await workflowApi.extract(id); accept(await workflowApi.state(id)); navigate(path("attributes")); }
  async function submit(blob: Blob) {
    const recording = await workflowApi.upload(id, blob);
    setState(await workflowApi.state(id));
    await workflowApi.transcribe(id, recording.id);
    accept(await workflowApi.state(id)); navigate(path("transcript"));
  }
  if (!stages.includes(stage)) return <main className="workspace"><h2>Page not found</h2><Link to="/">Return to dashboard</Link></main>;
  return <main>
    <header className="topbar"><Link className="brand" to="/"><span className="brand-mark">V</span><span>VOXSKETCH<small>FORENSIC COMPOSITE SYSTEM</small></span></Link><span className="phase-badge">Initial composite · 30% phase</span></header>
    <div className="workspace session-workspace">
      <Link to="/">← Return to dashboard</Link><p className="session-id">SESSION {id}</p>
      <nav className="steps" aria-label="Session progress">{stages.map((item, index) => {
        const enabled = index === 0 || index === 1 && Boolean(transcript) || index === 2 && Boolean(attributes && transcript?.confirmed) || index === 3 && Boolean(attributes?.confirmed || state?.image);
        const completed = index === 0 ? Boolean(state?.recording) : index === 1 ? Boolean(transcript?.confirmed) : index === 2 ? Boolean(attributes?.confirmed) : Boolean(state?.image);
        return enabled && !locked ? <Link key={item} className={item === stage ? "active" : completed ? "complete" : ""} aria-current={item === stage ? "step" : undefined} to={path(item)}>{completed ? "✓" : index + 1}. {labels[index]}</Link> : <span key={item} className={item === stage ? "active" : ""}>{index + 1}. {labels[index]}</span>;
      })}</nav>
      {error && <p className="alert" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}
      {(busy || state?.status === "generating") && <p className="notice" role="status">{busy || "Generating initial image…"} Please wait; real models may take several minutes.</p>}
      {!state ? <p>{error ? "Session could not be loaded." : "Loading session…"}</p> : <>
        {state.mock_mode && stage !== "result" && <p className="notice">Mock mode is active: transcription returns a sample description and generation returns a labeled placeholder. Review and edit the sample as needed.</p>}
        {stage === "voice" && <>
          <VoiceRecorder key={id} busy={locked} onSubmit={blob => void run("Uploading and transcribing…", () => submit(blob))} />
          {state.recording && <section className="panel"><h3>Latest saved recording</h3><audio controls src={fileUrl(`/sessions/${id}/recordings/${state.recording.id}/file`)} />
            <div className="actions">{transcript ? <Link to={path("transcript")}>Review transcript →</Link> : <button disabled={locked} onClick={() => void run("Transcribing…", async () => { await workflowApi.transcribe(id, state.recording!.id); accept(await workflowApi.state(id)); navigate(path("transcript")); })}>Transcribe saved recording</button>}</div>
          </section>}
        </>}
        {stage === "transcript" && <section className="panel"><h2>Review transcript</h2><p>Review the transcription before continuing.</p>
          {transcript ? <><label htmlFor="transcript">Witness description</label><textarea id="transcript" rows={9} value={text} maxLength={10000} disabled={locked} onChange={event => setText(event.target.value)} />
            <p className="muted">{transcript.confirmed && !transcriptDirty ? "Transcript confirmed." : "Your explicit confirmation is required before extraction."}</p>
            <div className="actions"><button disabled={locked || !text.trim()} onClick={() => void run("Saving transcript…", async () => { await workflowApi.saveTranscript(id, transcript.id, text); accept(await workflowApi.state(id)); setNotice("Transcript saved."); })}>Save changes</button>
              <button className="primary-button" disabled={locked || !text.trim()} onClick={() => void run("Confirming transcript and extracting attributes…", async () => { if (transcriptDirty) await workflowApi.saveTranscript(id, transcript.id, text); await workflowApi.confirmTranscript(id, transcript.id); await extract(); })}>Confirm transcript</button>
              <Link to={path("voice")}>Re-record audio</Link>
            </div></> : <p>Record and transcribe audio first. <Link to={path("voice")}>Go to voice recording</Link></p>}
        </section>}
        {stage === "attributes" && <section className="panel"><h2>Review AI-extracted facial attributes</h2><p>Correct each field using what you remember. Leave details you did not describe unknown.</p>
          {draft && attributes && transcript?.confirmed ? <>
            <details><summary>Confirmed transcript</summary><p>{transcript.corrected_text ?? transcript.raw_text}</p></details>
            {attributes.warnings.map(warning => <p className="muted" key={warning}>{warning}</p>)}
            {attributes.conflicts.length > 0 && <div className="alert"><ul>{attributes.conflicts.map(conflict => <li key={conflict}>{conflict}</li>)}</ul><label className="checkbox"><input type="checkbox" checked={resolved} disabled={locked} onChange={event => setResolved(event.target.checked)} />I reviewed these conflicts and corrected the fields below, leaving uncertain values unknown.</label></div>}
            <AttributeForm value={draft} disabled={locked} onChange={setDraft} />
            <div className="actions"><button disabled={locked} onClick={() => void run("Saving attributes…", async () => { await workflowApi.saveAttributes(id, cleanAttributes(draft), resolved); accept(await workflowApi.state(id)); setNotice("Attributes saved. Confirm when you have finished reviewing."); })}>Save attributes</button>
              <button className="primary-button" disabled={locked || attributes.conflicts.length > 0 && !resolved} onClick={() => void run("Confirming attributes…", async () => { if (attributesDirty || resolved) await workflowApi.saveAttributes(id, cleanAttributes(draft), resolved); await workflowApi.confirmAttributes(id); accept(await workflowApi.state(id)); navigate(path("result")); })}>Confirm attributes</button>
              <Link to={path("transcript")}>Back to transcript</Link></div>
          </> : <p>Confirm the transcript and extract attributes first. <Link to={path("transcript")}>Review transcript</Link></p>}
        </section>}
        {stage === "result" && <section className="panel"><h2>Initial Facial Composite</h2>
          {state.image ? <>
            <p className="eyebrow">VERSION {state.image.version_number} · SEED {state.image.seed}</p>
            {state.image.generation_metadata.mode === "mock" && <p className="notice">Mock mode: this is a workflow placeholder, not an AI-generated face.</p>}
            <div className="result-grid"><img className="composite-image" src={fileUrl(state.image.image_url)} alt="Initial facial composite result" onError={() => setError("The generated image could not be loaded. Check backend storage and refresh.")} />
              <div><h3>Reviewed transcript</h3><p>{state.image.transcript?.corrected_text ?? state.image.transcript?.raw_text ?? "Unavailable for this legacy image."}</p>
                <h3>Confirmed facial attributes</h3>{state.image.attributes && <AttributeSummary attributes={state.image.attributes} />}</div></div>
            <details><summary>Generation prompt and model details</summary><p>{state.image.prompt}</p><h4>Negative prompt</h4><p>{state.image.negative_prompt}</p><p>Model: {state.image.generation_metadata.model}</p></details>
            <p className="muted">This is an initial composite for an academic demonstration. It does not establish identity or guarantee a match to a real person.</p>
            <p className="muted">The result retains the reviewed description used at generation time. Create a new session for another initial image.</p>
          </> : attributes?.confirmed && !attributesDirty ? <><p>Your reviewed description is ready. Generate the first facial image for this session.</p><button className="primary-button" disabled={locked} onClick={() => void run("Generating initial image…", async () => { await workflowApi.generate(id); accept(await workflowApi.state(id)); })}>Generate Initial Face</button></> : <p>Confirm facial attributes before generating an image.</p>}
          <div className="actions"><Link to={path("attributes")}>Back to attributes</Link><Link to="/">Return to dashboard</Link></div>
        </section>}
      </>}
    </div>
  </main>;
}

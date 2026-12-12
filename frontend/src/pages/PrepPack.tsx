import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import * as api from "../api";
import type { PrepPack, Step, Task } from "../api";
import GlossaryText, { GlossaryEntry } from "../components/GlossaryText";

const INELIGIBLE = "This step is no longer the current step that needs a conversation.";

export default function PrepPackPage() {
  const params = useParams();
  const taskId = Number(params.taskId);
  const stepId = Number(params.stepId);
  const key = `${taskId}:${stepId}`;
  const [task, setTask] = useState<Task | null>(null);
  const [step, setStep] = useState<Step | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [ineligible, setIneligible] = useState(false);
  const [pack, setPack] = useState<PrepPack | null>(null);
  const [generating, setGenerating] = useState(false);
  const [firstFailed, setFirstFailed] = useState(false);
  const [error, setError] = useState("");
  const [talkMode, setTalkMode] = useState(false);
  const [checked, setChecked] = useState<Set<number>>(new Set());
  const [tip, setTip] = useState<GlossaryEntry | null>(null);
  const [feedback, setFeedback] = useState("");
  // The target currently shown, and the target with a request in flight.
  const current = useRef<string | null>(null);
  const inFlight = useRef<string | null>(null);

  async function generate(forKey: string, isFirst: boolean, note = "") {
    if (inFlight.current === forKey) return;
    inFlight.current = forKey;
    setGenerating(true);
    setError("");
    setFirstFailed(false);
    try {
      const result = await (isFirst
        ? api.generatePrepPack(taskId, stepId)
        : api.generatePrepPack(taskId, stepId, { regenerate: true, ...(note ? { feedback: note } : {}) }));
      if (current.current !== forKey) return;
      setPack(result);
      if (note) setFeedback("");
      setChecked(new Set());
      setTip(null);
    } catch (e) {
      if (current.current !== forKey) return;
      if (e instanceof api.ApiError && e.status === 409) {
        setPack(null);
        setIneligible(true);
      } else if (isFirst) setFirstFailed(true);
      else setError("Could not make a new prep pack. Your current one is kept.");
    } finally {
      if (inFlight.current === forKey) inFlight.current = null;
      if (current.current === forKey) setGenerating(false);
    }
  }

  useEffect(() => {
    let cancelled = false;
    current.current = key;
    setTask(null);
    setStep(null);
    setPack(null);
    setNotFound(false);
    setIneligible(false);
    setGenerating(false);
    setFirstFailed(false);
    setError("");
    setFeedback("");
    setTalkMode(false);
    setChecked(new Set());
    setTip(null);
    (async () => {
      try {
        const t = await api.getTask(taskId);
        if (cancelled) return;
        setTask(t);
        const s = t.steps.find((x) => x.id === stepId);
        if (!s) return setNotFound(true);
        setStep(s);
        if (s.communication_type === "none" || t.next_step?.id !== s.id) return setIneligible(true);
        const existing = await api.getPrepPack(taskId, stepId);
        if (cancelled) return;
        if (existing) setPack(existing);
        else await generate(key, true);
      } catch (e) {
        if (cancelled) return;
        if (e instanceof api.ApiError && e.status === 409) setIneligible(true);
        else if (e instanceof api.ApiError && e.status === 404) setNotFound(true);
        else setError(api.errorText(e));
      }
    })();
    return () => {
      cancelled = true;
      current.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const back = <Link to={`/tasks/${taskId}`}>← Back to task</Link>;

  if (notFound) {
    return (
      <>
        <p>{task ? "Step not found" : "Task not found"}</p>
        {task ? back : <Link to="/tasks">← All tasks</Link>}
      </>
    );
  }
  if (!task) {
    return (
      <>
        {back}
        {error ? <p className="error" role="alert">{error}</p> : <p className="muted">Loading…</p>}
      </>
    );
  }
  if (ineligible || !step) {
    return (
      <>
        {back}
        <p>{INELIGIBLE}</p>
      </>
    );
  }

  const inPerson = step.communication_type === "in_person";
  const glossary = pack?.glossary ?? [];
  const text = (value: string) => <GlossaryText text={value} glossary={glossary} onTerm={setTip} />;
  const allReady = pack && pack.have_ready.length > 0 && checked.size === pack.have_ready.length;

  return (
    <div className={`prep-page${talkMode ? " call-mode" : ""}`}>
      {back}
      <header className="prep-header">
        <h1>Prep pack · {task.title}</h1>
        <p className="muted">
          {inPerson ? "In person" : "Phone call"}: {step.text}
        </p>
        <div className="prep-toggle">
          <button aria-pressed={talkMode} onClick={() => setTalkMode((v) => !v)}>
            Conversation mode
          </button>
        </div>
        {!talkMode && (
          <div className="prep-feedback-row">
            <label className="feedback">
              What should change? (optional)
              <textarea
                rows={2}
                value={feedback}
                maxLength={500}
                placeholder="e.g. add a question about the price"
                onChange={(e) => setFeedback(e.target.value)}
              />
            </label>
            <button disabled={generating || !pack} onClick={() => void generate(key, false, feedback.trim())}>
              {generating && pack ? "Thinking…" : "Regenerate"}
            </button>
          </div>
        )}
      </header>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {generating && !pack && (
        <p className="muted">{inPerson ? "Preparing your conversation…" : "Preparing your call…"} (about 10 seconds)</p>
      )}
      {firstFailed && !pack && (
        <>
          <p className="error" role="alert">
            {inPerson ? "Could not prepare the conversation. Try again." : "Could not prepare the call. Try again."}
          </p>
          <button className="primary" onClick={() => void generate(key, true)}>
            Try again
          </button>
        </>
      )}

      {pack && (
        <>
          {glossary.length > 0 && (
            <p className="tip" aria-live="polite">
              {tip ? `${tip.term} = ${tip.note_en} (${tip.note_zh})` : "Tap a dashed word to see what it means."}
            </p>
          )}

          {!talkMode && pack.have_ready.length > 0 && (
            <section>
              <h2>Have ready</h2>
              <ul className="checklist">
                {pack.have_ready.map((item, i) => (
                  <li key={i}>
                    <label>
                      <input
                        type="checkbox"
                        checked={checked.has(i)}
                        onChange={() =>
                          setChecked((prev) => {
                            const next = new Set(prev);
                            if (!next.delete(i)) next.add(i);
                            return next;
                          })
                        }
                      />{" "}
                      {text(item)}
                    </label>
                  </li>
                ))}
              </ul>
              {allReady && <p className="ok">{inPerson ? "All ready. You can start now." : "All ready. You can call now."}</p>}
            </section>
          )}

          <section>
            <h2>Opening line</h2>
            <p className="say">{text(pack.opening_line)}</p>
          </section>

          <section>
            <h2>They may ask → You say</h2>
            {pack.qa.map((q, i) => (
              <div key={i} className="qa">
                <p className="muted">{text(q.they_ask)}</p>
                <p className="say">{text(q.you_say)}</p>
              </div>
            ))}
          </section>

          <section>
            <h2>If you get lost</h2>
            <ul>
              {pack.backup_phrases.map((p, i) => (
                <li key={i} className="say">
                  {text(p)}
                </li>
              ))}
            </ul>
          </section>

          {!talkMode && !inPerson && pack.no_call_option && (
            <section>
              <h2>No call needed?</h2>
              <p>{text(pack.no_call_option)}</p>
            </section>
          )}
        </>
      )}
    </div>
  );
}

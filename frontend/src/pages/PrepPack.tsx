import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import * as api from "../api";
import type { PrepPack, Task } from "../api";
import GlossaryText, { GlossaryEntry } from "../components/GlossaryText";

const GENERATING = "Preparing your call… (about 10 seconds)";

export default function PrepPackPage() {
  const { id } = useParams();
  const taskId = Number(id);
  const [task, setTask] = useState<Task | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [pack, setPack] = useState<PrepPack | null>(null);
  const [generating, setGenerating] = useState(false);
  const [firstFailed, setFirstFailed] = useState(false);
  const [error, setError] = useState("");
  const [callMode, setCallMode] = useState(false);
  const [checked, setChecked] = useState<Set<number>>(new Set());
  const [tip, setTip] = useState<GlossaryEntry | null>(null);
  const [feedback, setFeedback] = useState("");
  const inFlight = useRef(false);

  async function generate(isFirst: boolean, note = "") {
    if (inFlight.current) return;
    inFlight.current = true;
    setGenerating(true);
    setError("");
    setFirstFailed(false);
    try {
      setPack(await (note ? api.generatePrepPack(taskId, note) : api.generatePrepPack(taskId)));
      if (note) setFeedback("");
      setChecked(new Set());
      setTip(null);
    } catch {
      if (isFirst) setFirstFailed(true);
      else setError("Could not make a new prep pack. Your current one is kept.");
    } finally {
      inFlight.current = false;
      setGenerating(false);
    }
  }

  useEffect(() => {
    let cancelled = false;
    setTask(null);
    setPack(null);
    setNotFound(false);
    (async () => {
      try {
        const t = await api.getTask(taskId);
        if (cancelled) return;
        setTask(t);
        if (t.kind !== "call") return;
        const existing = await api.getPrepPack(taskId);
        if (cancelled) return;
        if (existing) setPack(existing);
        else await generate(true);
      } catch (e) {
        if (!cancelled) {
          if (e instanceof api.ApiError && e.status === 404) setNotFound(true);
          else setError(api.errorText(e));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [taskId]);

  const back = <Link to={`/tasks/${taskId}`}>← Back to task</Link>;

  if (notFound) {
    return (
      <>
        <p>Task not found</p>
        <Link to="/tasks">← All tasks</Link>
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
  if (task.kind !== "call") {
    return (
      <>
        {back}
        <p>Prep packs are for call tasks.</p>
      </>
    );
  }

  const glossary = pack?.glossary ?? [];
  const text = (value: string) => <GlossaryText text={value} glossary={glossary} onTerm={setTip} />;
  const allReady = pack && pack.have_ready.length > 0 && checked.size === pack.have_ready.length;

  return (
    <div className={`prep-page${callMode ? " call-mode" : ""}`}>
      {back}
      <header className="prep-header">
        <h1>Prep pack · {task.title}</h1>
        <div className="prep-toggle">
          <button aria-pressed={callMode} onClick={() => setCallMode((v) => !v)}>
            Call mode
          </button>
        </div>
        {!callMode && (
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
            <button disabled={generating || !pack} onClick={() => void generate(false, feedback.trim())}>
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
      {generating && !pack && <p className="muted">{GENERATING}</p>}
      {firstFailed && !pack && (
        <>
          <p className="error" role="alert">
            Could not prepare the call. Try again.
          </p>
          <button className="primary" onClick={() => void generate(true)}>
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

          {!callMode && pack.have_ready.length > 0 && (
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
              {allReady && <p className="ok">All ready. You can call now.</p>}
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

          {!callMode && pack.no_call_option && (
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

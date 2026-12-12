import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import * as api from "../api";
import type { CommunicationType, Status, Task } from "../api";
import Chat from "../components/Chat";
import { STATUS_LABELS } from "../labels";

const STATUSES = Object.keys(STATUS_LABELS) as Status[];

function parseMinutes(text: string): number | null | undefined {
  const v = text.trim();
  if (v === "") return null;
  if (!/^\d+$/.test(v) || Number(v) < 1 || Number(v) > 480) return undefined;
  return Number(v);
}

export default function TaskDetail() {
  const { id } = useParams();
  const taskId = Number(id);
  const navigate = useNavigate();
  const location = useLocation();
  const focusAdd = Boolean((location.state as { focusAddStep?: boolean } | null)?.focusAddStep);

  const [task, setTask] = useState<Task | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  const [editingTitle, setEditingTitle] = useState(false);
  const [draftTitle, setDraftTitle] = useState("");
  const titleDone = useRef(false);

  const [stepText, setStepText] = useState("");
  const [stepMinutes, setStepMinutes] = useState("");
  const [stepError, setStepError] = useState("");
  const addRef = useRef<HTMLInputElement>(null);
  const focusedOnce = useRef(false);

  const [commSaving, setCommSaving] = useState<Record<number, CommunicationType>>({});
  const [commError, setCommError] = useState("");

  const [ai, setAi] = useState<"first" | "smaller" | null>(null);
  const [chatReload, setChatReload] = useState(0);

  const [estimate, setEstimate] = useState("");
  const [confirming, setConfirming] = useState(false);

  function load() {
    setTask(null);
    setNotFound(false);
    setLoadError("");
    if (!Number.isInteger(taskId) || taskId < 1) {
      setNotFound(true);
      return () => {};
    }
    let cancelled = false;
    api
      .getTask(taskId)
      .then((t) => !cancelled && setTask(t))
      .catch((e) => {
        if (cancelled) return;
        if (e instanceof api.ApiError && e.status === 404) setNotFound(true);
        else setLoadError(api.errorText(e));
      });
    return () => {
      cancelled = true;
    };
  }

  useEffect(load, [taskId]);

  useEffect(() => {
    setEstimate(task?.estimated_minutes?.toString() ?? "");
  }, [task?.estimated_minutes]);

  useEffect(() => {
    if (task && focusAdd && !focusedOnce.current) {
      focusedOnce.current = true;
      addRef.current?.focus();
    }
  }, [task, focusAdd]);

  async function run(fn: () => Promise<Task>): Promise<boolean> {
    if (busyRef.current) return false;
    busyRef.current = true;
    setBusy(true);
    setError("");
    try {
      setTask(await fn());
      return true;
    } catch (e) {
      setError(api.errorText(e));
      return false;
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  async function changeCommunication(stepId: number, value: CommunicationType) {
    setCommSaving((m) => ({ ...m, [stepId]: value }));
    setCommError("");
    try {
      setTask(await api.updateStep(taskId, stepId, { communication_type: value }));
    } catch (e) {
      setCommError(api.errorText(e));
    } finally {
      setCommSaving((m) => {
        const { [stepId]: _, ...rest } = m;
        return rest;
      });
    }
  }

  async function runAi(kind: "first" | "smaller") {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setAi(kind);
    setError("");
    try {
      setTask(await (kind === "first" ? api.getFirstStep(taskId) : api.makeSmaller(taskId)));
      setChatReload((n) => n + 1);
    } catch (e) {
      const status = e instanceof api.ApiError ? e.status : 0;
      if (status === 409) {
        try {
          setTask(await api.getTask(taskId));
        } catch (err) {
          setError(api.errorText(err));
        }
      } else if (status === 502) {
        setError("The assistant could not suggest a step. Try again or add one yourself.");
      } else {
        setError(api.errorText(e));
      }
    } finally {
      busyRef.current = false;
      setBusy(false);
      setAi(null);
    }
  }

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
        <Link to="/tasks">← All tasks</Link>
        {loadError ? (
          <>
            <p className="error" role="alert">
              {loadError}
            </p>
            <button onClick={load}>Retry</button>
          </>
        ) : (
          <p className="muted">Loading…</p>
        )}
      </>
    );
  }

  const next = task.next_step;
  const allDone = task.steps.length > 0 && !next;

  function startEdit() {
    titleDone.current = false;
    setDraftTitle(task!.title);
    setEditingTitle(true);
  }

  function finishTitle(save: boolean) {
    if (titleDone.current) return;
    titleDone.current = true;
    setEditingTitle(false);
    const value = draftTitle.trim();
    if (save && value && value !== task!.title) {
      void run(() => api.updateTask(task!.id, { title: value }));
    }
  }

  function titleKey(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter") finishTitle(true);
    else if (e.key === "Escape") finishTitle(false);
  }

  async function submitStep(e: FormEvent) {
    e.preventDefault();
    const text = stepText.trim();
    const minutes = parseMinutes(stepMinutes);
    if (!text) return setStepError("Type a step first.");
    if (minutes === undefined) return setStepError("Minutes must be 1–480.");
    setStepError("");
    if (await run(() => api.addStep(task!.id, { text, estimated_minutes: minutes }))) {
      setStepText("");
      setStepMinutes("");
      addRef.current?.focus();
    }
  }

  function saveEstimate() {
    const minutes = parseMinutes(estimate);
    if (minutes === undefined) return setError("Minutes must be 1–480.");
    if (minutes !== task!.estimated_minutes) {
      void run(() => api.updateTask(task!.id, { estimated_minutes: minutes }));
    }
  }

  const finishTask = () => run(() => api.updateTask(task.id, { status: "done" }));

  return (
    <div className="detail-page">
      <Link to="/tasks">← All tasks</Link>

      <div className="detail">
        <div className="detail-main">
          <header className="detail-header">
            {editingTitle ? (
              <input
                aria-label="Task title"
                className="title-input"
                autoFocus
                maxLength={120}
                value={draftTitle}
                onChange={(e) => setDraftTitle(e.target.value)}
                onKeyDown={titleKey}
                onBlur={() => finishTitle(true)}
              />
            ) : (
              <h1>
                <button className="title-btn" title="Click to edit" onClick={startEdit}>
                  {task.title}
                </button>
              </h1>
            )}
            <div className="chips">
              <span className="chip">{STATUS_LABELS[task.status]}</span>
              {task.estimated_minutes && <span className="chip">~{task.estimated_minutes} min</span>}
            </div>
            <div className="toggle" role="group" aria-label="Kind">
              {(["general", "call"] as const).map((k) => (
                <button
                  key={k}
                  aria-pressed={task.kind === k}
                  disabled={busy}
                  onClick={() => task.kind !== k && run(() => api.updateTask(task.id, { kind: k }))}
                >
                  {k === "call" ? "Call" : "General"}
                </button>
              ))}
            </div>
          </header>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}

          {task.kind === "call" && (
            <section className="prep-box" aria-label="Call prep pack">
              <h2>Call prep pack</h2>
              <p className="muted">
                Opening line, likely questions, backup phrases, info to have ready.
              </p>
              <Link className="button" to={`/tasks/${task.id}/prep`}>
                Open prep pack
              </Link>
            </section>
          )}

          <section className="next-box" aria-label="Next step">
            <p className="label">Next step</p>
            {task.steps.length === 0 ? (
              <>
                <p>No first step yet. What is the smallest thing you could do first?</p>
                <button className="primary" disabled={busy} onClick={() => runAi("first")}>
                  {ai === "first" ? "Thinking…" : "Get first step"}
                </button>
              </>
            ) : allDone ? (
              <>
                <p>All steps done</p>
                {task.status !== "done" && (
                  <button className="primary" disabled={busy} onClick={finishTask}>
                    Finish task
                  </button>
                )}
                <button disabled={busy} onClick={() => runAi("first")}>
                  {ai === "first" ? "Thinking…" : "Get first step"}
                </button>
              </>
            ) : (
              <>
                <p className="next-text">{next!.text}</p>
                {next!.estimated_minutes && <p className="muted">~{next!.estimated_minutes} min</p>}
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => run(() => api.completeStep(task.id, next!.id))}
                >
                  Done
                </button>{" "}
                <button disabled={busy} onClick={() => runAi("smaller")}>
                  {ai === "smaller" ? "Thinking…" : "Make it smaller"}
                </button>
              </>
            )}
          </section>

          {task.steps.length > 0 && (
            <ol className="steps" aria-label="Steps">
              {task.steps.map((s) => (
                <li key={s.id} className={s.done ? "step done" : "step"}>
                  <span className="step-text">{s.text}</span>
                  {s.estimated_minutes && <span className="muted"> ~{s.estimated_minutes} min</span>}
                  {next?.id === s.id && <span className="now"> ← now</span>}
                  <select
                    className="step-comm"
                    aria-label={`Communication: ${s.text}`}
                    value={commSaving[s.id] ?? s.communication_type}
                    disabled={s.id in commSaving}
                    onChange={(e) => changeCommunication(s.id, e.target.value as CommunicationType)}
                  >
                    <option value="none">None</option>
                    <option value="phone_call">Phone Call</option>
                    <option value="in_person">In Person</option>
                  </select>
                  {!s.done && (
                    <button
                      className="small"
                      aria-label={`Delete step: ${s.text}`}
                      disabled={busy}
                      onClick={() =>
                        run(async () => {
                          await api.deleteStep(task.id, s.id);
                          return api.getTask(task.id);
                        })
                      }
                    >
                      ✕
                    </button>
                  )}
                </li>
              ))}
            </ol>
          )}

          {commError && <p className="error">{commError}</p>}

          <form className="row" onSubmit={submitStep} noValidate>
            <input
              ref={addRef}
              aria-label="New step"
              placeholder="Add a step"
              maxLength={200}
              value={stepText}
              onChange={(e) => setStepText(e.target.value)}
            />
            <input
              className="minutes"
              type="number"
              min={1}
              max={480}
              aria-label="Step minutes (optional)"
              placeholder="min"
              value={stepMinutes}
              onChange={(e) => setStepMinutes(e.target.value)}
            />
            <button type="submit" disabled={busy}>
              Add step
            </button>
          </form>
          {stepError && <p className="error">{stepError}</p>}

          <div className="fields">
            <div className="fields-row">
              <label>
                Status
                <select
                  value={task.status}
                  disabled={busy}
                  onChange={(e) => run(() => api.updateTask(task.id, { status: e.target.value as Status }))}
                >
                  {STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {STATUS_LABELS[s]}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Due date
                <input
                  type="date"
                  value={task.due_on ?? ""}
                  onChange={(e) => run(() => api.updateTask(task.id, { due_on: e.target.value || null }))}
                />
              </label>
              <label>
                Estimated minutes
                <input
                  type="number"
                  min={1}
                  max={480}
                  value={estimate}
                  onChange={(e) => setEstimate(e.target.value)}
                  onBlur={saveEstimate}
                  onKeyDown={(e) => e.key === "Enter" && saveEstimate()}
                />
              </label>
            </div>
            {task.status === "waiting" && (
              <label>
                Follow up on
                <input
                  type="date"
                  value={task.follow_up_on ?? ""}
                  onChange={(e) =>
                    run(() => api.updateTask(task.id, { follow_up_on: e.target.value || null }))
                  }
                />
              </label>
            )}
          </div>

          {confirming ? (
            <div className="row">
              <span>Delete this task and its steps?</span>
              <button
                className="danger"
                disabled={busy}
                onClick={async () => {
                  if (busyRef.current) return;
                  busyRef.current = true;
                  setBusy(true);
                  try {
                    await api.deleteTask(task.id);
                    navigate("/tasks");
                  } catch (e) {
                    setError(api.errorText(e));
                    setConfirming(false);
                  } finally {
                    busyRef.current = false;
                    setBusy(false);
                  }
                }}
              >
                Yes, delete
              </button>
              <button onClick={() => setConfirming(false)}>Cancel</button>
            </div>
          ) : (
            <button className="danger" onClick={() => setConfirming(true)}>
              Delete task
            </button>
          )}
        </div>
        <Chat taskId={task.id} reloadKey={chatReload} />
      </div>
    </div>
  );
}

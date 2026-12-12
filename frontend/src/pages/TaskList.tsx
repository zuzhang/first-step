import { FormEvent, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import * as api from "../api";
import type { Status, Task } from "../api";
import { STATUS_LABELS, shortDate } from "../labels";

const AI_FAILED = "The assistant could not suggest a step. Try again or add one yourself.";
const GROUPS: Status[] = ["ready", "in_progress", "not_started", "waiting"];

function buttonLabel(task: Task): string {
  switch (task.status) {
    case "not_started":
      return "Get first step";
    case "ready":
      return "Start";
    case "in_progress":
      return task.next_step ? "Done" : "Finish task";
    default:
      return "Update";
  }
}

export default function TaskList() {
  const navigate = useNavigate();
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const [collapsed, setCollapsed] = useState<Set<Status>>(new Set());
  const [title, setTitle] = useState("");
  const [titleError, setTitleError] = useState("");
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState<Set<number>>(new Set());
  const busyRef = useRef(new Set<number>());
  const addingRef = useRef(false);

  useEffect(() => {
    let cancelled = false;
    api
      .listTasks()
      .then((list) => !cancelled && setTasks(list.filter((t) => t.status !== "done")))
      .catch((e) => !cancelled && setError(api.errorText(e)))
      .finally(() => !cancelled && setLoaded(true));
    return () => {
      cancelled = true;
    };
  }, []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const trimmed = title.trim();
    if (!trimmed) {
      setTitleError("Type a title first.");
      return;
    }
    if (addingRef.current) return;
    addingRef.current = true;
    setAdding(true);
    setTitleError("");
    setError("");
    try {
      const created = await api.createTask(trimmed);
      setTasks((prev) => [...prev, created]);
      setTitle("");
    } catch (err) {
      setError(api.errorText(err));
    } finally {
      addingRef.current = false;
      setAdding(false);
    }
  }

  async function act(id: number, fn: () => Promise<Task | void>) {
    if (busyRef.current.has(id)) return;
    busyRef.current.add(id);
    setBusy(new Set(busyRef.current));
    setError("");
    try {
      const updated = await fn();
      if (updated) {
        setTasks((prev) =>
          updated.status === "done"
            ? prev.filter((t) => t.id !== id)
            : prev.map((t) => (t.id === id ? updated : t)),
        );
      }
    } catch (err) {
      setError(api.errorText(err));
    } finally {
      busyRef.current.delete(id);
      setBusy(new Set(busyRef.current));
    }
  }

  function primary(task: Task) {
    const path = `/tasks/${task.id}`;
    switch (task.status) {
      case "not_started":
        void act(task.id, async () => {
          try {
            return await api.getFirstStep(task.id);
          } catch (err) {
            if (err instanceof api.ApiError && err.status === 409) return api.getTask(task.id);
            if (err instanceof api.ApiError && err.status === 502) {
              throw new Error(AI_FAILED);
            }
            throw err;
          }
        });
        break;
      case "ready":
        void act(task.id, async () => {
          await api.updateTask(task.id, { status: "in_progress" });
          navigate(path);
        });
        break;
      case "in_progress":
        void act(task.id, () =>
          task.next_step
            ? api.completeStep(task.id, task.next_step.id)
            : api.updateTask(task.id, { status: "done" }),
        );
        break;
      default:
        navigate(path);
    }
  }

  function toggle(status: Status) {
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (!next.delete(status)) next.add(status);
      return next;
    });
  }

  const today = new Date().toLocaleDateString("en-US", {
    weekday: "long",
    month: "short",
    day: "numeric",
  });

  return (
    <div className="page">
      <header className="page-header">
        <h1>First Step</h1>
        <p className="muted">
          {today} · {tasks.length} open · <Link to="/profile">About me</Link> ·{" "}
          <Link to="/settings/slots">Time slots</Link>
        </p>
      </header>

      <form className="row" onSubmit={submit} noValidate>
        <input
          aria-label="New task title"
          placeholder="What have you been putting off?"
          value={title}
          maxLength={120}
          onChange={(e) => setTitle(e.target.value)}
        />
        <button type="submit" className="primary" disabled={adding}>
          Add
        </button>
      </form>
      {titleError && <p className="error">{titleError}</p>}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {loaded && tasks.length === 0 && (
        <p className="muted">Nothing here. Add something you have been putting off.</p>
      )}

      {GROUPS.map((status) => {
        const group = tasks.filter((t) => t.status === status);
        if (group.length === 0) return null;
        const isOpen = !collapsed.has(status);
        return (
          <section key={status} className="group">
            <button
              className="group-header"
              aria-expanded={isOpen}
              onClick={() => toggle(status)}
            >
              <span aria-hidden>{isOpen ? "▾" : "▸"}</span>
              <span>{STATUS_LABELS[status]}</span>
              <span className="count">{group.length}</span>
            </button>
            {isOpen &&
              group.map((task) => (
                <article
                  key={task.id}
                  className="card"
                  data-testid={`task-${task.id}`}
                  onClick={() => navigate(`/tasks/${task.id}`)}
                >
                  <span className="icon" aria-hidden>
                    {task.kind === "call" ? "📞" : "•"}
                  </span>
                  <div className="card-body">
                    <Link
                      className="card-title"
                      to={`/tasks/${task.id}`}
                      onClick={(e) => e.stopPropagation()}
                    >
                      {task.title}
                    </Link>
                    <p className="muted">
                      {task.next_step ? `Next: ${task.next_step.text}` : "No first step yet"}
                    </p>
                    <div className="chips">
                      {task.estimated_minutes && <span className="chip">~{task.estimated_minutes} min</span>}
                      {task.kind === "call" && <span className="chip">Call</span>}
                      {task.kind === "call" && task.has_prep_pack && (
                        <span className="chip">Prep pack ready</span>
                      )}
                      {task.due_on && <span className="chip">Due {shortDate(task.due_on)}</span>}
                      {task.follow_up_on && (
                        <span className="chip">Follow up {shortDate(task.follow_up_on)}</span>
                      )}
                    </div>
                  </div>
                  <button
                    className="primary"
                    disabled={busy.has(task.id)}
                    onClick={(e) => {
                      e.stopPropagation();
                      primary(task);
                    }}
                  >
                    {busy.has(task.id) && task.status === "not_started"
                      ? "Thinking…"
                      : buttonLabel(task)}
                  </button>
                </article>
              ))}
          </section>
        );
      })}
    </div>
  );
}

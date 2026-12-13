import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import type { DailyPlan, PlanItem } from "../api";

function formatDate(planDate: string): string {
  const [y, m, d] = planDate.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", {
    weekday: "long",
    month: "short",
    day: "numeric",
  });
}

function ItemRow({
  item,
  index,
  busy,
  onDone,
  onMove,
}: {
  item: PlanItem;
  index: number;
  busy: boolean;
  onDone: (item: PlanItem) => void;
  onMove: (item: PlanItem) => void;
}) {
  const done = item.status === "completed";
  const scheduled = item.status !== "not_today";
  return (
    <li className={`plan-item${done ? " done" : ""}`}>
      <div className="plan-item-text">
        <p className="plan-step">
          {done ? <span aria-label="Completed">✓ </span> : `${index + 1}. `}
          <span className="step-text">{item.step_text}</span>
          {item.status === "missed" && <span className="chip missed">Missed</span>}
          {item.needs_call_friendly_slot && <span className="chip missed">Needs a call-friendly slot</span>}
        </p>
        <p className="muted plan-meta">
          {item.task_id !== null ? (
            <Link to={`/tasks/${item.task_id}`}>{item.task_title}</Link>
          ) : (
            item.task_title
          )}{" "}
          · ~{item.estimated_minutes} min
          {item.due_on && ` · due ${item.due_on}`}
        </p>
      </div>
      {!done && (
        <div className="row plan-actions">
          {scheduled && (
            <button className="primary" disabled={busy} onClick={() => onDone(item)}>
              Done
            </button>
          )}
          <button disabled={busy} onClick={() => onMove(item)}>
            Move
          </button>
        </div>
      )}
    </li>
  );
}

function PlanningSettings() {
  const [value, setValue] = useState("70");
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .getPlanningSettings()
      .then((s) => !cancelled && setValue(String(s.utilization_percent)))
      .catch((e) => !cancelled && setMessage(api.errorText(e)));
    return () => {
      cancelled = true;
    };
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const n = Number(value);
    if (!Number.isInteger(n) || n < 10 || n > 100) {
      setMessage("Enter a whole number from 10 to 100.");
      return;
    }
    setSaving(true);
    try {
      const s = await api.savePlanningSettings(n);
      setValue(String(s.utilization_percent));
      setMessage("Saved.");
    } catch (err) {
      setMessage(api.errorText(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <details className="plan-settings">
      <summary>Planning settings</summary>
      <form className="row" onSubmit={save} noValidate>
        <label>
          Planning utilization (%){" "}
          <input
            type="number"
            min={10}
            max={100}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        </label>
        <button type="submit" disabled={saving}>
          Save
        </button>
      </form>
      <p className="muted">
        Only part of each time slot is planned so there's room to breathe. Changes affect future
        plans and an explicit Re-plan, not today's existing plan.
      </p>
      {message && <p role="status">{message}</p>}
    </details>
  );
}

export default function TodaysPlan() {
  const [plan, setPlan] = useState<DailyPlan | null>(null);
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  const load = useCallback(() => {
    setLoadError("");
    api
      .getTodayPlan()
      .then(setPlan)
      .catch((e) => setLoadError(api.errorText(e)));
  }, []);

  useEffect(load, [load]);

  async function run(action: () => Promise<DailyPlan>) {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError("");
    try {
      setPlan(await action());
    } catch (e) {
      setError(api.errorText(e));
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  if (!plan) {
    return (
      <div className="page">
        <h1>Today's Plan</h1>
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
      </div>
    );
  }

  const scheduled = plan.slots.flatMap((s) => s.items);
  const doneCount = scheduled.filter((i) => i.status === "completed").length;
  const doneItem = (item: PlanItem) => run(() => api.completePlanItem(item.id));
  const moveItem = (item: PlanItem) => run(() => api.movePlanItem(item.id));

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Daily agenda</p>
          <h1>Today's Plan</h1>
          <p className="muted">{formatDate(plan.plan_date)}</p>
        </div>
        <button className="secondary" disabled={busy} onClick={() => run(api.replanToday)}>
          {busy ? "Working…" : "Re-plan"}
        </button>
      </header>

      <div className="summary-panel">
        <div>
          <div className="summary-value">{doneCount} of {scheduled.length} done</div>
          <p className="summary-copy">One small step at a time.</p>
        </div>
        <span className="chip">{Math.max(0, Math.min(100, 70))}% planning target</span>
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      <PlanningSettings />

      {plan.slots.length === 0 ? (
        <p>
          <Link to="/settings/slots">Set up your time slots first</Link>
        </p>
      ) : (
        plan.slots.map((slot) => (
          <section key={slot.slot_id} className="plan-slot" aria-label={slot.name}>
            <div className="plan-slot-header">
              <div>
                <h2>{slot.name}</h2>
                <p className="muted">{slot.start_time}–{slot.end_time}</p>
              </div>
              <div className="capacity">
                <span>{slot.used_minutes} / {slot.capacity_minutes} min</span>
                <div
                  className="capacity-bar"
                  role="progressbar"
                  aria-label={`${slot.name} capacity`}
                  aria-valuemin={0}
                  aria-valuemax={slot.capacity_minutes}
                  aria-valuenow={Math.min(slot.used_minutes, slot.capacity_minutes)}
                >
                  <div
                    className="capacity-fill"
                    style={{
                      width: `${
                        slot.capacity_minutes
                          ? Math.min(100, (slot.used_minutes / slot.capacity_minutes) * 100)
                          : 0
                      }%`,
                    }}
                  />
                </div>
              </div>
            </div>
            {slot.items.length === 0 ? (
              <p className="plan-slot-empty">Nothing planned here.</p>
            ) : (
              <ul className="plan-items">
                {slot.items.map((item, i) => (
                  <ItemRow
                    key={item.id}
                    item={item}
                    index={i}
                    busy={busy}
                    onDone={doneItem}
                    onMove={moveItem}
                  />
                ))}
              </ul>
            )}
          </section>
        ))
      )}

      {plan.not_today.length > 0 && (
        <section className="not-today-section" aria-label="Not Today">
          <div className="not-today-header">
            <h2>Not Today</h2>
            <p className="muted">Still on your list, just not in today's plan.</p>
          </div>
          <ul className="plan-items">
            {plan.not_today.map((item, i) => (
              <ItemRow
                key={item.id}
                item={item}
                index={i}
                busy={busy}
                onDone={doneItem}
                onMove={moveItem}
              />
            ))}
          </ul>
        </section>
      )}

      {plan.tasks_without_next_step > 0 && (
        <p className="muted" style={{ marginTop: 12 }}>
          {plan.tasks_without_next_step} tasks have no first step yet ·{" "}
          <Link to="/tasks">All Tasks</Link>
        </p>
      )}
    </div>
  );
}

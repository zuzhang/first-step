import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import type { TimeSlot } from "../api";

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function formatDays(days: number[]): string {
  const sorted = [...days].sort((a, b) => a - b);
  const parts: string[] = [];
  let i = 0;
  while (i < sorted.length) {
    let j = i;
    while (j + 1 < sorted.length && sorted[j + 1] === sorted[j] + 1) j++;
    if (j - i >= 2) parts.push(`${DAY_NAMES[sorted[i] - 1]}–${DAY_NAMES[sorted[j] - 1]}`);
    else for (let k = i; k <= j; k++) parts.push(DAY_NAMES[sorted[k] - 1]);
    i = j + 1;
  }
  return parts.join(", ");
}

const toMinutes = (t: string) => {
  const [h, m] = t.split(":").map(Number);
  return h * 60 + m;
};

function suggestCallsOk(days: number[], start: string, end: string): boolean {
  if (!days.length || !start || !end) return false;
  return days.every((d) => d <= 5) && toMinutes(start) >= 9 * 60 && toMinutes(end) <= 17 * 60;
}

interface FormState {
  name: string;
  days: number[];
  start: string;
  end: string;
  callsOk: boolean;
  touched: boolean;
}

function SlotForm({
  initial,
  onSave,
  onCancel,
}: {
  initial: FormState;
  onSave: (f: FormState) => Promise<void>;
  onCancel: () => void;
}) {
  const [f, setF] = useState(initial);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  function change(patch: Partial<FormState>) {
    setF((prev) => {
      const next = { ...prev, ...patch };
      if (!next.touched) next.callsOk = suggestCallsOk(next.days, next.start, next.end);
      return next;
    });
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (saving) return;
    if (!f.name.trim()) return setError("Give the slot a name.");
    if (!f.days.length) return setError("Pick at least one day.");
    if (!f.start || !f.end || toMinutes(f.end) <= toMinutes(f.start))
      return setError("End time must be after start time.");
    setError("");
    setSaving(true);
    try {
      await onSave(f);
    } catch (err) {
      setError(api.errorText(err));
      setSaving(false);
    }
  }

  return (
    <form className="slot-form" onSubmit={submit} noValidate>
      <label>
        Name
        <input value={f.name} maxLength={40} onChange={(e) => change({ name: e.target.value })} />
      </label>
      <div className="slot-days" role="group" aria-label="Days">
        {DAY_NAMES.map((n, i) => (
          <button
            type="button"
            key={n}
            aria-pressed={f.days.includes(i + 1)}
            onClick={() =>
              change({
                days: f.days.includes(i + 1) ? f.days.filter((d) => d !== i + 1) : [...f.days, i + 1],
              })
            }
          >
            {n}
          </button>
        ))}
      </div>
      <div className="slot-times">
        <label>
          Start
          <input type="time" value={f.start} onChange={(e) => change({ start: e.target.value })} />
        </label>
        <label>
          End
          <input type="time" value={f.end} onChange={(e) => change({ end: e.target.value })} />
        </label>
      </div>
      <label className="check">
        <input
          type="checkbox"
          checked={f.callsOk}
          onChange={(e) => setF({ ...f, callsOk: e.target.checked, touched: true })}
        />
        OK for phone calls
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="row">
        <button type="submit" className="primary" disabled={saving}>
          Save
        </button>
        <button type="button" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export default function Slots() {
  const [slots, setSlots] = useState<TimeSlot[] | null>(null);
  const [error, setError] = useState("");
  // "new", a slot id being edited, or null
  const [editing, setEditing] = useState<"new" | number | null>(null);
  const [confirmId, setConfirmId] = useState<number | null>(null);

  async function reload() {
    setSlots(await api.listSlots());
  }

  useEffect(() => {
    let cancelled = false;
    api
      .listSlots()
      .then((s) => !cancelled && setSlots(s))
      .catch((e) => !cancelled && setError(api.errorText(e)));
    return () => {
      cancelled = true;
    };
  }, []);

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
      await reload();
    } catch (e) {
      setError(api.errorText(e));
    }
  }

  const blank: FormState = { name: "", days: [], start: "12:00", end: "13:00", callsOk: false, touched: false };

  const toInput = (f: FormState) => ({
    name: f.name.trim(),
    days: f.days,
    start_time: f.start,
    end_time: f.end,
    calls_ok: f.callsOk,
  });

  const form =
    editing === "new" ? (
      <SlotForm
        initial={blank}
        onCancel={() => setEditing(null)}
        onSave={async (f) => {
          await api.createSlot(toInput(f));
          setEditing(null);
          await reload();
        }}
      />
    ) : null;

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Settings / Availability</p>
          <h1>Your time slots</h1>
          <p className="muted">
            The daily plan only uses these times. Tick 'OK for phone calls' when offices are usually open.
          </p>
        </div>
        <button className="header-action primary" onClick={() => setEditing("new")}>
          + Add a slot
        </button>
      </header>

      <div className="profile-layout" style={{ gridTemplateColumns: "minmax(0, 1.35fr) minmax(0, 0.65fr)" }}>
        <section className="panel" style={{ padding: 0 }}>
          <div className="not-today-header">
            <h2>Weekly availability</h2>
            {slots && <span className="count" style={{ float: "right" }}>{slots.length} slots</span>}
          </div>
          {error && (
            <p className="error" role="alert" style={{ padding: "0 20px 12px" }}>
              {error}
            </p>
          )}
          {slots && slots.length === 0 && editing !== "new" && (
            <div className="empty-state">
              <p>No time slots yet.</p>
              <div className="row" style={{ marginTop: 12 }}>
                <button className="primary" onClick={() => setEditing("new")}>
                  Add a slot
                </button>
                <button onClick={() => void run(api.addExampleSlots)}>Add example slots</button>
              </div>
            </div>
          )}
          {slots && slots.length > 0 && (
            <ul className="slot-list">
              {slots.map((s) => (
                <li key={s.id} className="slot-item">
                  {editing === s.id ? (
                    <SlotForm
                      initial={{
                        name: s.name,
                        days: s.days,
                        start: s.start_time,
                        end: s.end_time,
                        callsOk: s.calls_ok,
                        touched: true,
                      }}
                      onCancel={() => setEditing(null)}
                      onSave={async (f) => {
                        await api.updateSlot(s.id, toInput(f));
                        setEditing(null);
                        await reload();
                      }}
                    />
                  ) : (
                    <>
                      <div className="slot-row">
                        <div className="slot-info">
                          <strong className="slot-name">{s.name}</strong>
                          <span className="slot-meta">
                            {formatDays(s.days)} · {s.start_time}–{s.end_time} · {s.minutes} min
                          </span>
                          {s.calls_ok && <span className="chip">📞 Calls OK</span>}
                        </div>
                        <div className="slot-actions">
                          <button aria-label={`Edit ${s.name}`} onClick={() => setEditing(s.id)}>
                            Edit
                          </button>
                          <button aria-label={`Delete ${s.name}`} onClick={() => setConfirmId(s.id)}>
                            Delete
                          </button>
                        </div>
                      </div>
                      {confirmId === s.id && (
                        <div className="row">
                          <span>Delete {s.name}?</span>
                          <button
                            className="danger"
                            onClick={async () => {
                              setConfirmId(null);
                              await run(() => api.deleteSlot(s.id));
                            }}
                          >
                            Yes, delete
                          </button>
                          <button onClick={() => setConfirmId(null)}>Cancel</button>
                        </div>
                      )}
                    </>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>

        <aside className="profile-panel">
          <h2>Scheduling rule</h2>
          <p className="muted" style={{ marginTop: 8 }}>
            Phone Call steps can only go into slots you mark as Calls OK. In Person and None can use
            any slot that fits.
          </p>
        </aside>
      </div>
      {form}
    </div>
  );
}

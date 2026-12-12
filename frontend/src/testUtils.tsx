import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import type { DailyPlan, PlanItem, PlanSlot, Step, Task } from "./api";
import * as api from "./api";
import App from "./App";

export const mocked = vi.mocked(api);

export function makeStep(id: number, text: string, extra: Partial<Step> = {}): Step {
  return {
    id,
    position: id,
    text,
    estimated_minutes: null,
    done: false,
    done_at: null,
    communication_type: "none",
    ...extra,
  };
}

export function makeTask(id: number, title: string, extra: Partial<Task> = {}): Task {
  const steps = extra.steps ?? [];
  return {
    id,
    title,
    kind: "general",
    status: "not_started",
    estimated_minutes: null,
    due_on: null,
    follow_up_on: null,
    notes: null,
    created_at: "2030-01-01T00:00:00Z",
    updated_at: "2030-01-01T00:00:00Z",
    completed_at: null,
    steps,
    next_step: steps.find((s) => !s.done) ?? null,
    ...extra,
  };
}

export function renderApp(route = "/tasks", healthy = true) {
  mocked.listMessages.mockResolvedValue([]);
  if (healthy) {
    mocked.getHealth.mockResolvedValue({ status: "ok", database: "ok", version: "0.0.0" });
  } else {
    mocked.getHealth.mockRejectedValue(new Error("down"));
  }
  return render(
    <MemoryRouter initialEntries={[route]}>
      <App />
    </MemoryRouter>,
  );
}

export const emptyPlan: DailyPlan = {
  plan_date: "2030-01-07",
  created_at: "2030-01-07T11:00:00Z",
  updated_at: "2030-01-07T11:00:00Z",
  utilization_percent: 70,
  tasks_without_next_step: 0,
  slots: [],
  not_today: [],
};

export function makeItem(id: number, step_text: string, extra: Partial<PlanItem> = {}): PlanItem {
  return {
    id,
    task_id: id,
    task_title: `Sample task ${id}`,
    step_id: id,
    step_text,
    estimated_minutes: 5,
    status: "planned",
    slot_id: null,
    position: id,
    due_on: null,
    needs_call_friendly_slot: false,
    ...extra,
  };
}

export function makeSlot(slot_id: number, name: string, extra: Partial<PlanSlot> = {}): PlanSlot {
  return {
    slot_id,
    name,
    start_time: "12:30",
    end_time: "13:00",
    capacity_minutes: 21,
    used_minutes: 0,
    items: [],
    ...extra,
  };
}

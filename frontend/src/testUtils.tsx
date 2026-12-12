import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import type { Step, Task } from "./api";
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
    has_prep_pack: false,
    ...extra,
  };
}

export function renderApp(route = "/", healthy = true) {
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

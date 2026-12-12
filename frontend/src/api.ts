export type Status = "not_started" | "ready" | "in_progress" | "waiting" | "done";
export type CommunicationType = "none" | "phone_call" | "in_person";
export type Kind = "general" | "call";

export interface Step {
  id: number;
  position: number;
  text: string;
  estimated_minutes: number | null;
  done: boolean;
  done_at: string | null;
  communication_type: CommunicationType;
}

export interface Task {
  id: number;
  title: string;
  kind: Kind;
  status: Status;
  estimated_minutes: number | null;
  due_on: string | null;
  follow_up_on: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  steps: Step[];
  next_step: Step | null;
}

export interface TaskPatch {
  title?: string;
  kind?: Kind;
  status?: Status;
  estimated_minutes?: number | null;
  due_on?: string | null;
  follow_up_on?: string | null;
  notes?: string | null;
}

export interface Health {
  status: string;
  database: string;
  version: string;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function errorText(e: unknown): string {
  return e instanceof Error ? e.message : "Something went wrong.";
}

async function responseMessage(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return "Some of that input isn't valid.";
  } catch {
    // fall through to the generic message
  }
  return `Request failed (${res.status}).`;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Can't reach the backend. Is it running?");
  }
  if (!res.ok) throw new ApiError(res.status, await responseMessage(res));
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const getHealth = () => request<Health>("GET", "/health");
export const listTasks = () => request<Task[]>("GET", "/tasks");
export const getTask = (id: number) => request<Task>("GET", `/tasks/${id}`);
export const createTask = (title: string) => request<Task>("POST", "/tasks", { title });
export const updateTask = (id: number, patch: TaskPatch) =>
  request<Task>("PATCH", `/tasks/${id}`, patch);
export const deleteTask = (id: number) => request<void>("DELETE", `/tasks/${id}`);
export const addStep = (
  id: number,
  step: { text: string; estimated_minutes?: number | null; communication_type?: CommunicationType },
) => request<Task>("POST", `/tasks/${id}/steps`, step);
export const updateStep = (id: number, stepId: number, patch: { communication_type: CommunicationType }) =>
  request<Task>("PATCH", `/tasks/${id}/steps/${stepId}`, patch);
export const completeStep = (id: number, stepId: number) =>
  request<Task>("POST", `/tasks/${id}/steps/${stepId}/complete`);
export const deleteStep = (id: number, stepId: number) =>
  request<void>("DELETE", `/tasks/${id}/steps/${stepId}`);

export const getFirstStep = (id: number) => request<Task>("POST", `/tasks/${id}/ai/first-step`);
export const makeSmaller = (id: number) => request<Task>("POST", `/tasks/${id}/ai/smaller`);

export interface Message {
  id: number;
  task_id: number;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface Profile {
  about_me: string;
  updated_at: string;
}

export const getProfile = () => request<Profile>("GET", "/profile");
export const saveProfile = (about_me: string) => request<Profile>("PUT", "/profile", { about_me });
export const listMessages = (taskId: number) =>
  request<Message[]>("GET", `/tasks/${taskId}/messages`);
export const sendMessage = (taskId: number, content: string) =>
  request<{ user_message: Message; assistant_message: Message }>(
    "POST",
    `/tasks/${taskId}/messages`,
    { content },
  );

export interface PrepPack {
  have_ready: string[];
  opening_line: string;
  qa: { they_ask: string; you_say: string }[];
  backup_phrases: string[];
  no_call_option: string | null;
  glossary: { term: string; note_en: string; note_zh: string }[];
  communication_type: "phone_call" | "in_person";
  created_at: string;
  updated_at: string;
}

export const NO_PREP_PACK = "No prep pack";

/** Resolves to null only for the explicit "no pack saved yet" answer; other errors are thrown. */
export async function getPrepPack(taskId: number, stepId: number): Promise<PrepPack | null> {
  try {
    return await request<PrepPack>("GET", `/tasks/${taskId}/steps/${stepId}/prep-pack`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404 && e.message === NO_PREP_PACK) return null;
    throw e;
  }
}
export const generatePrepPack = (
  taskId: number,
  stepId: number,
  options?: { feedback?: string; regenerate?: boolean },
) => request<PrepPack>("POST", `/tasks/${taskId}/steps/${stepId}/prep-pack`, options);

export interface TimeSlot {
  id: number;
  name: string;
  days: number[];
  start_time: string;
  end_time: string;
  calls_ok: boolean;
  minutes: number;
}

export type TimeSlotInput = Omit<TimeSlot, "id" | "minutes">;

export const listSlots = () => request<TimeSlot[]>("GET", "/time-slots");
export const createSlot = (slot: TimeSlotInput) => request<TimeSlot>("POST", "/time-slots", slot);
export const updateSlot = (id: number, patch: Partial<TimeSlotInput>) =>
  request<TimeSlot>("PATCH", `/time-slots/${id}`, patch);
export const deleteSlot = (id: number) => request<void>("DELETE", `/time-slots/${id}`);
export const addExampleSlots = () => request<TimeSlot[]>("POST", "/time-slots/examples");

export type PlanItemStatus = "planned" | "completed" | "missed" | "not_today";

export interface PlanItem {
  id: number;
  task_id: number | null;
  task_title: string;
  step_id: number | null;
  step_text: string;
  estimated_minutes: number;
  status: PlanItemStatus;
  slot_id: number | null;
  position: number;
  due_on: string | null;
  needs_call_friendly_slot: boolean;
}

export interface PlanSlot {
  slot_id: number;
  name: string;
  start_time: string;
  end_time: string;
  capacity_minutes: number;
  used_minutes: number;
  items: PlanItem[];
}

export interface DailyPlan {
  plan_date: string;
  created_at: string;
  updated_at: string;
  utilization_percent: number;
  tasks_without_next_step: number;
  slots: PlanSlot[];
  not_today: PlanItem[];
}

export const getTodayPlan = () => request<DailyPlan>("GET", "/plans/today");
export const replanToday = () => request<DailyPlan>("POST", "/plans/today/replan");
export const completePlanItem = (id: number) =>
  request<DailyPlan>("POST", `/plans/items/${id}/complete`);
export const movePlanItem = (id: number) => request<DailyPlan>("POST", `/plans/items/${id}/move`);
export const getPlanningSettings = () =>
  request<{ utilization_percent: number }>("GET", "/planning/settings");
export const savePlanningSettings = (utilization_percent: number) =>
  request<{ utilization_percent: number }>("PATCH", "/planning/settings", { utilization_percent });

import type { Status } from "./api";

export const STATUS_LABELS: Record<Status, string> = {
  not_started: "Not started",
  ready: "Ready to start",
  in_progress: "In progress",
  waiting: "Waiting on others",
  done: "Done",
};

// Parses YYYY-MM-DD as a local date so the day never shifts with the timezone.
export function shortDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

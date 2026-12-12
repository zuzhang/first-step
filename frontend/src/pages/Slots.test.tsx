import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ApiError } from "../api";
import type { TimeSlot } from "../api";
import { mocked, renderApp } from "../testUtils";
import { formatDays } from "./Slots";

const slot = (id: number, extra: Partial<TimeSlot> = {}): TimeSlot => ({
  id,
  name: "Lunch",
  days: [1, 2, 3, 4, 5],
  start_time: "12:30",
  end_time: "13:00",
  calls_ok: true,
  minutes: 30,
  ...extra,
});

const open = (slots: TimeSlot[]) => {
  mocked.listSlots.mockResolvedValue(slots);
  renderApp("/settings/slots");
};

async function fillForm(days: string[], start: string, end: string, name = "Test slot") {
  await userEvent.click(await screen.findByRole("button", { name: "Add a slot" }));
  await userEvent.type(screen.getByLabelText("Name"), name);
  for (const d of days) await userEvent.click(screen.getByRole("button", { name: d }));
  fireEvent.change(screen.getByLabelText("Start"), { target: { value: start } });
  fireEvent.change(screen.getByLabelText("End"), { target: { value: end } });
}

const callsBox = () => screen.getByLabelText("OK for phone calls") as HTMLInputElement;
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"];

describe("Slots page", () => {
  it("formats days compactly", () => {
    expect(formatDays([1, 2, 3, 4, 5])).toBe("Mon–Fri");
    expect(formatDays([6])).toBe("Sat");
    expect(formatDays([1, 3, 5])).toBe("Mon, Wed, Fri");
  });

  it("header link opens the page", async () => {
    mocked.listTasks.mockResolvedValue([]);
    mocked.listSlots.mockResolvedValue([]);
    renderApp("/");
    await userEvent.click(await screen.findByRole("link", { name: "Time slots" }));
    expect(await screen.findByText("Your time slots")).toBeInTheDocument();
  });

  it("empty state offers example slots", async () => {
    open([]);
    expect(await screen.findByText("No time slots yet.")).toBeInTheDocument();
    mocked.addExampleSlots.mockResolvedValue([]);
    mocked.listSlots.mockResolvedValue([
      slot(1),
      slot(2, { name: "Evening", start_time: "19:30", end_time: "21:00", minutes: 90, calls_ok: false }),
      slot(3, { name: "Saturday morning", days: [6], start_time: "09:00", end_time: "11:00", minutes: 120 }),
    ]);
    await userEvent.click(screen.getByRole("button", { name: "Add example slots" }));
    expect(mocked.addExampleSlots).toHaveBeenCalled();
    expect(await screen.findByText("Evening")).toBeInTheDocument();
    expect(screen.getByText("Saturday morning")).toBeInTheDocument();
    expect(screen.getByText("Mon–Fri · 12:30–13:00 · 30 min")).toBeInTheDocument();
    expect(screen.getAllByText("📞 Calls OK")).toHaveLength(2);
  });

  it("adds a slot", async () => {
    open([]);
    mocked.createSlot.mockResolvedValue(slot(1));
    await fillForm(["Mon", "Wed"], "12:30", "13:00", "Lunch");
    mocked.listSlots.mockResolvedValue([slot(1, { days: [1, 3] })]);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(mocked.createSlot).toHaveBeenCalledWith({
      name: "Lunch",
      days: [1, 3],
      start_time: "12:30",
      end_time: "13:00",
      calls_ok: true,
    });
    expect(await screen.findByText("Mon, Wed · 12:30–13:00 · 30 min")).toBeInTheDocument();
  });

  it("edits a slot", async () => {
    open([slot(1)]);
    mocked.updateSlot.mockResolvedValue(slot(1));
    await userEvent.click(await screen.findByRole("button", { name: "Edit Lunch" }));
    const name = screen.getByLabelText("Name");
    await userEvent.clear(name);
    await userEvent.type(name, "Noon");
    mocked.listSlots.mockResolvedValue([slot(1, { name: "Noon" })]);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(mocked.updateSlot).toHaveBeenCalledWith(1, expect.objectContaining({ name: "Noon", calls_ok: true }));
    expect(await screen.findByText("Noon")).toBeInTheDocument();
  });

  it("deletes after confirmation", async () => {
    open([slot(1)]);
    mocked.deleteSlot.mockResolvedValue(undefined);
    await userEvent.click(await screen.findByRole("button", { name: "Delete Lunch" }));
    expect(mocked.deleteSlot).not.toHaveBeenCalled();
    mocked.listSlots.mockResolvedValue([]);
    await userEvent.click(screen.getByRole("button", { name: "Yes, delete" }));
    expect(mocked.deleteSlot).toHaveBeenCalledWith(1);
    expect(await screen.findByText("No time slots yet.")).toBeInTheDocument();
  });

  it("cancelling delete keeps the slot", async () => {
    open([slot(1)]);
    await userEvent.click(await screen.findByRole("button", { name: "Delete Lunch" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(mocked.deleteSlot).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Delete Lunch" })).toBeInTheDocument();
  });

  it("calls OK default: weekday daytime checked", async () => {
    open([]);
    await fillForm(WEEKDAYS, "12:30", "13:00");
    expect(callsBox().checked).toBe(true);
  });

  it("calls OK default: weekday evening unchecked", async () => {
    open([]);
    await fillForm(WEEKDAYS, "19:30", "21:00");
    expect(callsBox().checked).toBe(false);
  });

  it("calls OK default: Saturday unchecked", async () => {
    open([]);
    await fillForm(["Sat"], "09:00", "11:00");
    expect(callsBox().checked).toBe(false);
  });

  it("stops auto-updating after the user touches the checkbox", async () => {
    open([]);
    await fillForm(WEEKDAYS, "12:30", "13:00");
    await userEvent.click(callsBox());
    expect(callsBox().checked).toBe(false);
    fireEvent.change(screen.getByLabelText("Start"), { target: { value: "10:00" } });
    expect(callsBox().checked).toBe(false);
  });

  it("shows the backend overlap message", async () => {
    open([]);
    mocked.createSlot.mockRejectedValue(new ApiError(409, "Overlaps Lunch"));
    await fillForm(["Mon"], "12:30", "13:00");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Overlaps Lunch");
  });

  it("blocks end before start and missing fields", async () => {
    open([]);
    await fillForm(["Mon"], "13:00", "12:00");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("End time must be after start time.");
    expect(mocked.createSlot).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Mon" }));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Pick at least one day.");
  });
});

import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { ApiError } from "../api";
import type { DailyPlan } from "../api";
import { emptyPlan, makeItem, makeSlot, mocked, renderApp } from "../testUtils";

const lunch = makeSlot(1, "Lunch", {
  capacity_minutes: 21,
  used_minutes: 12,
  items: [
    makeItem(1, "Find the sample number", { slot_id: 1, due_on: "2030-01-09" }),
    makeItem(2, "Check the sample gauge", { slot_id: 1, estimated_minutes: 7 }),
  ],
});
const evening = makeSlot(2, "Evening", {
  start_time: "19:30",
  end_time: "21:00",
  capacity_minutes: 63,
  used_minutes: 0,
});
const plan: DailyPlan = { ...emptyPlan, slots: [lunch, evening] };

beforeEach(() => {
  mocked.getPlanningSettings.mockResolvedValue({ utilization_percent: 70 });
});

describe("Today's Plan", () => {
  it("renders slot cards in order with capacity", async () => {
    mocked.getTodayPlan.mockResolvedValue(plan);
    renderApp("/");
    const card = await screen.findByRole("region", { name: "Lunch" });
    expect(within(card).getByText("12:30–13:00")).toBeInTheDocument();
    expect(within(card).getByText("12 / 21 min")).toBeInTheDocument();
    expect(within(card).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "12");
    expect(within(card).getByRole("progressbar")).toHaveAttribute("aria-valuemax", "21");
    expect(within(card).getByText(/due 2030-01-09/)).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "Sample task 1" })).toHaveAttribute(
      "href",
      "/tasks/1",
    );
    const names = screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"));
    expect(names).toEqual(["Lunch", "Evening"]);
    expect(screen.getByText(/Monday, Jan 7/)).toBeInTheDocument();
    expect(screen.getByText(/0 of 2 done/)).toBeInTheDocument();
  });

  it("marks an item done", async () => {
    mocked.getTodayPlan.mockResolvedValue(plan);
    const after: DailyPlan = {
      ...plan,
      slots: [
        { ...lunch, items: [{ ...lunch.items[0], status: "completed" }, lunch.items[1]] },
        evening,
      ],
    };
    mocked.completePlanItem.mockResolvedValue(after);
    renderApp("/");
    const row = (await screen.findByText("Find the sample number")).closest("li")!;
    await userEvent.click(within(row).getByRole("button", { name: "Done" }));
    expect(mocked.completePlanItem).toHaveBeenCalledWith(1);
    expect(await screen.findByLabelText("Completed")).toBeInTheDocument();
    expect(screen.getByText("Find the sample number")).toHaveClass("step-text");
    expect(within(row).queryByRole("button", { name: "Done" })).not.toBeInTheDocument();
    expect(screen.getByText(/1 of 2 done/)).toBeInTheDocument();
  });

  it("moves an item to another slot", async () => {
    mocked.getTodayPlan.mockResolvedValue(plan);
    const moved = lunch.items[1];
    mocked.movePlanItem.mockResolvedValue({
      ...plan,
      slots: [
        { ...lunch, items: [lunch.items[0]] },
        { ...evening, items: [{ ...moved, slot_id: 2 }] },
      ],
    });
    renderApp("/");
    const row = (await screen.findByText("Check the sample gauge")).closest("li")!;
    await userEvent.click(within(row).getByRole("button", { name: "Move" }));
    const card = await screen.findByRole("region", { name: "Evening" });
    expect(within(card).getByText("Check the sample gauge")).toBeInTheDocument();
  });

  it("labels missed items and keeps Move", async () => {
    mocked.getTodayPlan.mockResolvedValue({
      ...plan,
      slots: [{ ...lunch, items: [{ ...lunch.items[0], status: "missed" }] }],
    });
    renderApp("/");
    expect(await screen.findByText("Missed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Move" })).toBeInTheDocument();
  });

  it("shows the call-friendly warning only when flagged, with Done and Move enabled", async () => {
    mocked.getTodayPlan.mockResolvedValue({
      ...plan,
      slots: [
        {
          ...lunch,
          items: [
            { ...lunch.items[0], status: "missed", needs_call_friendly_slot: true },
            { ...lunch.items[1], needs_call_friendly_slot: false },
          ],
        },
      ],
    });
    renderApp("/");
    expect(await screen.findByText("Missed")).toBeInTheDocument();
    expect(screen.getAllByText("Needs a call-friendly slot")).toHaveLength(1);
    for (const b of screen.getAllByRole("button", { name: /^(Done|Move)$/ })) expect(b).toBeEnabled();
  });

  it("renders Not Today and tasks without steps", async () => {
    mocked.getTodayPlan.mockResolvedValue({
      ...plan,
      tasks_without_next_step: 3,
      not_today: [makeItem(9, "Too big for today", { status: "not_today" })],
    });
    renderApp("/");
    const section = await screen.findByRole("region", { name: "Not Today" });
    expect(within(section).getByText("Too big for today")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "Sample task 9" })).toBeInTheDocument();
    expect(screen.getByText(/3 tasks have no first step yet/)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "All Tasks" })).toHaveLength(2);
  });

  it("links to time-slot setup when there are no slots", async () => {
    mocked.getTodayPlan.mockResolvedValue(emptyPlan);
    renderApp("/");
    expect(
      await screen.findByRole("link", { name: "Set up your time slots first" }),
    ).toHaveAttribute("href", "/settings/slots");
  });

  it("re-plans once and shows the returned plan", async () => {
    mocked.getTodayPlan.mockResolvedValue(plan);
    let release: (p: DailyPlan) => void = () => undefined;
    mocked.replanToday.mockReturnValue(new Promise((r) => (release = r)));
    renderApp("/");
    const button = await screen.findByRole("button", { name: "Re-plan" });
    await userEvent.click(button);
    expect(screen.getByRole("button", { name: "Working…" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Working…" }));
    release({
      ...plan,
      slots: [
        { ...lunch, items: [{ ...lunch.items[0], status: "completed" }] },
        { ...evening, items: [lunch.items[1]] },
      ],
    });
    expect(await screen.findByText(/1 of 2 done/)).toBeInTheDocument();
    expect(mocked.replanToday).toHaveBeenCalledTimes(1);
  });

  it("loads and saves the utilization setting", async () => {
    mocked.getTodayPlan.mockResolvedValue(plan);
    mocked.getPlanningSettings.mockResolvedValue({ utilization_percent: 60 });
    mocked.savePlanningSettings.mockResolvedValue({ utilization_percent: 80 });
    renderApp("/");
    await userEvent.click(await screen.findByText("Planning settings"));
    const input = await screen.findByLabelText(/Planning utilization/);
    expect(input).toHaveValue(60);
    expect(screen.getByText(/not today's existing plan/)).toBeInTheDocument();
    await userEvent.clear(input);
    await userEvent.type(input, "80");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(mocked.savePlanningSettings).toHaveBeenCalledWith(80);
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
  });

  it("rejects an out-of-range utilization without calling the API", async () => {
    mocked.getTodayPlan.mockResolvedValue(plan);
    renderApp("/");
    await userEvent.click(await screen.findByText("Planning settings"));
    const input = await screen.findByLabelText(/Planning utilization/);
    await userEvent.clear(input);
    await userEvent.type(input, "5");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Enter a whole number from 10 to 100.")).toBeInTheDocument();
    expect(mocked.savePlanningSettings).not.toHaveBeenCalled();
  });

  it("shows loading, then a retryable load error", async () => {
    mocked.getTodayPlan
      .mockRejectedValueOnce(new ApiError(0, "Can't reach the backend. Is it running?"))
      .mockResolvedValueOnce(plan);
    renderApp("/");
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the backend");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("region", { name: "Lunch" })).toBeInTheDocument();
  });

  it("keeps the page usable after an action error", async () => {
    mocked.getTodayPlan.mockResolvedValue(plan);
    mocked.completePlanItem.mockRejectedValue(new ApiError(409, "This task or step no longer exists"));
    renderApp("/");
    const row = (await screen.findByText("Find the sample number")).closest("li")!;
    await userEvent.click(within(row).getByRole("button", { name: "Done" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("no longer exists");
    expect(within(row).getByRole("button", { name: "Done" })).toBeEnabled();
  });
});

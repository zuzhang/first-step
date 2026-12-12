import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ApiError } from "../api";
import type { Task } from "../api";
import { makeStep, makeTask, mocked, renderApp } from "../testUtils";

const card = (title: string) => screen.getByText(title).closest("article") as HTMLElement;

describe("task list", () => {
  it("groups in order with counts, hides empty groups and done tasks", async () => {
    mocked.listTasks.mockResolvedValue([
      makeTask(1, "Waiting one", { status: "waiting" }),
      makeTask(2, "Fresh one"),
      makeTask(3, "Fresh two"),
      makeTask(4, "Ready one", { status: "ready", steps: [makeStep(1, "Open the box")] }),
      makeTask(5, "Finished one", { status: "done" }),
    ]);
    renderApp();
    await screen.findByText("Ready one");
    const headers = screen.getAllByRole("button", { expanded: true }).map((b) => b.textContent);
    expect(headers).toEqual(["▾Ready to start1", "▾Not started2", "▾Waiting on others1"]);
    expect(screen.queryByText("In progress")).not.toBeInTheDocument();
    expect(screen.queryByText("Finished one")).not.toBeInTheDocument();
    expect(screen.getByText(/4 open/)).toBeInTheDocument();
  });

  it("collapses a group", async () => {
    mocked.listTasks.mockResolvedValue([makeTask(1, "Fresh one")]);
    renderApp();
    await userEvent.click(await screen.findByRole("button", { name: /Not started/ }));
    expect(screen.queryByText("Fresh one")).not.toBeInTheDocument();
  });

  it("shows the empty state", async () => {
    mocked.listTasks.mockResolvedValue([]);
    renderApp();
    expect(
      await screen.findByText("Nothing here. Add something you have been putting off."),
    ).toBeInTheDocument();
  });

  it("renders next-step line, chips and the right button per status", async () => {
    mocked.listTasks.mockResolvedValue([
      makeTask(1, "Call the sample clinic", {
        kind: "call",
        status: "ready",
        estimated_minutes: 10,
        due_on: "2030-12-15",
        steps: [makeStep(1, "Find the number")],
      }),
      makeTask(2, "Mow the sample lawn", {
        status: "in_progress",
        steps: [makeStep(2, "Fuel the mower")],
      }),
      makeTask(3, "Plain task"),
      makeTask(4, "Parcel task", {
        status: "waiting",
        follow_up_on: "2030-01-09",
      }),
      makeTask(5, "All done steps", {
        status: "in_progress",
        steps: [makeStep(3, "Only step", { done: true })],
      }),
    ]);
    renderApp();
    await screen.findByText("Plain task");

    const c1 = within(card("Call the sample clinic"));
    expect(c1.getByText("Next: Find the number")).toBeInTheDocument();
    for (const chip of ["~10 min", "Call", "Due Dec 15"]) expect(c1.getByText(chip)).toBeInTheDocument();
    expect(c1.getByRole("button", { name: "Start" })).toBeInTheDocument();
    expect(within(card("Mow the sample lawn")).getByRole("button", { name: "Done" })).toBeInTheDocument();
    const c3 = within(card("Plain task"));
    expect(c3.getByText("No first step yet")).toBeInTheDocument();
    expect(c3.getByRole("button", { name: "Get first step" })).toBeInTheDocument();
    const c4 = within(card("Parcel task"));
    expect(c4.getByText("Follow up Jan 9")).toBeInTheDocument();
    expect(c4.getByRole("button", { name: "Update" })).toBeInTheDocument();
    expect(within(card("All done steps")).getByRole("button", { name: "Finish task" })).toBeInTheDocument();
  });

  it("quick add: Enter adds a task and clears input", async () => {
    mocked.listTasks.mockResolvedValue([]);
    mocked.createTask.mockResolvedValue(makeTask(7, "Sort the sample drawer"));
    renderApp();
    const input = await screen.findByPlaceholderText("What have you been putting off?");
    await userEvent.type(input, "  Sort the sample drawer {Enter}");
    expect(mocked.createTask).toHaveBeenCalledWith("Sort the sample drawer");
    expect(await screen.findByText("Sort the sample drawer")).toBeInTheDocument();
    expect(input).toHaveValue("");
  });

  it("quick add: empty input shows a message and sends nothing", async () => {
    mocked.listTasks.mockResolvedValue([]);
    renderApp();
    await userEvent.type(await screen.findByPlaceholderText(/putting off/), "{Enter}");
    expect(screen.getByText("Type a title first.")).toBeInTheDocument();
    expect(mocked.createTask).not.toHaveBeenCalled();
  });

  it("Start sets in_progress and opens the detail page", async () => {
    const ready = makeTask(1, "Ready one", { status: "ready", steps: [makeStep(1, "Open the box")] });
    mocked.listTasks.mockResolvedValue([ready]);
    mocked.updateTask.mockResolvedValue({ ...ready, status: "in_progress" });
    mocked.getTask.mockResolvedValue({ ...ready, status: "in_progress" });
    renderApp();
    await userEvent.click(await screen.findByRole("button", { name: "Start" }));
    expect(mocked.updateTask).toHaveBeenCalledWith(1, { status: "in_progress" });
    expect(await screen.findByRole("link", { name: "← All tasks" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Ready one" })).toBeInTheDocument();
  });

  it("Done completes the next step and stays on the list", async () => {
    const steps = [makeStep(1, "First thing"), makeStep(2, "Second thing")];
    const t = makeTask(1, "Busy one", { status: "in_progress", steps });
    mocked.listTasks.mockResolvedValue([t]);
    mocked.completeStep.mockResolvedValue(
      makeTask(1, "Busy one", {
        status: "in_progress",
        steps: [makeStep(1, "First thing", { done: true }), steps[1]],
      }),
    );
    renderApp();
    await userEvent.click(await screen.findByRole("button", { name: "Done" }));
    expect(mocked.completeStep).toHaveBeenCalledWith(1, 1);
    expect(await screen.findByText("Next: Second thing")).toBeInTheDocument();
  });

  it("Finish task sets done and removes the card", async () => {
    const t = makeTask(1, "Last one", {
      status: "in_progress",
      steps: [makeStep(1, "Only", { done: true })],
    });
    mocked.listTasks.mockResolvedValue([t]);
    mocked.updateTask.mockResolvedValue({ ...t, status: "done" });
    renderApp();
    await userEvent.click(await screen.findByRole("button", { name: "Finish task" }));
    expect(mocked.updateTask).toHaveBeenCalledWith(1, { status: "done" });
    expect(await screen.findByText(/Nothing here/)).toBeInTheDocument();
  });

  it("Get first step calls the API and the card moves to Ready to start", async () => {
    const t = makeTask(1, "Plain task");
    mocked.listTasks.mockResolvedValue([t]);
    renderApp();
    let finish: (v: Task) => void = () => {};
    mocked.getFirstStep.mockReturnValue(new Promise<Task>((r) => (finish = r)));
    await userEvent.click(await screen.findByRole("button", { name: "Get first step" }));
    expect(screen.getByRole("button", { name: "Thinking…" })).toBeDisabled();
    finish(makeTask(1, "Plain task", { status: "ready", steps: [makeStep(1, "Find the form")] }));
    expect(await screen.findByText("Ready to start")).toBeInTheDocument();
    expect(screen.getByText("Next: Find the form")).toBeInTheDocument();
    expect(mocked.getFirstStep).toHaveBeenCalledWith(1);
    expect(screen.queryByRole("heading", { name: "Plain task" })).not.toBeInTheDocument();
  });

  it("Get first step shows the failure message on 502", async () => {
    mocked.listTasks.mockResolvedValue([makeTask(1, "Plain task")]);
    renderApp();
    mocked.getFirstStep.mockRejectedValue(new ApiError(502, "AI suggestion failed"));
    await userEvent.click(await screen.findByRole("button", { name: "Get first step" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The assistant could not suggest a step. Try again or add one yourself.",
    );
    expect(screen.getByRole("button", { name: "Get first step" })).toBeEnabled();
  });

  it("clicking the card opens the detail page", async () => {
    const t = makeTask(1, "Plain task");
    mocked.listTasks.mockResolvedValue([t]);
    mocked.getTask.mockResolvedValue(t);
    renderApp();
    await userEvent.click(await screen.findByText("No first step yet"));
    expect(await screen.findByRole("heading", { name: "Plain task" })).toBeInTheDocument();
  });

  it("shows an error when loading fails and stays usable", async () => {
    mocked.listTasks.mockRejectedValue(new ApiError(0, "Can't reach the backend. Is it running?"));
    mocked.createTask.mockResolvedValue(makeTask(2, "Still works"));
    renderApp();
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the backend");
    await userEvent.type(screen.getByPlaceholderText(/putting off/), "Still works{Enter}");
    expect(await screen.findByText("Still works")).toBeInTheDocument();
  });

  it("shows an error when an action fails", async () => {
    const t = makeTask(1, "Busy one", { status: "in_progress", steps: [makeStep(1, "A step")] });
    mocked.listTasks.mockResolvedValue([t]);
    mocked.completeStep.mockRejectedValue(new ApiError(500, "Request failed (500)."));
    renderApp();
    await userEvent.click(await screen.findByRole("button", { name: "Done" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Request failed (500).");
    expect(screen.getByRole("button", { name: "Done" })).toBeEnabled();
  });

  it("shows the Prep pack ready chip only for call tasks with a pack", async () => {
    mocked.listTasks.mockResolvedValue([
      makeTask(1, "Call with pack", { kind: "call", has_prep_pack: true }),
      makeTask(2, "Call without pack", { kind: "call" }),
      makeTask(3, "General with pack", { has_prep_pack: true }),
    ]);
    renderApp();
    await screen.findByText("Call with pack");
    expect(within(card("Call with pack")).getByText("Prep pack ready")).toBeInTheDocument();
    expect(within(card("Call without pack")).queryByText("Prep pack ready")).not.toBeInTheDocument();
    expect(within(card("General with pack")).queryByText("Prep pack ready")).not.toBeInTheDocument();
  });
});

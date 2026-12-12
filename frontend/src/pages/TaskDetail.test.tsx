import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ApiError } from "../api";
import type { Task } from "../api";
import { makeStep, makeTask, mocked, renderApp } from "../testUtils";

const steps = () => [makeStep(1, "Find the number"), makeStep(2, "Dial it", { estimated_minutes: 5 })];

function open(task = makeTask(1, "Call the sample clinic", { status: "ready", steps: steps() })) {
  mocked.getTask.mockResolvedValue(task);
  renderApp(`/tasks/${task.id}`);
  return task;
}

describe("task detail", () => {
  it("shows the next step and Done moves to the following one", async () => {
    const t = open();
    expect(await screen.findByText("Find the number", { selector: ".next-text" })).toBeInTheDocument();
    expect(screen.getByText("← now")).toBeInTheDocument();
    mocked.completeStep.mockResolvedValue(
      makeTask(1, t.title, {
        status: "in_progress",
        steps: [makeStep(1, "Find the number", { done: true }), steps()[1]],
      }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(mocked.completeStep).toHaveBeenCalledWith(1, 1);
    expect(await screen.findByText("Dial it", { selector: ".next-text" })).toBeInTheDocument();
    expect(screen.getByText("~5 min", { selector: ".next-box *" })).toBeInTheDocument();
    expect(screen.getByText("Find the number").closest("li")).toHaveClass("done");
  });

  it("shows the empty prompt when there are no steps", async () => {
    open(makeTask(1, "Plain task"));
    expect(
      await screen.findByText("No first step yet. What is the smallest thing you could do first?"),
    ).toBeInTheDocument();
  });

  it("shows All steps done and Finish task sets done", async () => {
    const t = makeTask(1, "Wrap up", {
      status: "in_progress",
      steps: [makeStep(1, "Only", { done: true })],
    });
    open(t);
    mocked.updateTask.mockResolvedValue({ ...t, status: "done" });
    await screen.findByText("All steps done");
    await userEvent.click(screen.getByRole("button", { name: "Finish task" }));
    expect(mocked.updateTask).toHaveBeenCalledWith(1, { status: "done" });
  });

  it("adds a step with minutes", async () => {
    const t = open(makeTask(1, "Plain task"));
    mocked.addStep.mockResolvedValue(
      makeTask(1, t.title, { status: "ready", steps: [makeStep(9, "Open the box", { estimated_minutes: 3 })] }),
    );
    await userEvent.type(await screen.findByLabelText("New step"), "Open the box");
    await userEvent.type(screen.getByLabelText("Step minutes (optional)"), "3");
    await userEvent.click(screen.getByRole("button", { name: "Add step" }));
    expect(mocked.addStep).toHaveBeenCalledWith(1, { text: "Open the box", estimated_minutes: 3 });
    expect(await screen.findByText("Open the box", { selector: ".next-text" })).toBeInTheDocument();
    expect(screen.getByLabelText("New step")).toHaveValue("");
  });

  it("rejects an empty step and bad minutes without a request", async () => {
    open(makeTask(1, "Plain task"));
    await userEvent.click(await screen.findByRole("button", { name: "Add step" }));
    expect(screen.getByText("Type a step first.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("New step"), "x");
    await userEvent.type(screen.getByLabelText("Step minutes (optional)"), "999");
    await userEvent.click(screen.getByRole("button", { name: "Add step" }));
    expect(screen.getByText("Minutes must be 1–480.")).toBeInTheDocument();
    expect(mocked.addStep).not.toHaveBeenCalled();
  });

  it("deletes a step", async () => {
    const t = open();
    mocked.deleteStep.mockResolvedValue(undefined);
    mocked.getTask.mockResolvedValue(makeTask(1, t.title, { status: "ready", steps: [steps()[1]] }));
    await userEvent.click(await screen.findByRole("button", { name: "Delete step: Find the number" }));
    expect(mocked.deleteStep).toHaveBeenCalledWith(1, 1);
    expect(await screen.findByText("Dial it", { selector: ".next-text" })).toBeInTheDocument();
    expect(screen.queryByText("Find the number")).not.toBeInTheDocument();
  });

  it("changes status; Follow up on appears only for waiting", async () => {
    const t = open();
    expect(await screen.findByLabelText("Status")).toHaveValue("ready");
    expect(screen.queryByLabelText("Follow up on")).not.toBeInTheDocument();
    mocked.updateTask.mockResolvedValue({ ...t, status: "waiting" });
    await userEvent.selectOptions(screen.getByLabelText("Status"), "waiting");
    expect(mocked.updateTask).toHaveBeenCalledWith(1, { status: "waiting" });
    const follow = await screen.findByLabelText("Follow up on");
    mocked.updateTask.mockResolvedValue({ ...t, status: "waiting", follow_up_on: "2030-02-03" });
    await userEvent.type(follow, "2030-02-03");
    expect(mocked.updateTask).toHaveBeenLastCalledWith(1, { follow_up_on: "2030-02-03" });
  });

  it("saves due date and estimate, and toggles kind", async () => {
    const t = open();
    mocked.updateTask.mockResolvedValue(t);
    await userEvent.type(await screen.findByLabelText("Due date"), "2030-03-04");
    expect(mocked.updateTask).toHaveBeenLastCalledWith(1, { due_on: "2030-03-04" });
    mocked.updateTask.mockResolvedValue({ ...t, estimated_minutes: 20 });
    await userEvent.type(screen.getByLabelText("Estimated minutes"), "20{Enter}");
    expect(mocked.updateTask).toHaveBeenLastCalledWith(1, { estimated_minutes: 20 });
    await userEvent.click(screen.getByRole("button", { name: "Call" }));
    expect(mocked.updateTask).toHaveBeenLastCalledWith(1, { kind: "call" });
  });

  it("edits the title: Enter saves, Escape cancels", async () => {
    const t = open();
    mocked.updateTask.mockResolvedValue({ ...t, title: "Renamed task" });
    await userEvent.click(await screen.findByRole("button", { name: t.title }));
    await userEvent.clear(screen.getByLabelText("Task title"));
    await userEvent.type(screen.getByLabelText("Task title"), "Renamed task{Enter}");
    expect(mocked.updateTask).toHaveBeenCalledTimes(1);
    expect(mocked.updateTask).toHaveBeenCalledWith(1, { title: "Renamed task" });
    expect(await screen.findByRole("heading", { name: "Renamed task" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Renamed task" }));
    await userEvent.type(screen.getByLabelText("Task title"), " extra{Escape}");
    expect(mocked.updateTask).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("heading", { name: "Renamed task" })).toBeInTheDocument();
  });

  it("deletes the task after confirmation and returns to the list", async () => {
    open();
    mocked.listTasks.mockResolvedValue([]);
    mocked.deleteTask.mockResolvedValue(undefined);
    await userEvent.click(await screen.findByRole("button", { name: "Delete task" }));
    expect(mocked.deleteTask).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Yes, delete" }));
    expect(mocked.deleteTask).toHaveBeenCalledWith(1);
    expect(await screen.findByPlaceholderText(/putting off/)).toBeInTheDocument();
  });

  it("cancelling the confirmation keeps the task", async () => {
    open();
    await userEvent.click(await screen.findByRole("button", { name: "Delete task" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(mocked.deleteTask).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Delete task" })).toBeInTheDocument();
  });

  it("shows Task not found for an unknown id", async () => {
    mocked.getTask.mockRejectedValue(new ApiError(404, "Task not found"));
    renderApp("/tasks/999");
    expect(await screen.findByText("Task not found")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "← All tasks" })).toBeInTheDocument();
  });

  it("shows an error when an action fails and stays usable", async () => {
    open();
    mocked.completeStep.mockRejectedValue(new ApiError(0, "Can't reach the backend. Is it running?"));
    await userEvent.click(await screen.findByRole("button", { name: "Done" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Can't reach the backend");
    expect(screen.getByRole("button", { name: "Done" })).toBeEnabled();
  });

  it("Get first step shows the new steps and reloads the chat", async () => {
    open(makeTask(1, "Plain task"));
    const before = mocked.listMessages.mock.calls.length;
    mocked.getFirstStep.mockResolvedValue(
      makeTask(1, "Plain task", {
        status: "ready",
        steps: [makeStep(1, "Find the form", { estimated_minutes: 2 }), makeStep(2, "Fill it in")],
      }),
    );
    mocked.listMessages.mockResolvedValue([
      { id: 1, task_id: 1, role: "assistant", content: "Added steps:\n1. Find the form (~2 min)", created_at: "" },
    ]);
    await userEvent.click(await screen.findByRole("button", { name: "Get first step" }));
    expect(await screen.findByText("Find the form", { selector: ".next-text" })).toBeInTheDocument();
    expect(screen.getByText("Fill it in")).toBeInTheDocument();
    expect(await screen.findByText(/Added steps:/)).toBeInTheDocument();
    expect(mocked.listMessages.mock.calls.length).toBeGreaterThan(before);
  });

  it("Make it smaller shows the new current step before the old one", async () => {
    open();
    mocked.makeSmaller.mockResolvedValue(
      makeTask(1, "Call the sample clinic", {
        status: "ready",
        steps: [makeStep(3, "Open the contacts"), ...steps()],
      }),
    );
    await userEvent.click(await screen.findByRole("button", { name: "Make it smaller" }));
    expect(await screen.findByText("Open the contacts", { selector: ".next-text" })).toBeInTheDocument();
    const items = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(items[0]).toContain("Open the contacts");
    expect(items[1]).toContain("Find the number");
  });

  it("disables both AI buttons and shows Thinking… while waiting", async () => {
    open();
    let finish: (v: Task) => void = () => {};
    mocked.makeSmaller.mockReturnValue(new Promise<Task>((r) => (finish = r)));
    await userEvent.click(await screen.findByRole("button", { name: "Make it smaller" }));
    expect(screen.getByRole("button", { name: "Thinking…" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Done" })).toBeDisabled();
    finish(makeTask(1, "Call the sample clinic", { status: "ready", steps: steps() }));
    expect(await screen.findByRole("button", { name: "Make it smaller" })).toBeEnabled();
  });

  it("shows a message on 502 and keeps the page usable", async () => {
    open();
    mocked.makeSmaller.mockRejectedValue(new ApiError(502, "AI suggestion failed"));
    await userEvent.click(await screen.findByRole("button", { name: "Make it smaller" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The assistant could not suggest a step. Try again or add one yourself.",
    );
    expect(screen.getByRole("button", { name: "Done" })).toBeEnabled();
  });

  it("reloads the task silently on 409", async () => {
    open(makeTask(1, "Plain task"));
    mocked.getFirstStep.mockRejectedValue(new ApiError(409, "Task already has a next step"));
    mocked.getTask.mockResolvedValue(
      makeTask(1, "Plain task", { status: "ready", steps: [makeStep(1, "Existing step")] }),
    );
    await userEvent.click(await screen.findByRole("button", { name: "Get first step" }));
    expect(await screen.findByText("Existing step", { selector: ".next-text" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("offers Open Prep Pack only for a current communication step, whatever the task kind", async () => {
    open(makeTask(1, "Plain task", { steps: [makeStep(7, "Ask at the desk", { communication_type: "in_person" })] }));
    expect(await screen.findByRole("link", { name: "Open Prep Pack" })).toHaveAttribute("href", "/tasks/1/steps/7/prep");
    expect(screen.queryByText("Call prep pack")).not.toBeInTheDocument();
  });

  it("hides Open Prep Pack for a none step, even on a call task", async () => {
    open(makeTask(1, "Call the sample clinic", { kind: "call", steps: [makeStep(7, "Find the number")] }));
    await screen.findByText("Find the number", { selector: ".next-text" });
    expect(screen.queryByRole("link", { name: "Open Prep Pack" })).not.toBeInTheDocument();
    expect(screen.queryByText("Call prep pack")).not.toBeInTheDocument();
  });

  it("hides Open Prep Pack when only a later step needs a conversation", async () => {
    open(
      makeTask(1, "Plain task", {
        steps: [makeStep(7, "Find the number"), makeStep(8, "Dial it", { communication_type: "phone_call" })],
      }),
    );
    await screen.findByText("Find the number", { selector: ".next-text" });
    expect(screen.queryByRole("link", { name: "Open Prep Pack" })).not.toBeInTheDocument();
  });

  describe("step communication selector", () => {
    const sel = () => screen.getByRole("combobox", { name: "Communication: Dial it" }) as HTMLSelectElement;

    it("shows the current value and all options", async () => {
      open(makeTask(1, "T", { status: "ready", steps: [makeStep(1, "Dial it", { communication_type: "phone_call" })] }));
      await screen.findByRole("combobox", { name: "Communication: Dial it" });
      expect(sel()).toHaveValue("phone_call");
      expect(Array.from(sel().options).map((o) => o.text)).toEqual(["None", "Phone Call", "In Person"]);
    });

    it("saves via PATCH and updates the UI", async () => {
      const t = open(makeTask(1, "T", { status: "ready", steps: [makeStep(1, "Dial it")] }));
      mocked.updateStep.mockResolvedValue({
        ...t,
        steps: [makeStep(1, "Dial it", { communication_type: "in_person" })],
      });
      await screen.findByRole("combobox", { name: "Communication: Dial it" });
      await userEvent.selectOptions(sel(), "in_person");
      expect(mocked.updateStep).toHaveBeenCalledWith(1, 1, { communication_type: "in_person" });
      expect(sel()).toHaveValue("in_person");
      expect(sel()).toBeEnabled();
    });

    it("is disabled while saving and restores the old value on failure", async () => {
      open(makeTask(1, "T", { status: "ready", steps: [makeStep(1, "Dial it")] }));
      let reject: (e: unknown) => void = () => {};
      mocked.updateStep.mockReturnValue(new Promise((_, r) => (reject = r)));
      await screen.findByRole("combobox", { name: "Communication: Dial it" });
      await userEvent.selectOptions(sel(), "phone_call");
      expect(sel()).toBeDisabled();
      reject(new ApiError(500, "Could not save."));
      expect(await screen.findByText("Could not save.")).toBeInTheDocument();
      expect(sel()).toHaveValue("none");
      expect(sel()).toBeEnabled();
    });
  });
});

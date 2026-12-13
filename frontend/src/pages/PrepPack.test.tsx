import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../api";
import type { PrepPack, Step, Task } from "../api";
import App from "../App";
import { makeStep, makeTask, mocked, renderApp } from "../testUtils";

const pack = (extra: Partial<PrepPack> = {}): PrepPack => ({
  have_ready: ["Your card number", "A pen"],
  opening_line: "Hello, I would like to book a visit.",
  qa: [
    { they_ask: "What is your name?", you_say: "My name is [your name]." },
    { they_ask: "Which day?", you_say: "Next Tuesday, please." },
  ],
  backup_phrases: ["Could you repeat that, please?", "Can you spell that?"],
  no_call_option: "You may book on the website.",
  glossary: [{ term: "repeat", note_en: "say it again", note_zh: "重复" }],
  communication_type: "phone_call",
  created_at: "2030-01-01T00:00:00Z",
  updated_at: "2030-01-01T00:00:00Z",
  ...extra,
});

const callTask = (type: Step["communication_type"] = "phone_call", kind: Task["kind"] = "general") =>
  makeTask(1, "Book a sample visit", {
    kind,
    steps: [makeStep(5, "Call the sample office", { communication_type: type })],
  });

const ROUTE = "/tasks/1/steps/5/prep";

function open(existing: PrepPack | null, task: Task = callTask()) {
  mocked.getTask.mockResolvedValue(task);
  mocked.getPrepPack.mockResolvedValue(existing);
  renderApp(ROUTE);
}

describe("prep pack page", () => {
  it("shows an existing pack without generating", async () => {
    open(pack());
    expect(await screen.findByText("Hello, I would like to book a visit.")).toBeInTheDocument();
    expect(mocked.generatePrepPack).not.toHaveBeenCalled();
    expect(screen.getByRole("heading", { name: "Prep pack · Book a sample visit" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "← Back to task" })).toHaveAttribute("href", "/tasks/1");
  });

  it("auto-generates once, even when the effect runs twice", async () => {
    mocked.getTask.mockResolvedValue(callTask());
    mocked.getPrepPack.mockResolvedValue(null);
    let finish: (p: PrepPack) => void = () => {};
    mocked.generatePrepPack.mockReturnValue(new Promise<PrepPack>((r) => (finish = r)));
    mocked.getHealth.mockResolvedValue({ status: "ok", database: "ok", version: "0" });
    mocked.listMessages.mockResolvedValue([]);
    render(
      <StrictMode>
        <MemoryRouter initialEntries={[ROUTE]}>
          <App />
        </MemoryRouter>
      </StrictMode>,
    );
    expect(await screen.findByText("Preparing your call… (about 10 seconds)")).toBeInTheDocument();
    finish(pack());
    expect(await screen.findByText("Hello, I would like to book a visit.")).toBeInTheDocument();
    expect(mocked.generatePrepPack).toHaveBeenCalledTimes(1);
    expect(mocked.generatePrepPack).toHaveBeenCalledWith(1, 5);
  });

  it("renders sections in order and hides empty ones", async () => {
    open(pack());
    await screen.findByText("Opening line");
    const heads = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(heads).toEqual(["Opening line", "They may ask → You say", "If you get lost", "No call needed?", "Have ready", "Adjust the script"]);
  });

  it("hides Have ready and No call needed when empty", async () => {
    open(pack({ have_ready: [], no_call_option: null }));
    await screen.findByText("Opening line");
    expect(screen.queryByText("Have ready")).not.toBeInTheDocument();
    expect(screen.queryByText("No call needed?")).not.toBeInTheDocument();
  });

  it("checking everything shows the ready message", async () => {
    open(pack());
    const boxes = await screen.findAllByRole("checkbox");
    await userEvent.click(boxes[0]);
    expect(screen.queryByText("All ready. You can call now.")).not.toBeInTheDocument();
    await userEvent.click(boxes[1]);
    expect(screen.getByText("All ready. You can call now.")).toBeInTheDocument();
  });

  it("tapping a glossary term shows its note; placeholders are highlighted", async () => {
    open(pack());
    expect(await screen.findByText("Tap a dashed word to see what it means.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "repeat" }));
    expect(screen.getByText("repeat = say it again (重复)")).toBeInTheDocument();
    expect(screen.getByText("[your name]").tagName).toBe("MARK");
    expect(screen.getByText("[your name]")).toHaveClass("placeholder");
  });

  it("hides the tip area when the glossary is empty", async () => {
    open(pack({ glossary: [] }));
    await screen.findByText("Opening line");
    expect(screen.queryByText("Tap a dashed word to see what it means.")).not.toBeInTheDocument();
  });

  it("conversation mode toggles and hides two sections", async () => {
    open(pack());
    const toggle = await screen.findByRole("button", { name: "Conversation mode" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByText("Have ready")).not.toBeInTheDocument();
    expect(screen.queryByText("No call needed?")).not.toBeInTheDocument();
    expect(screen.getByText("Opening line")).toBeInTheDocument();
  });

  it("conversation mode hides feedback and Regenerate", async () => {
    open(pack());
    const toggle = await screen.findByRole("button", { name: "Conversation mode" });
    expect(screen.getByLabelText("What should change? (optional)")).toBeInTheDocument();
    await userEvent.click(toggle);
    expect(screen.queryByLabelText("What should change? (optional)")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Regenerate" })).not.toBeInTheDocument();
    await userEvent.click(toggle);
    expect(screen.getByLabelText("What should change? (optional)")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Regenerate" })).toBeInTheDocument();
  });

  it("conversation mode keeps the feedback draft and checklist, and can be exited", async () => {
    open(pack());
    const boxes = await screen.findAllByRole("checkbox");
    await userEvent.click(boxes[0]);
    await userEvent.type(screen.getByLabelText("What should change? (optional)"), "shorter");
    await userEvent.click(screen.getByRole("button", { name: "Conversation mode" }));
    expect(screen.getByRole("button", { name: "Exit Conversation mode" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "repeat" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Exit Conversation mode" }));
    expect(screen.getByLabelText("What should change? (optional)")).toHaveValue("shorter");
    expect(screen.getAllByRole("checkbox")[0]).toBeChecked();
    expect(screen.getAllByRole("checkbox")[1]).not.toBeChecked();
  });

  it("keeps spaces and punctuation around inline glossary terms", async () => {
    open(pack({ backup_phrases: ["Could you repeat that, please?"] }));
    const term = await screen.findByRole("button", { name: "repeat" });
    expect(term.parentElement?.textContent).toBe("Could you repeat that, please?");
    expect(term.previousSibling?.textContent).toBe("Could you ");
    expect(term.nextSibling?.textContent).toBe(" that, please?");
  });

  it("Regenerate replaces the pack", async () => {
    open(pack());
    mocked.generatePrepPack.mockResolvedValue(pack({ opening_line: "A new opening line." }));
    await userEvent.click(await screen.findByRole("button", { name: "Regenerate" }));
    expect(await screen.findByText("A new opening line.")).toBeInTheDocument();
  });

  it("Regenerate failure keeps the old pack", async () => {
    open(pack());
    mocked.generatePrepPack.mockRejectedValue(new ApiError(502, "AI prep pack failed"));
    await userEvent.click(await screen.findByRole("button", { name: "Regenerate" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not make a new prep pack. Your current one is kept.",
    );
    expect(screen.getByText("Hello, I would like to book a visit.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Regenerate" })).toBeEnabled();
  });

  it("sends feedback, clears it on success", async () => {
    open(pack());
    mocked.generatePrepPack.mockResolvedValue(pack({ opening_line: "A new opening line." }));
    const input = await screen.findByLabelText("What should change? (optional)");
    await userEvent.type(input, "  add a question about the price ");
    await userEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    expect(await screen.findByText("A new opening line.")).toBeInTheDocument();
    expect(mocked.generatePrepPack).toHaveBeenCalledWith(1, 5, { regenerate: true, feedback: "add a question about the price" });
    expect(input).toHaveValue("");
  });

  it("keeps feedback on failure", async () => {
    open(pack());
    mocked.generatePrepPack.mockRejectedValue(new ApiError(502, "x"));
    const input = await screen.findByLabelText("What should change? (optional)");
    await userEvent.type(input, "shorter");
    await userEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(input).toHaveValue("shorter");
  });

  it("empty feedback sends none", async () => {
    open(pack());
    mocked.generatePrepPack.mockResolvedValue(pack());
    await userEvent.click(await screen.findByRole("button", { name: "Regenerate" }));
    await screen.findByRole("button", { name: "Regenerate" });
    expect(mocked.generatePrepPack).toHaveBeenCalledWith(1, 5, { regenerate: true });
  });

  it("first generation failure offers Try again", async () => {
    mocked.getTask.mockResolvedValue(callTask());
    mocked.getPrepPack.mockResolvedValue(null);
    mocked.generatePrepPack.mockRejectedValueOnce(new ApiError(502, "x"));
    renderApp(ROUTE);
    expect(await screen.findByText("Could not prepare the call. Try again.")).toBeInTheDocument();
    mocked.generatePrepPack.mockResolvedValue(pack());
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Hello, I would like to book a visit.")).toBeInTheDocument();
  });

  it("works for an in-person step on a general task and hides No call needed", async () => {
    open(
      pack({ communication_type: "in_person", no_call_option: "Should never show." }),
      callTask("in_person"),
    );
    expect(await screen.findByText("Opening line")).toBeInTheDocument();
    expect(screen.queryByText("No call needed?")).not.toBeInTheDocument();
    expect(screen.getByText("In person: Call the sample office")).toBeInTheDocument();
    const boxes = screen.getAllByRole("checkbox");
    for (const b of boxes) await userEvent.click(b);
    expect(screen.getByText("All ready. You can start now.")).toBeInTheDocument();
  });

  it("uses in-person wording while generating", async () => {
    mocked.getTask.mockResolvedValue(callTask("in_person"));
    mocked.getPrepPack.mockResolvedValue(null);
    mocked.generatePrepPack.mockReturnValue(new Promise(() => {}));
    renderApp(ROUTE);
    expect(await screen.findByText("Preparing your conversation… (about 10 seconds)")).toBeInTheDocument();
  });

  it("does not generate for a none step", async () => {
    open(null, callTask("none", "call"));
    expect(await screen.findByText(/no longer the current step/)).toBeInTheDocument();
    expect(mocked.getPrepPack).not.toHaveBeenCalled();
    expect(mocked.generatePrepPack).not.toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "← Back to task" })).toHaveAttribute("href", "/tasks/1");
  });

  it("does not generate for a step that is not the current one", async () => {
    const t = makeTask(1, "Book a sample visit", {
      steps: [makeStep(4, "Find the number"), makeStep(5, "Call", { communication_type: "phone_call" })],
    });
    open(null, t);
    expect(await screen.findByText(/no longer the current step/)).toBeInTheDocument();
    expect(mocked.generatePrepPack).not.toHaveBeenCalled();
  });

  it("shows not found for an unknown step without generating", async () => {
    open(null, makeTask(1, "Book a sample visit", { steps: [makeStep(9, "Other")] }));
    expect(await screen.findByText("Step not found")).toBeInTheDocument();
    expect(mocked.generatePrepPack).not.toHaveBeenCalled();
  });

  it("does not generate when reading the pack fails with another error", async () => {
    mocked.getTask.mockResolvedValue(callTask());
    mocked.getPrepPack.mockRejectedValue(new ApiError(500, "Server broke"));
    renderApp(ROUTE);
    expect(await screen.findByRole("alert")).toHaveTextContent("Server broke");
    expect(mocked.generatePrepPack).not.toHaveBeenCalled();
  });

  it("a 409 on first open shows the ineligible message", async () => {
    mocked.getTask.mockResolvedValue(callTask());
    mocked.getPrepPack.mockResolvedValue(null);
    mocked.generatePrepPack.mockRejectedValue(new ApiError(409, "changed"));
    renderApp(ROUTE);
    expect(await screen.findByText(/no longer the current step/)).toBeInTheDocument();
    expect(screen.queryByText("Opening line")).not.toBeInTheDocument();
  });

  it("a 409 on Regenerate removes the stale pack", async () => {
    open(pack());
    mocked.generatePrepPack.mockRejectedValue(new ApiError(409, "changed"));
    await userEvent.click(await screen.findByRole("button", { name: "Regenerate" }));
    expect(await screen.findByText(/no longer the current step/)).toBeInTheDocument();
    expect(screen.queryByText("Hello, I would like to book a visit.")).not.toBeInTheDocument();
  });

  it("the explicit getPrepPack no-pack answer is what triggers generation", async () => {
    const real = await vi.importActual<typeof import("../api")>("../api");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => ({ detail: "Step not found" }),
    });
    vi.stubGlobal("fetch", fetchMock);
    await expect(real.getPrepPack(1, 5)).rejects.toBeInstanceOf(real.ApiError);
    fetchMock.mockResolvedValue({ ok: false, status: 404, json: async () => ({ detail: "No prep pack" }) });
    await expect(real.getPrepPack(1, 5)).resolves.toBeNull();
    vi.unstubAllGlobals();
  });

  it("ignores a late response after navigating to another step", async () => {
    const two = makeTask(1, "Book a sample visit", {
      steps: [
        makeStep(5, "Call the sample office", { communication_type: "phone_call" }),
        makeStep(6, "Call again", { communication_type: "phone_call", done: false }),
      ],
    });
    mocked.getTask.mockResolvedValue(two);
    mocked.getPrepPack.mockResolvedValue(null);
    let finishFirst: (p: PrepPack) => void = () => {};
    mocked.generatePrepPack.mockReturnValueOnce(new Promise<PrepPack>((r) => (finishFirst = r)));
    const { unmount } = renderApp(ROUTE);
    await screen.findByText("Preparing your call… (about 10 seconds)");
    unmount();
    finishFirst(pack({ opening_line: "Late opening line." }));
    mocked.generatePrepPack.mockResolvedValue(pack({ opening_line: "Fresh opening line." }));
    renderApp("/tasks/1/steps/5/prep");
    expect(await screen.findByText("Fresh opening line.")).toBeInTheDocument();
    expect(screen.queryByText("Late opening line.")).not.toBeInTheDocument();
  });

  it("old task-level prep URL goes back to the task without generating", async () => {
    mocked.getTask.mockResolvedValue(callTask());
    renderApp("/tasks/1/prep");
    expect(await screen.findByRole("heading", { name: "Book a sample visit" })).toBeInTheDocument();
    expect(mocked.generatePrepPack).not.toHaveBeenCalled();
    expect(mocked.getPrepPack).not.toHaveBeenCalled();
  });
});

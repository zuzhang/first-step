import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { ApiError } from "../api";
import type { PrepPack, Task } from "../api";
import App from "../App";
import { makeTask, mocked, renderApp } from "../testUtils";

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
  created_at: "2030-01-01T00:00:00Z",
  updated_at: "2030-01-01T00:00:00Z",
  ...extra,
});

const callTask = () => makeTask(1, "Book a sample visit", { kind: "call" });

function open(existing: PrepPack | null, task: Task = callTask()) {
  mocked.getTask.mockResolvedValue(task);
  mocked.getPrepPack.mockResolvedValue(existing);
  renderApp("/tasks/1/prep");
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
        <MemoryRouter initialEntries={["/tasks/1/prep"]}>
          <App />
        </MemoryRouter>
      </StrictMode>,
    );
    expect(await screen.findByText("Preparing your call… (about 10 seconds)")).toBeInTheDocument();
    finish(pack());
    expect(await screen.findByText("Hello, I would like to book a visit.")).toBeInTheDocument();
    expect(mocked.generatePrepPack).toHaveBeenCalledTimes(1);
  });

  it("renders sections in order and hides empty ones", async () => {
    open(pack());
    await screen.findByText("Opening line");
    const heads = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(heads).toEqual(["Have ready", "Opening line", "They may ask → You say", "If you get lost", "No call needed?"]);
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

  it("call mode toggles and hides two sections", async () => {
    open(pack());
    const toggle = await screen.findByRole("button", { name: "Call mode" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByText("Have ready")).not.toBeInTheDocument();
    expect(screen.queryByText("No call needed?")).not.toBeInTheDocument();
    expect(screen.getByText("Opening line")).toBeInTheDocument();
  });

  it("call mode hides feedback and Regenerate", async () => {
    open(pack());
    const toggle = await screen.findByRole("button", { name: "Call mode" });
    expect(screen.getByLabelText("What should change? (optional)")).toBeInTheDocument();
    await userEvent.click(toggle);
    expect(screen.queryByLabelText("What should change? (optional)")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Regenerate" })).not.toBeInTheDocument();
    await userEvent.click(toggle);
    expect(screen.getByLabelText("What should change? (optional)")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Regenerate" })).toBeInTheDocument();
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
    expect(mocked.generatePrepPack).toHaveBeenCalledWith(1, "add a question about the price");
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
    expect(mocked.generatePrepPack).toHaveBeenCalledWith(1);
  });

  it("first generation failure offers Try again", async () => {
    mocked.getTask.mockResolvedValue(callTask());
    mocked.getPrepPack.mockResolvedValue(null);
    mocked.generatePrepPack.mockRejectedValueOnce(new ApiError(502, "x"));
    renderApp("/tasks/1/prep");
    expect(await screen.findByText("Could not prepare the call. Try again.")).toBeInTheDocument();
    mocked.generatePrepPack.mockResolvedValue(pack());
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Hello, I would like to book a visit.")).toBeInTheDocument();
  });

  it("non-call tasks show a message and no generation", async () => {
    open(null, makeTask(1, "Plain task"));
    expect(await screen.findByText("Prep packs are for call tasks.")).toBeInTheDocument();
    expect(mocked.getPrepPack).not.toHaveBeenCalled();
    expect(mocked.generatePrepPack).not.toHaveBeenCalled();
    expect(within(document.body).getByRole("link", { name: "← Back to task" })).toBeInTheDocument();
  });
});

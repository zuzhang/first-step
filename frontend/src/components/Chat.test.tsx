import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ApiError } from "../api";
import type { Message } from "../api";
import { makeStep, makeTask, mocked, renderApp } from "../testUtils";

const msg = (id: number, role: Message["role"], content: string): Message => ({
  id,
  task_id: 1,
  role,
  content,
  created_at: "2030-01-01T00:00:00Z",
});

async function openChat(history: Message[] = []) {
  mocked.getTask.mockResolvedValue(makeTask(1, "Sort the sample drawer"));
  renderApp("/tasks/1");
  mocked.listMessages.mockResolvedValue(history);
  return screen.findByLabelText("Message");
}

describe("next step box", () => {
  it("shows the Next step label before the step text", async () => {
    mocked.getTask.mockResolvedValue(
      makeTask(1, "Sort the sample drawer", { status: "ready", steps: [makeStep(1, "Open the drawer")] }),
    );
    renderApp("/tasks/1");
    const text = await screen.findByText("Open the drawer", { selector: ".next-text" });
    const label = screen.getByText("Next step", { selector: ".label" });
    expect(label.compareDocumentPosition(text) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(label.parentElement?.firstElementChild).toBe(label);
  });
});

describe("chat", () => {
  it("shows the empty state", async () => {
    mocked.getTask.mockResolvedValue(makeTask(1, "Sort the sample drawer"));
    renderApp("/tasks/1");
    expect(
      await screen.findByText(
        "Ask anything about this task. I only see this task's chat and your About me.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Chat for this task" })).toBeInTheDocument();
  });

  it("renders history in order, user and assistant", async () => {
    mocked.getTask.mockResolvedValue(makeTask(1, "Sort the sample drawer"));
    renderApp("/tasks/1");
    mocked.listMessages.mockResolvedValue([
      msg(1, "user", "first question"),
      msg(2, "assistant", "first answer"),
      msg(3, "user", "second question"),
    ]);
    const first = await screen.findByText("first question");
    expect(first).toHaveClass("user");
    expect(screen.getByText("first answer")).toHaveClass("assistant");
    const all = Array.from(document.querySelectorAll(".msg")).map((m) => m.textContent);
    expect(all).toEqual(["first question", "first answer", "second question"]);
  });

  it("sends with the button: shows the user message, then the reply", async () => {
    const box = await openChat();
    let resolve!: (v: unknown) => void;
    mocked.sendMessage.mockReturnValue(new Promise((r) => (resolve = r)) as never);
    await userEvent.type(box, "I found the number");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(mocked.sendMessage).toHaveBeenCalledWith(1, "I found the number");
    expect(screen.getByText("I found the number")).toHaveClass("user");
    expect(screen.getByText("Thinking…")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(box).toHaveValue("");

    resolve({
      user_message: msg(10, "user", "I found the number"),
      assistant_message: msg(11, "assistant", "Great. Dial it next."),
    });
    expect(await screen.findByText("Great. Dial it next.")).toHaveClass("assistant");
    expect(screen.queryByText("Thinking…")).not.toBeInTheDocument();
    expect(screen.getAllByText("I found the number")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Send" })).toBeEnabled();
  });

  it("Enter sends, Shift+Enter adds a new line", async () => {
    const box = await openChat();
    mocked.sendMessage.mockResolvedValue({
      user_message: msg(10, "user", "line one\nline two"),
      assistant_message: msg(11, "assistant", "ok"),
    });
    await userEvent.type(box, "line one{Shift>}{Enter}{/Shift}line two");
    expect(mocked.sendMessage).not.toHaveBeenCalled();
    expect(box).toHaveValue("line one\nline two");
    await userEvent.type(box, "{Enter}");
    expect(mocked.sendMessage).toHaveBeenCalledTimes(1);
    expect(mocked.sendMessage).toHaveBeenCalledWith(1, "line one\nline two");
  });

  it("does not send an empty message", async () => {
    const box = await openChat();
    await userEvent.type(box, "   {Enter}");
    expect(mocked.sendMessage).not.toHaveBeenCalled();
  });

  it("shows a failure message and keeps the user message and the input usable", async () => {
    const box = await openChat();
    mocked.sendMessage.mockRejectedValue(new ApiError(502, "AI reply failed"));
    await userEvent.type(box, "help me start{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The assistant could not reply. Your message was saved.",
    );
    expect(screen.getByText("help me start")).toHaveClass("user");
    expect(box).toBeEnabled();
    expect(screen.getByRole("button", { name: "Send" })).toBeEnabled();

    mocked.sendMessage.mockResolvedValue({
      user_message: msg(12, "user", "again"),
      assistant_message: msg(13, "assistant", "back online"),
    });
    fireEvent.change(box, { target: { value: "again" } });
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("back online")).toBeInTheDocument();
    expect(screen.getByText("help me start")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("network error: removes the message, restores the input, says it was not sent", async () => {
    const box = await openChat();
    mocked.sendMessage.mockRejectedValue(new ApiError(0, "Network error"));
    await userEvent.type(box, "help me start{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not reach the app. Your message was not sent.",
    );
    expect(box).toHaveValue("help me start");
    expect(screen.queryByText("help me start", { selector: ".msg" })).not.toBeInTheDocument();
  });

  it("other HTTP error: shows a generic message and restores the input", async () => {
    const box = await openChat();
    mocked.sendMessage.mockRejectedValue(new ApiError(422, "Invalid"));
    await userEvent.type(box, "help me start{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not send the message.");
    expect(box).toHaveValue("help me start");
    expect(screen.queryByText("help me start", { selector: ".msg" })).not.toBeInTheDocument();
  });
});

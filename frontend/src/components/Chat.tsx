import { KeyboardEvent, useEffect, useRef, useState } from "react";
import * as api from "../api";
import type { Message } from "../api";

const REPLY_FAILED = "The assistant could not reply. Your message was saved.";
const NOT_SENT = "Could not reach the app. Your message was not sent.";
const REJECTED = "Could not send the message.";

export default function Chat({ taskId, reloadKey = 0 }: { taskId: number; reloadKey?: number }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const sendingRef = useRef(false);
  const tempId = useRef(0);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listMessages(taskId)
      .then((list) => !cancelled && setMessages(list))
      .catch((e) => !cancelled && setError(api.errorText(e)));
    return () => {
      cancelled = true;
    };
  }, [taskId, reloadKey]);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, sending]);

  async function send() {
    const content = draft.trim();
    if (!content || sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    setError("");
    setDraft("");
    // Shown right away; replaced by the saved copy when the server answers.
    const pending: Message = {
      id: --tempId.current,
      task_id: taskId,
      role: "user",
      content,
      created_at: "",
    };
    setMessages((prev) => [...prev, pending]);
    try {
      const { user_message, assistant_message } = await api.sendMessage(taskId, content);
      setMessages((prev) => [
        ...prev.filter((m) => m.id !== pending.id),
        user_message,
        assistant_message,
      ]);
    } catch (e) {
      const status = e instanceof api.ApiError ? e.status : 0;
      if (status === 502) {
        // The server saves the user's message before asking the AI, so keep it on screen.
        setError(REPLY_FAILED);
      } else {
        setMessages((prev) => prev.filter((m) => m.id !== pending.id));
        setDraft(content);
        setError(status === 0 ? NOT_SENT : REJECTED);
      }
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send();
    }
  }

  return (
    <aside className="chat" aria-label="Chat for this task">
      <div className="chat-header">
        <h2>Chat for this task</h2>
        <p>Only this task’s conversation.</p>
      </div>
      <div className="chat-messages" ref={listRef}>
        {messages.length === 0 && !sending && (
          <p className="muted">
            Ask anything about this task. I only see this task's chat and your About me.
          </p>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`msg ${m.role}`}>
            {m.content}
          </div>
        ))}
        {sending && <p className="muted">Thinking…</p>}
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="chat-input">
        <textarea
          aria-label="Message"
          placeholder="Tell me what happened, or ask for help…"
          rows={2}
          maxLength={4000}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
        />
        <button className="primary send-button" disabled={sending} onClick={() => void send()}>
          Send
        </button>
      </div>
    </aside>
  );
}

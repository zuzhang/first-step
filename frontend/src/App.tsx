import { useEffect, useState } from "react";

type Status = "checking" | "ok" | "unavailable";

export default function App() {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    let cancelled = false;
    fetch("/api/health")
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error("bad response"))))
      .then((d) => !cancelled && setStatus(d.status === "ok" ? "ok" : "unavailable"))
      .catch(() => !cancelled && setStatus("unavailable"));
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main>
      <h1>First Step</h1>
      <p>Backend: {status === "checking" ? "checking…" : status}</p>
    </main>
  );
}

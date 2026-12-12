import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";

const MAX = 4000;

export default function Profile() {
  const [text, setText] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    api
      .getProfile()
      .then((p) => !cancelled && setText(p.about_me))
      .catch((e) => !cancelled && setError(api.errorText(e)))
      .finally(() => !cancelled && setLoaded(true));
    return () => {
      cancelled = true;
    };
  }, []);

  const length = Array.from(text).length;
  const tooLong = length > MAX;

  async function save() {
    if (tooLong || saving) return;
    setSaving(true);
    setError("");
    try {
      const p = await api.saveProfile(text);
      setText(p.about_me);
      setSaved(true);
    } catch (e) {
      setError(api.errorText(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page">
      <Link to="/tasks">← All tasks</Link>
      <h1>About me</h1>
      <p className="muted">
        Shared with every task's chat. Add things like your English level or what usually stops
        you. Do not add passwords or account numbers.
      </p>
      <textarea
        className="profile-text"
        aria-label="About me"
        rows={10}
        disabled={!loaded}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setSaved(false);
        }}
      />
      <p className={tooLong ? "error" : "muted"}>
        {length} / {MAX}
        {tooLong && " — too long, please shorten it."}
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="row">
        <button className="primary" disabled={saving || tooLong || !loaded} onClick={save}>
          Save
        </button>
        {saved && <span role="status">Saved</span>}
      </div>
    </div>
  );
}

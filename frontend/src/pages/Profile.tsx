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
      <header className="page-header">
        <div>
          <p className="eyebrow">Settings / Profile</p>
          <h1>About me</h1>
          <p className="muted">Give the assistant context without repeating it in every task.</p>
        </div>
      </header>

      <div className="profile-layout">
        <section className="profile-editor">
          <label className="eyebrow" htmlFor="about-me-editor" style={{ display: "block" }}>
            About me
          </label>
          <textarea
            id="about-me-editor"
            aria-label="About me"
            rows={10}
            disabled={!loaded}
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setSaved(false);
            }}
          />
          <div className="row">
            <button className="primary" disabled={saving || tooLong || !loaded} onClick={save}>
              Save
            </button>
            <span className={tooLong ? "error" : "muted"}>
              {length} / {MAX}
              {tooLong && " — too long, please shorten it."}
            </span>
          </div>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {saved && <span role="status" className="muted">Saved</span>}
        </section>

        <aside className="profile-panel">
          <h2>What to include</h2>
          <ul>
            <li>Your preferred level of English</li>
            <li>What usually makes it hard to start</li>
            <li>How detailed you want the next step to be</li>
          </ul>
          <p className="profile-hint" style={{ marginTop: 12 }}>
            Shared with every task's chat. Add things like your English level or what usually stops
            you. Do not add passwords or account numbers.
          </p>
        </aside>
      </div>
    </div>
  );
}

# First Step — MVP UI Design

Reference for the MVP screens. All UI text is in English. All example data below is made up.

## Principles
- Show one small next step, not the whole task.
- Adding a task needs only a title. Everything else can be filled in later (often by AI).
- Fewer decisions = fewer excuses. Defaults over settings.
- Works in light and dark mode; layout stacks vertically on narrow windows.

## 1. Task list + quick add
- Header: "First Step", date, count of open tasks.
- Quick add: one text input ("What have you been putting off?") + Add button. Enter submits. Title only.
- Tasks grouped by status, in this order, each group collapsible with a count:
  1. Ready to start  2. In progress  3. Not started  4. Waiting on others
- Each card: icon by kind, title, "Next: <next step text>" (or "No first step yet"), chips (~N min, Call, Prep pack ready, Monthly, Due <date>, Follow up <date>).
- One primary button per card, depends on status:
  - Not started → "Get first step"
  - Ready to start → "Start"
  - In progress → "Done"
  - Waiting on others → "Update"
- Clicking a card opens the task detail.

## 2. Task detail + chat
- Two columns (stack on narrow screens). Header: back link, title, status chip, kind chip, total estimate.
- Left column:
  - Next step box: step text, "~N min" + one reassuring line (e.g., "Just find it. You don't have to call yet."). Buttons:
    - Done: completes the step, shows the next one; status becomes In progress.
    - Make it smaller: inserts a smaller step before the current one.
    - Not now: asks when (Lunch / Tonight / Tomorrow) and follows up once.
  - Call prep pack entry (call tasks only): "Open prep pack".
  - Steps list: done steps struck through, current step marked "← now".
  - Status dropdown: Not started / Ready to start / In progress / Waiting on others / Done.
- Right column: chat for this task only. Input placeholder "Tell me what happened, or ask for help…". Reporting a result (e.g., "Booked for Tuesday 3 pm") updates the task and next step.

## 3. Call prep pack
- Header "Prep pack · <task>" + "Call mode" toggle.
- Sections, in call order:
  1. Have ready: checklist (e.g., insurance card, date of birth, 2–3 times that work). When all checked: "All ready. You can call now."
  2. Opening line.
  3. They may ask → You say (question in muted text, answer in larger text).
  4. If you get lost: backup phrases ("Sorry, could you say that again slowly?", "Could you spell that, please?", "Can I confirm: …?").
  5. No call needed?: suggest online booking or email if available.
- English only. Hard words are tappable (dashed underline); tap shows a note in simple English + Chinese, e.g. "confirm = check it is correct (确认)".
- Personal details use placeholders like [insurance name] until filled from the shared profile.
- Call mode: hides checklist and alternatives, shows only what to say, larger font.

## 4. Today's plan
- Generated automatically every morning. "Re-plan" button regenerates.
- Header: "Today's plan", date, "X of Y done".
- Grouped by user-defined time slots (e.g., Lunch 12:30–13:00, Evening 19:30–21:00, Weekend morning).
- Each slot: name, time range, capacity bar "used / available min"; over capacity turns orange with "too much".
- Items show the next step (not the whole task), ~minutes, and a short reason (e.g., "Due Dec 15", "Small start is fine"). Buttons: Done, Move.
- Move: goes to the next slot today; call tasks skip slots outside office hours; if no slot fits, it returns to the task list.
- Call tasks are only planned in slots during typical office hours.

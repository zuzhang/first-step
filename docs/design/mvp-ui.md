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
- Each card: icon by kind, title, "Next: <next step text>" (or "No first step yet"), chips (~N min, Call, Monthly, Due <date>, Follow up <date>).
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
  - Prep pack entry: "Open Prep Pack", shown only when the current (first unfinished) step's communication type is Phone Call or In Person, whatever the task kind. Opens `/tasks/:taskId/steps/:stepId/prep`.
  - Steps list: done steps struck through, current step marked "← now".
  - Status dropdown: Not started / Ready to start / In progress / Waiting on others / Done.
- Right column: chat for this task only. Input placeholder "Tell me what happened, or ask for help…". Reporting a result (e.g., "Booked for Tuesday 3 pm") updates the task and next step.

## 3. Prep pack (per step)
- One saved pack per step, only for steps whose communication type is Phone Call or In Person and that are the task's current step. Changing the step's communication type deletes its pack; switching back does not restore it.
- Opening the page reads the saved pack first; it generates one automatically only when none exists. Regenerate (with optional "What should change?" feedback) replaces it; if that fails, the current pack is kept. If the step stops being the current communication step, the page shows a short message and a link back to the task instead of a pack.
- Header "Prep pack · <task>", the step text with its channel, and a "Conversation mode" toggle.
- Sections, in conversation order:
  1. Have ready: checklist (e.g., a card, a document, 2–3 times that work). When all checked: "All ready. You can call now." (phone) or "All ready. You can start now." (in person).
  2. Opening line (phone: suits a call; in person: how to approach the person and explain the purpose).
  3. They may ask → You say (question in muted text, answer in larger text); the last item confirms the outcome.
  4. If you get lost: backup phrases ("Sorry, could you say that again slowly?", "Could you spell that, please?", "Can I confirm: …?").
  5. No call needed?: phone packs only; suggests online booking or email if available.
- English only. Hard words are tappable (dashed underline); tap shows a note in simple English + Chinese, e.g. "confirm = check it is correct (确认)".
- Personal details use placeholders like [insurance name] until filled from the shared profile.
- Conversation mode (both channels): hides the checklist, alternatives, feedback and Regenerate; shows only what to say, larger font.

## 4. Today's plan
- Generated automatically every morning. "Re-plan" button regenerates.
- Header: "Today's plan", date, "X of Y done".
- Grouped by user-defined time slots (e.g., Lunch 12:30–13:00, Evening 19:30–21:00, Weekend morning).
- Each slot: name, time range, capacity bar "used / available min"; over capacity turns orange with "too much".
- Items show the next step (not the whole task), ~minutes, and a short reason (e.g., "Due Dec 15", "Small start is fine"). Buttons: Done, Move.
- Move: goes to the next slot today; steps whose communication type is Phone Call skip slots that are not Calls OK; if no slot fits, it goes to Not Today.
- Only Phone Call steps need a Calls OK slot (task kind is not used). In Person and None steps can go in any slot.
- An item whose step is Phone Call but whose slot is not Calls OK shows "Needs a call-friendly slot". It is informational: the plan is not changed and Done and Move stay available.

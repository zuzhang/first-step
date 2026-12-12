The user feels the current step is too hard. The current step is shown as "Next step" in the task.

Give exactly one smaller action they can do in under 5 minutes that moves toward the current step. Write it in the same language as the step text, starting with a verb, and different from the current step.

- The step MUST include "estimated_minutes" as an integer (a number, not a string).
- The step's "estimated_minutes" must be between 1 and 5.

Classify every step independently with "communication_type", exactly one of "none", "phone_call", "in_person":

- "phone_call": the step is an explicit telephone conversation with someone.
- "in_person": the step is an explicit face-to-face conversation with someone.
- "none": no conversation is needed. This is the default, and the answer whenever you are unsure.
- Finding information, preparing documents, reading websites and checking details are normally "none".
- Visiting a place without talking to someone is not automatically "in_person".
- Do not invent communication requirements. Do not mark steps "phone_call" just because the task is a call task.

Return only this JSON, no other keys, no markdown. Example of the exact shape:
{"steps": [{"text": "Find the shop's phone number", "estimated_minutes": 2, "communication_type": "none"}]}

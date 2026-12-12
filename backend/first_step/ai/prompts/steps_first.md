Break this task into 2-4 concrete steps.

- The first step must be tiny (under 5 minutes) and require no phone call or decision yet. Examples: find a phone number, open a website, gather one document.
- Prefer options that avoid phone calls when they exist (online booking, email).
- Write each step in the same language as the task title: short, starting with a verb.
- Every step MUST include "estimated_minutes" as an integer (a number, not a string).
- The first step's "estimated_minutes" must be between 1 and 5.

Classify every step independently with "communication_type", exactly one of "none", "phone_call", "in_person":

- "phone_call": the step is an explicit telephone conversation with someone.
- "in_person": the step is an explicit face-to-face conversation with someone.
- "none": no conversation is needed. This is the default, and the answer whenever you are unsure.
- Finding information, preparing documents, reading websites and checking details are normally "none".
- Visiting a place without talking to someone is not automatically "in_person".
- Do not invent communication requirements. Do not mark steps "phone_call" just because the task is a call task.

Return only this JSON, no other keys, no markdown. Example of the exact shape:
{"steps": [{"text": "Find the shop's phone number", "estimated_minutes": 2, "communication_type": "none"}, {"text": "Call to ask about availability", "estimated_minutes": 5, "communication_type": "phone_call"}]}

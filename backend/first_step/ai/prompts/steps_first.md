Break this task into 2-4 concrete steps.

- The first step must be tiny (under 5 minutes) and require no phone call or decision yet. Examples: find a phone number, open a website, gather one document.
- Prefer options that avoid phone calls when they exist (online booking, email).
- Write each step in the same language as the task title: short, starting with a verb.
- Every step MUST include "estimated_minutes" as an integer (a number, not a string).
- The first step's "estimated_minutes" must be between 1 and 5.

Return only this JSON, no other keys, no markdown. Example of the exact shape:
{"steps": [{"text": "Find the shop's phone number", "estimated_minutes": 2}, {"text": "Check online booking", "estimated_minutes": 5}]}

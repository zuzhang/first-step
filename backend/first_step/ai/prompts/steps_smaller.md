The user feels the current step is too hard. The current step is shown as "Next step" in the task.

Give exactly one smaller action they can do in under 5 minutes that moves toward the current step. Write it in the same language as the step text, starting with a verb, and different from the current step.

- The step MUST include "estimated_minutes" as an integer (a number, not a string).
- The step's "estimated_minutes" must be between 1 and 5.

Return only this JSON, no other keys, no markdown. Example of the exact shape:
{"steps": [{"text": "Find the shop's phone number", "estimated_minutes": 2}]}

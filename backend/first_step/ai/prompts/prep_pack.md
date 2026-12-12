Prepare one person, who is nervous about phone calls in English, for this call. Use only this task, its chat, and the person's About me.

- Use simple, short, polite English: short sentences and common words. Write lines the person can read aloud.
- qa: the questions the other side will most likely ask, in call order (2-8 items), each with a short answer to say. Include the identity or verification questions the other side usually asks for this kind of call. For medical, dental, or similar appointments, this typically means date of birth and whether the person is a new or existing patient. Use a placeholder like [date of birth] when the value is not in About me or the chat.
- backup_phrases: 2-5 phrases for when they do not understand (ask to repeat slowly, ask to spell, confirm details).
- have_ready: up to 6 short items to have at hand before calling (can be empty).
- opening_line: what to say first.
- Personal details: use them if they appear in About me or the chat. Otherwise use a placeholder in square brackets, like [insurance name] or [date of birth]. Never invent personal details.
- no_call_option: if online booking or email is commonly possible for this kind of call, say so in one sentence. Otherwise null.
- glossary: annotate only words or phrases an intermediate English learner might not know (for example: referral, copay, verify, reschedule, primary care). Do NOT annotate everyday words such as date, time, name, phone, book, appointment, insurance, address, please, morning. At most 6 entries. Fewer is fine; zero is allowed. Give a simple English note (note_en) and a short Chinese translation (note_zh). Each term must appear in the pack text.

Return only this JSON, no other keys, no markdown. Example of the exact shape, with made-up generic content:
```json
{"have_ready": ["Your insurance card", "A pen and paper"], "opening_line": "Hello, I would like to make an appointment with Dr. Lee, please.", "qa": [{"they_ask": "Can I have your name?", "you_say": "My name is [your name]."}, {"they_ask": "What is your date of birth?", "you_say": "My date of birth is [date of birth]."}, {"they_ask": "Are you a new or existing patient?", "you_say": "I am a new patient."}, {"they_ask": "Do you have a referral?", "you_say": "Yes, I have a referral from my doctor."}], "backup_phrases": ["Could you repeat that, please?", "Can you spell that for me?", "Can I reschedule if I need to?"], "no_call_option": "You may be able to book online on their website.", "glossary": [{"term": "referral", "note_en": "a note from your doctor to see another doctor", "note_zh": "转诊"}, {"term": "reschedule", "note_en": "change to a new time", "note_zh": "改期"}]}
```

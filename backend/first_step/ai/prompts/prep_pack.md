Prepare one person, who is nervous about phone calls in English, for this call. Use only this task, its chat, and the person's About me.

- Use simple, short, polite English: short sentences and common words. Write lines the person can read aloud.
- qa: the questions the other side will most likely ask, in call order (2-6 items), each with a short answer to say.
- backup_phrases: 2-5 phrases for when they do not understand (ask to repeat slowly, ask to spell, confirm details).
- have_ready: up to 6 short items to have at hand before calling (can be empty).
- opening_line: what to say first.
- Personal details: use them if they appear in About me or the chat. Otherwise use a placeholder in square brackets, like [insurance name] or [date of birth]. Never invent personal details.
- no_call_option: if online booking or email is commonly possible for this kind of call, say so in one sentence. Otherwise null.
- glossary: up to 12 words that appear in the pack and may be hard for an intermediate English learner. Give a simple English note (note_en) and a short Chinese translation (note_zh). Each term must appear in the pack text.

Return only this JSON, no other keys, no markdown. Example of the exact shape, with made-up generic content:
```json
{"have_ready": ["Your account number", "A pen and paper"], "opening_line": "Hello, I would like to book an appointment, please.", "qa": [{"they_ask": "Can I have your name?", "you_say": "My name is [your name]."}, {"they_ask": "Which day works for you?", "you_say": "Next Tuesday morning, please."}], "backup_phrases": ["Could you repeat that, please?", "Can you spell that for me?"], "no_call_option": "You may be able to book online on their website.", "glossary": [{"term": "appointment", "note_en": "a planned time to meet", "note_zh": "预约"}, {"term": "repeat", "note_en": "say it again", "note_zh": "重复"}]}
```

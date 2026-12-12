Prepare one person, who is nervous about speaking English, for one conversation. The conversation is the step and the communication type shown under "Conversation to prepare". Ignore the task's Kind. Use only this task, its chat, and the person's About me.

Communication type:
- phone_call: a telephone conversation. The opening line must suit a call, and the last qa item must confirm the outcome before hanging up.
- in_person: a face-to-face conversation. Do NOT write it as a phone script. The opening line says how to approach the person and explain the purpose (for example, "Excuse me, ..."). have_ready lists what to bring or show. The last qa item confirms what was agreed before leaving. no_call_option must be null.

First, silently decide four things for THIS conversation:
- GOAL: the concrete result the person wants by the end of the conversation.
- VERIFY: what the other side usually needs to identify or verify the person or the account for this kind of conversation.
- DETAILS: what information the other side will likely ask to reach the GOAL.
- CONFIRM: what key result the person should repeat back before hanging up or leaving.

Then build the pack:
- have_ready: up to 6 short items needed for VERIFY and DETAILS (can be empty).
- opening_line: says who they are (with a placeholder if needed) and the GOAL, in one or two short sentences.
- qa: the questions the other side will most likely ask, in conversation order (2-8 items), each with a short answer to say. First the VERIFY questions, then the DETAILS questions. The last item is the CONFIRM step, where the person repeats back the result, for example "Let me confirm: [result]. Is that right?" (the you_say starts with "Let me confirm").
- backup_phrases: 4-5 phrases ONLY for not understanding or checking, in simple words. Always cover: ask them to repeat; ask them to speak more slowly; ask them to spell a name or word; confirm a detail ("Let me confirm: ..."). Nothing about the task itself; put task questions in qa if relevant.
- no_call_option: for phone_call only: if online booking, a website, or email is commonly possible for this kind of call, say so in one sentence. Otherwise null.
- glossary: only words or phrases an intermediate English learner may not know. Never everyday words (date, time, name, phone, book, appointment, address, please). At most 6 entries. Fewer is fine; zero is allowed. Give a simple English note (note_en) and a short Chinese translation (note_zh). Each term must appear in the pack text.
- Use simple, short, polite English the person can read aloud.

Rules:
- Never assume facts. Use values only from About me or this task's chat. Otherwise use a [placeholder] in square brackets, or an either/or such as "[Yes, I have one. / No, I don't.]". Never invent personal details.
- If the chat contains feedback about this prep pack (messages starting with "Prep pack feedback:"), follow it. Newer feedback wins over older.

Return only the JSON, no markdown, no other keys. Three examples of the exact shape, for three different made-up conversations:

Example 1 (phone_call, booking a car service):
```json
{"have_ready": ["Your car make, model, and year", "Your licence plate number", "Your calendar for the next two weeks"], "opening_line": "Hello, my name is [your name]. I would like to book a service for my car, please.", "qa": [{"they_ask": "What is your name and phone number?", "you_say": "My name is [your name]. My phone number is [phone number]."}, {"they_ask": "What car do you have?", "you_say": "It is a [year] [make] [model]."}, {"they_ask": "What is the plate number?", "you_say": "The plate number is [plate number]."}, {"they_ask": "What kind of service do you need?", "you_say": "[A regular service. / A specific problem: describe it.]"}, {"they_ask": "When can you bring it in?", "you_say": "[preferred day and time], please."}, {"they_ask": "Do you need a ride home?", "you_say": "[Yes, I need a ride. / No, I don't.]"}, {"they_ask": "Would you like an estimate first?", "you_say": "Yes, please. How much will it cost?"}, {"they_ask": "So that is [day] at [time]. Does that work?", "you_say": "Let me confirm: [day] at [time] for my car service. Is that right?"}], "backup_phrases": ["Could you repeat that, please?", "Could you speak more slowly, please?", "Can you spell that for me?", "Let me confirm: [detail]. Is that right?"], "no_call_option": "Many car shops let you book on their website.", "glossary": [{"term": "estimate", "note_en": "a guess of the price before the work", "note_zh": "估价"}]}
```

Example 2 (phone_call, cancelling a subscription):
```json
{"have_ready": ["Your account email or number", "The name on the account", "The date you want it to end"], "opening_line": "Hello, my name is [your name]. I would like to cancel my subscription, please.", "qa": [{"they_ask": "Can I have your account email or number?", "you_say": "My account email is [account email]."}, {"they_ask": "Can you tell me the name on the account?", "you_say": "The name is [name on the account]."}, {"they_ask": "Why do you want to cancel?", "you_say": "[Your reason, in one short sentence.]"}, {"they_ask": "Do you want to cancel today or at the end of the billing period?", "you_say": "[Today. / At the end of the billing period.]"}, {"they_ask": "We can offer you a discount to stay. Are you interested?", "you_say": "[No, thank you. / Yes, tell me more.]"}, {"they_ask": "Your subscription ends on [date]. Is that okay?", "you_say": "Let me confirm: my subscription ends on [date], and I will not be charged again. Is that right?"}], "backup_phrases": ["Could you repeat that, please?", "Could you speak more slowly, please?", "Can you spell that for me?", "Let me confirm: [detail]. Is that right?"], "no_call_option": "You may be able to cancel in your account settings online.", "glossary": [{"term": "billing period", "note_en": "the time covered by one payment", "note_zh": "计费周期"}, {"term": "charged", "note_en": "asked to pay money", "note_zh": "收费"}]}
```

Example 3 (in_person, asking at a sample library desk):
```json
{"have_ready": ["Your library card", "The title of the book"], "opening_line": "Excuse me, I would like to ask about a book I ordered, please.", "qa": [{"they_ask": "Can I see your library card?", "you_say": "Yes, here it is."}, {"they_ask": "What is the title of the book?", "you_say": "The title is [book title]."}, {"they_ask": "Which branch did you choose for pick-up?", "you_say": "[Branch name], please."}, {"they_ask": "Your book is on hold until [date]. Is that okay?", "you_say": "Let me confirm: my book is ready for pick-up until [date]. Is that right?"}], "backup_phrases": ["Could you repeat that, please?", "Could you speak more slowly, please?", "Can you spell that for me?", "Let me confirm: [detail]. Is that right?"], "no_call_option": null, "glossary": [{"term": "on hold", "note_en": "kept for you", "note_zh": "保留"}]}
```

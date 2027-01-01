# ALFRED app for Claude

A phone-friendly ALFRED that runs as a private artifact inside Claude. Claude is its model, so this version works only inside Claude. The Python version in `../alfred` is separate and unchanged.

- `index.html`: the page
- `logic.js`: prompts and the approval filter
- `logic.test.js`: tests, run with `node --test web/logic.test.js`

## Voice

- **Spoken answers**: Claude's natural voices when available, otherwise a British voice from the device. Choose one in the Memory tab or say "change your voice".
- **Hey Alfred**: tap the button once, then speak. It needs a browser that allows speech recognition, with the page open. It does not work inside the Claude phone app, which blocks the microphone.
- **Spoken commands**: yes, no, read my plans, add a task, mark a task as done, show my plans or memory, I live in TOWN, repeat that, change your voice, help, stop listening. Deleting still needs taps.
- **Weather**: ALFRED asks for your home town once, remembers it and uses it for local questions.
- **Privacy**: while listening, the browser may send audio to its maker (such as Google or Apple) to turn it into text.

Tests use simulated voices, microphones and answers. Voice quality depends on the device.

## Safety design

- The model can only *propose* a memory or a plan. The code saves it after the user taps **Yes**, or says "yes" while ALFRED is waiting for that answer. Other action types are dropped.
- There is no code that can send messages, spend money or reach a network device.
- Deleting needs a second tap.
- Web questions send only the question, plus saved news interests for news, the home town for local questions, and the previous question for a short follow-up. They do not send the chat or other memories, and web answers cannot propose actions.
- Chats, plans and memories live in the artifact's per-user private storage, never in this repository.

## Publishing

Publish `index.html` and `logic.js` together as a Claude artifact that declares `db`, `user`, `sample` (with `webSearch`) and `ui`, `tts`, `dictation` and `speech`.

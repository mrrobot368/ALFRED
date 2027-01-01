# ALFRED app for Claude

A phone-friendly ALFRED that runs as a private artifact inside Claude. Claude is its model, so this version works only inside Claude. The Python version in `../alfred` is separate and unchanged.

- `index.html`: the page
- `logic.js`: prompts and the approval filter
- `logic.test.js`: tests, run with `node --test web/logic.test.js`

## Safety design

- The model can only *propose* a memory or a plan. The code saves it after the user taps **Yes**. Other action types are dropped.
- There is no code that can send messages, spend money or reach a network device.
- Deleting needs a second tap.
- Web questions send only the question, plus saved news interests for news. They do not send the chat or other memories, and web answers cannot propose actions.
- Chats, plans and memories live in the artifact's per-user private storage, never in this repository.

## Publishing

Publish `index.html` and `logic.js` together as a Claude artifact that declares `db`, `user`, `sample` (with `webSearch`) and `ui`.

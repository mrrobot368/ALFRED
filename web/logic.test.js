const test = require("node:test");
const assert = require("node:assert");
const A = require("./logic.js");

test("proposals wait for approval", () => {
  const r = A.parse(`Very good, sir.\n${A.MARK}[{"type":"plan","title":"Leg day","steps":["Squat","Rest"]}]`);
  assert.equal(r.text, "Very good, sir.");
  assert.deepEqual(r.proposals, [{ type: "plan", title: "Leg day", steps: ["Squat", "Rest"], state: "waiting" }]);
});
test("unknown actions and forged states are dropped", () => {
  const r = A.parse(`${A.MARK}[{"type":"send_email"},{"type":"delete"},{"type":"constructor"},null,{"type":"remember","text":"Likes judo","state":"yes"}]`);
  assert.deepEqual(r.proposals, [{ type: "remember", text: "Likes judo", interest: false, state: "waiting" }]);
});
test("web answers can never propose", () => {
  assert.deepEqual(A.parse(`Hi${A.MARK}[{"type":"remember","text":"x"}]`, false), { text: "Hi", proposals: [] });
});
test("broken proposals keep the answer", () => {
  assert.deepEqual(A.parse(`Hi ${A.MARK}[{oops`), { text: "Hi", proposals: [] });
});
test("marker never flashes while streaming", () => {
  assert.equal(A.visible("Hello <<PROP"), "Hello ");
  assert.equal(A.visible("2 > 1"), "2 > 1");
});
test("web prompt keeps private memories out", () => {
  const memories = [{ text: "SECRET-FACT" }, { text: "cybersecurity", interest: true }];
  const news = A.webPrompt({ question: "news for me", memories, now: "now" });
  assert.ok(!news.includes("SECRET-FACT") && news.includes("cybersecurity"));
  assert.ok(!A.webPrompt({ question: "weather in Leeds", memories, now: "now" }).includes("cybersecurity"));
});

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
test("the voice reads plain words and asks for a tap", () => {
  const lines = A.speakable("# Plan\n- **Walk** to [the park](https://x.example)\n\n1. Eat", [{ state: "waiting" }]);
  assert.deepEqual(lines, ["Plan", "Walk to the park", "1. Eat", "Shall I save this? Please tap yes or no."]);
  assert.ok(A.speakable("word ".repeat(900)).every((l) => l.length <= 1500));
});
test("British male voices come first", () => {
  const v = (name, lang) => ({ name, lang, voiceURI: name });
  const list = A.britishVoices([v("Samantha", "en-US"), v("Google UK English Female", "en-GB"), v("Daniel", "en-GB")]);
  assert.deepEqual(list.map((x) => x.name), ["Daniel", "Google UK English Female"]);
  assert.ok(!A.isMaleBritish(list[1]) && !A.isMaleBritish(undefined));
});
test("ALFRED hears his name and the question after it", () => {
  assert.deepEqual(A.called("Hey Alfred, plan my day"), { question: "plan my day" });
  assert.deepEqual(A.called("hey alfred"), { question: "" });
  assert.equal(A.called("plan my day"), null);
});
test("spoken commands need the whole phrase, and yes needs a question", () => {
  assert.deepEqual(A.command("Yes, please.", true), { do: "yes" });
  assert.equal(A.command("Yes", false), null);
  assert.equal(A.command("yes but change step two", true), null);
  assert.equal(A.command("stop my knee from hurting"), null);
  assert.deepEqual(A.command("Change your voice"), { do: "voice" });
  assert.deepEqual(A.command("Add a task to buy rice"), { do: "add", title: "buy rice" });
  assert.deepEqual(A.command("mark buy rice as done"), { do: "done", title: "buy rice" });
  assert.deepEqual(A.command("show my plans"), { do: "show", tab: "plans" });
});
test("local questions use the home town, and only that", () => {
  assert.ok(A.needsHome("Hey how is the weather") && A.needsHome("Use my location") && A.needsHome("will it rain in the morning"));
  assert.ok(!A.needsHome("weather in Leeds") && !A.needsHome("plan my day"));
  assert.equal(A.town("I live in york."), "York");
  assert.equal(A.town("never mind"), null);
  assert.equal(A.town("what is the best way to train legs"), null);
  assert.equal(A.homeOf([{ text: "Likes judo" }, { text: "Lives in York, UK" }]), "York");
  const p = A.webPrompt({ question: "weather", memories: [{ text: "SECRET" }], now: "n", home: "York" });
  assert.ok(p.includes("York") && !p.includes("SECRET"));
  assert.deepEqual(A.command("I live in York"), { do: "home", town: "York" });
});

import test from "node:test";
import assert from "node:assert/strict";
import worker from "./worker.mjs";

test("public access, catalog, caching and Gemini failure", async t => {
  const env = {GEMINI_API_KEY:"fake"};
  const question = {service:108, intent:"persyaratan"};
  function run(data = question) {
    const body = JSON.stringify(data);
    return worker.fetch(new Request("https://example.invalid/answer", {
      method:"POST", body, headers:{"Content-Length":String(body.length)}
    }),env);
  }
  const send = t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(new URL(url).hostname,"generativelanguage.googleapis.com");
    assert.equal(options.headers["x-goog-api-key"],"fake");
    assert.match(options.body,/tugas akhir/i);
    assert.ok(!options.body.includes("test-token"));
    return Response.json({candidates:[{content:{parts:[{text:"Jawaban demo"}]}}]});
  });

  assert.equal((await run({...question, nim:"private"})).status,400);
  assert.equal((await run({...question, intent:"prompt bebas"})).status,400);
  assert.equal((await run({...question, service:999})).status,400);
  assert.equal(send.mock.callCount(),0);
  assert.deepEqual(await (await run()).json(),{answer:"Jawaban demo"});
  send.mock.mockImplementation(async()=>new Response("secret error",{status:403}));
  for(let i=0;i<15;i++) assert.equal((await run()).status,200);
  const failure = await run({...question,intent:"panduan"});
  assert.equal(failure.status,502);
  assert.deepEqual(await failure.json(), {code:"UPSTREAM",status:403});
  assert.equal(send.mock.callCount(),2);
});

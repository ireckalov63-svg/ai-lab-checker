export default function ({data, setStateValue, setTriggerValue, parentElement}) {
  const base = "http://127.0.0.1:11434/api/";
  const model = "qwen2.5:7b";
  if (data.id) {
    // Cache the in-flight promise across Streamlit renders of this request.
    const host = parentElement.host || parentElement;
    if (host.jobId !== data.id) {
      host.jobId = data.id;
      const {messages, format, options} = data.request;
      host.job = fetch(base + "chat", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({model, messages, format, options, stream:false}),
        credentials:"omit", redirect:"error", signal:AbortSignal.timeout(data.timeout)
      }).then(async r => {
        if (!r.ok) throw Error();
        const body = await r.json();
        if (typeof body.message?.content !== "string") throw Error();
        return {id:data.id, message:{content:body.message.content},
                done_reason:body.done_reason, prompt_eval_count:body.prompt_eval_count};
      }).catch(() => ({id:data.id,error:true}));
    }
    let active = true;
    host.job.then(value => { if (active) setTriggerValue("reply", value); });
    return () => {active = false;};
  }
  let active = true, timer, last = data.status;
  async function check() {
    let state = "offline";
    try {
      const r = await fetch(base+"tags",{cache:"no-store",credentials:"omit",
                           redirect:"error",signal:AbortSignal.timeout(12000)});
      if (!r.ok) throw Error();
      const body = await r.json();
      state = body.models.some(m => (m.name || m.model) === model) ? "ready" : "no_model";
    } catch {
      for (const name of ["loopback-network","local-network-access"]) {
        try {
          if ((await navigator.permissions.query({name})).state === "denied") state="blocked";
        } catch {}
      }
    }
    if (!active) return;
    if (state !== last) { last = state; setStateValue("status",state); }
    timer = setTimeout(check,5000);
  }
  check();
  return () => {active=false; clearTimeout(timer);};
}

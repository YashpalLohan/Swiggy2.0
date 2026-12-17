"use client";

import { useEffect, useMemo, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
type Member = { id:string; name:string; upiHandle:string; diet:string; intentText:string; parsedIntent:any; status:string };
type Restaurant = { id:string; name:string; cuisines:string[]; rating:number; etaMinutes:number; priceForTwo:number; menu:any[] };
type Proposal = { restaurant:Restaurant; score:number; flags:string[]; reason:string };
type Cart = { restaurantName:string; items:{memberName:string;item:{name:string};subtotal:number;feeShare:number;total:number}[];subtotal:number;fees:number;total:number; restaurantId:string };

export default function Home() {
  const [squad, setSquad] = useState<any>(null);
  const [campus, setCampus] = useState<any>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [active, setActive] = useState(0);
  const [text, setText] = useState("");
  const [stage, setStage] = useState<"room"|"proposal"|"cart"|"pool">("room");
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [cart, setCart] = useState<Cart|null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [apiOnline, setApiOnline] = useState(true);
  const [pool, setPool] = useState<any>(null);
  const [payments, setPayments] = useState<Record<string,boolean>>({});
  const [mcpMode, setMcpMode] = useState<"mock"|"live">("mock");
  const [mcpConnected, setMcpConnected] = useState(false);
  const [mcpTools, setMcpTools] = useState<Record<string,any[]>>({});
  const [mcpNotice, setMcpNotice] = useState("");

  useEffect(() => { fetch(`${API}/api/seed`).then(r => { if (!r.ok) throw Error(); return r.json(); }).then(data => { setSquad(data.squad); setCampus(data.campus); setMembers(data.squad.members); setText(data.squad.members[0]?.intentText ?? ""); }).catch(() => { setApiOnline(false); setError("We couldn’t load the demo squad. Check that the local API is running, then refresh."); }); }, []);
  useEffect(() => { fetch(`${API}/api/mcp/status`).then(r=>r.json()).then(data=>{setMcpMode(data.mode);setMcpConnected(data.authenticated);setMcpTools(data.tools??{});}).catch(()=>{}); }, []);
  const allReady = members.length > 0 && members.every(m => m.status === "intent_submitted");
  const selected = proposals[0];

  async function submitIntent() {
    if (!members[active] || !text.trim()) return;
    setBusy(true); setError("");
    try {
      const result = await fetch(`${API}/api/intents`, { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({memberId:members[active].id,text}) }).then(r => { if (!r.ok) throw Error("Intent could not be parsed"); return r.json(); });
      setMembers(old => old.map(m => m.id === result.memberId ? {...m,intentText:result.intentText,parsedIntent:result.parsedIntent,status:"intent_submitted"} : m));
      if (active < members.length - 1) { const next = active + 1; setActive(next); setText(members[next]?.intentText ?? ""); }
      else { const updated = members.map(m => m.id === result.memberId ? {...m,intentText:result.intentText,parsedIntent:result.parsedIntent,status:"intent_submitted"} : m); const response = await fetch(`${API}/api/proposal`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({members:updated})}).then(r=>{if(!r.ok)throw Error();return r.json()}); setProposals(response.proposals); setStage("proposal"); }
    } catch { setError("Couldn’t save that craving. Please try again."); }
    finally { setBusy(false); }
  }
  async function chooseRestaurant(restaurantId:string) {
    setBusy(true); setError("");
    try { const data=await fetch(`${API}/api/cart`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({restaurantId,members})}).then(r=>{if(!r.ok)throw Error();return r.json()}); setCart({...data,restaurantId}); setStage("cart"); }
    catch { setError("We couldn’t build this cart. Try another restaurant."); }
    finally { setBusy(false); }
  }
  async function joinPool() {
    if (!cart) return;
    setBusy(true); setError("");
    try { const data=await fetch(`${API}/api/pools`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({restaurantId:cart.restaurantId,gateId:squad.gateId,squadId:squad.id,cart,members})}).then(r=>{if(!r.ok)throw Error();return r.json()}); setPool(data.pool); setPayments(data.payments); setStage("pool"); }
    catch { setError("Couldn’t join the gate pool. Please retry."); }
    finally { setBusy(false); }
  }
  async function poolAction(path:string, body?:any) {
    if (!pool) return;
    try { const data=await fetch(`${API}/api/pools/${pool.id}/${path}`,{method:"POST",headers:{"Content-Type":"application/json"},...(body?{body:JSON.stringify(body)}:{})}).then(r=>{if(!r.ok)throw Error();return r.json()}); setPool(data.pool); if(data.payments)setPayments(data.payments); }
    catch { setError("That pool action didn’t go through. Please try again."); }
  }
  async function switchToMock() {
    await fetch(`${API}/api/mcp/mock`,{method:"POST"});
    setMcpMode("mock"); setMcpNotice("This step is ready in mock mode. You can retry it now."); setError("");
  }
  async function connectLive() {
    setMcpNotice("");
    try {
      await fetch(`${API}/api/mcp/live`,{method:"POST"}); setMcpMode("live");
      if (mcpConnected) { await discoverTools(); return; }
      const data=await fetch(`${API}/api/mcp/auth/start`,{method:"POST"}).then(r=>{if(!r.ok)throw Error();return r.json()});
      window.location.href=data.authorizeUrl;
    } catch { setMcpNotice("Live sign-in could not start. The local redirect URI may need Swiggy allowlisting."); }
  }
  async function discoverTools() {
    try { const response=await fetch(`${API}/api/mcp/discover`,{method:"POST"}); const data=await response.json(); if(!response.ok)throw Error(data.detail?.message??"Could not discover tools"); setMcpTools(data.tools); setMcpConnected(true); setMcpNotice("Swiggy MCP tools discovered from the signed-in account."); }
    catch (e) { setMcpNotice(e instanceof Error?e.message:"Live MCP is unavailable."); }
  }
  const color = useMemo(()=>["bg-amber-100","bg-pink-100","bg-sky-100","bg-violet-100"],[ ]);

  return <main className="mx-auto min-h-screen max-w-5xl px-5 py-8 md:px-10">
    <header className="flex items-center justify-between"><a href="#" className="flex items-center gap-3"><span className="grid h-11 w-11 place-items-center rounded-2xl bg-swiggy text-xl font-black text-white">S</span><span><b>Swiggy Squad</b><small className="block text-xs text-stone-500">Campus orders, together</small></span></a><div className="flex items-center gap-2"><span className={`rounded-full px-3 py-1 text-xs font-bold ${mcpMode==="live"?"bg-green-100 text-green-800":"bg-orange-100 text-orange-800"}`}>{mcpMode==="live"?"LIVE MCP":"MOCK"}</span><button onClick={mcpMode==="mock"?connectLive:switchToMock} className="rounded-full border border-stone-300 px-3 py-1.5 text-xs font-bold">{mcpMode==="mock"?"Connect live":"Switch to mock"}</button></div></header>
    {mcpNotice&&<div role="status" className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-sky-50 p-3 text-sm text-sky-900">{mcpNotice}{mcpMode==="live"&&<button onClick={switchToMock} className="font-bold underline">Switch to mock for this step</button>}</div>}
    {mcpMode==="live"&&<section className="mt-4 rounded-2xl border border-green-200 bg-white p-4"><div className="flex flex-wrap items-center justify-between gap-3"><div><p className="font-bold text-green-900">Swiggy MCP · separate Food, Instamart and Dineout servers</p><p className="text-xs text-stone-500">{mcpConnected?Object.values(mcpTools).flat().length+" tools discovered from your session":"Sign in to discover this account’s tools"}</p></div><button onClick={mcpConnected?discoverTools:connectLive} className="rounded-lg bg-green-800 px-3 py-2 text-xs font-bold text-white">{mcpConnected?"Refresh schemas":"Sign in & discover"}</button></div></section>}
    <nav aria-label="Order progress" className="my-7 flex flex-wrap gap-2 text-xs font-semibold">{(["room","proposal","cart","pool"] as const).map((s,i)=><div key={s} className={`rounded-full px-3 py-2 ${stage===s?"bg-stone-900 text-white":i<(["room","proposal","cart","pool"] as const).indexOf(stage)?"bg-green-100 text-green-800":"bg-stone-100 text-stone-500"}`}>{i+1}. {s==="room"?"Squad room":s==="proposal"?"Agent picks":s==="cart"?"Cart & split":"Gate pool"}</div>)}</nav>
    {!squad && apiOnline ? <section aria-label="Loading squad" className="animate-pulse rounded-3xl bg-white p-8"><div className="h-8 w-1/2 rounded bg-stone-200"/><div className="mt-6 h-36 rounded bg-stone-100"/></section> : null}
    {error && <div role="alert" className="mb-5 flex items-center justify-between rounded-xl bg-red-50 p-4 text-sm text-red-800">{error}<button onClick={()=>{setError("");location.reload()}} className="ml-3 font-bold underline">Retry</button></div>}
    {squad && <>
      <section className="mb-6 rounded-3xl border border-orange-100 bg-white p-6 shadow-sm"><div className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-xs font-bold uppercase tracking-widest text-swiggy">Tonight’s squad</p><h1 className="mt-1 text-3xl font-black">{squad.name}</h1><p className="mt-1 text-sm text-stone-500">{campus?.name} · Meet at Gate B · ₹{squad.budgetPerHead} per head</p></div><div className="rounded-2xl bg-orange-50 px-4 py-3 text-right"><p className="text-xs text-stone-500">Delivery window</p><p className="font-extrabold">15:00 min</p></div></div><div className="mt-5 flex flex-wrap gap-3">{members.map((m,i)=><button key={m.id} onClick={()=>{setActive(i);setText(m.intentText)}} className={`flex items-center gap-2 rounded-full border px-3 py-2 text-sm ${active===i&&stage==="room"?"border-orange-400 bg-orange-50":"border-stone-200"}`}><span className={`grid h-7 w-7 place-items-center rounded-full font-bold ${color[i%4]}`}>{m.name[0]}</span>{m.name}<span aria-label={m.status==="intent_submitted"?"Intent ready":"Intent needed"}>{m.status==="intent_submitted"?"✓":"○"}</span></button>)}</div></section>
      {stage==="room" && <section className="rounded-3xl border border-stone-200 bg-white p-6"><h2 className="text-xl font-extrabold">What are you craving, {members[active]?.name}?</h2><p className="mt-1 text-sm text-stone-500">Say the dish, dietary needs and budget. Everyone gets one pick.</p><label htmlFor="intent" className="sr-only">Describe your food craving</label><textarea id="intent" value={text} onChange={e=>setText(e.target.value)} rows={3} className="mt-5 w-full resize-y rounded-2xl border border-stone-300 p-4 outline-none focus:border-orange-500 focus:ring-2 focus:ring-orange-100" placeholder="e.g. Paneer bowl, medium spicy, under ₹220"/><div className="mt-3 flex flex-wrap gap-2">{["Comfort food","Keep it under ₹200","Something crispy","Not too spicy"].map(chip=><button key={chip} onClick={()=>setText(v=>`${v}${v?", ":""}${chip.toLowerCase()}`)} className="rounded-full bg-stone-100 px-3 py-1.5 text-xs text-stone-700 hover:bg-orange-100">+ {chip}</button>)}</div><div className="mt-6 flex flex-wrap items-center justify-between gap-3"><span className="text-xs text-stone-500">{allReady?"All cravings captured":`${members.filter(m=>m.status==="intent_submitted").length} of ${members.length} cravings ready`}</span><button disabled={busy||!text.trim()} onClick={submitIntent} className="rounded-xl bg-swiggy px-5 py-3 font-bold text-white disabled:opacity-50">{busy?"Saving…":active===members.length-1?"Find our squad meal →":"Save & next →"}</button></div></section>}
      {stage==="proposal" && <section><div className="mb-5"><h2 className="text-2xl font-black">One meal your squad can agree on</h2><p className="mt-1 text-sm text-stone-500">Ranked for cravings, dietary needs, budget and delivery time.</p></div>{proposals.length===0?<div className="rounded-2xl bg-amber-50 p-5">No restaurant currently fits everyone’s dietary needs. Edit intents and try again.</div>:<div className="grid gap-4 md:grid-cols-3">{proposals.map((p,i)=><article key={p.restaurant.id} className="flex flex-col rounded-3xl border border-stone-200 bg-white p-5 shadow-sm"><div className="flex items-center justify-between"><span className="rounded-full bg-orange-100 px-3 py-1 text-xs font-bold text-orange-800">{i===0?"BEST SQUAD FIT":`PICK ${i+1}`}</span><span className="text-sm font-bold">★ {p.restaurant.rating}</span></div><h3 className="mt-4 text-xl font-extrabold">{p.restaurant.name}</h3><p className="mt-1 text-sm text-stone-500">{p.restaurant.cuisines.join(" · ")}</p><p className="mt-4 rounded-xl bg-green-50 p-3 text-sm text-green-900">{p.reason}</p>{p.flags.map(f=><p key={f} className="mt-2 text-xs text-amber-800">⚠ {f}</p>)}<p className="mt-4 text-sm text-stone-600">{p.restaurant.etaMinutes} min · ₹{p.restaurant.priceForTwo} for two</p><button disabled={busy} onClick={()=>chooseRestaurant(p.restaurant.id)} className="mt-auto pt-5"><span className="block rounded-xl bg-stone-900 px-4 py-3 font-bold text-white">{busy?"Building…":"Build this squad cart →"}</span></button></article>)}</div>}<button onClick={()=>setStage("room")} className="mt-5 text-sm font-semibold text-stone-600 underline">← Edit cravings</button></section>}
      {stage==="cart"&&cart&&<section className="rounded-3xl border border-orange-100 bg-white p-6 shadow-sm"><div className="flex flex-wrap justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-widest text-swiggy">The squad cart</p><h2 className="mt-1 text-2xl font-black">{cart.restaurantName}</h2></div><span className="self-start rounded-full bg-green-100 px-3 py-1 text-xs font-bold text-green-800">₹{cart.fees} pooled delivery</span></div><div className="mt-5 divide-y divide-stone-100">{cart.items.map(line=><div key={line.memberName} className="flex items-center justify-between py-3"><div><p className="font-semibold">{line.memberName}</p><p className="text-sm text-stone-500">{line.item.name}</p></div><div className="text-right text-sm"><p>₹{line.subtotal}</p><p className="text-xs text-stone-500">+ ₹{line.feeShare} fee</p></div></div>)}</div><div className="mt-4 rounded-2xl bg-green-50 p-4"><p className="font-bold text-green-900">🎉 Saving ₹{Math.max(0,members.length*35-cart.fees)} on delivery for the squad</p><p className="mt-1 text-xs text-green-800">Pool delivery split fairly by each person’s food subtotal.</p></div><div className="mt-4 flex justify-between border-t border-stone-200 pt-4 text-lg font-black"><span>Total</span><span>₹{cart.total}</span></div><button disabled={busy} onClick={joinPool} className="mt-5 w-full rounded-xl bg-swiggy px-4 py-3 font-bold text-white disabled:opacity-50">{busy?"Joining…":"Join Gate B pool →"}</button><button onClick={()=>setStage("proposal")} className="mt-3 w-full rounded-xl border border-stone-300 px-4 py-3 font-bold">← Choose another restaurant</button></section>}
      {stage==="pool"&&pool&&<section className="rounded-3xl border border-orange-100 bg-white p-6 shadow-sm"><p className="text-xs font-bold uppercase tracking-widest text-swiggy">Gate Pool · {pool.status}</p><h2 className="mt-1 text-2xl font-black">{pool.status==="placed"?"Squad order confirmed":"Your delivery is pooling"}</h2><p className="mt-1 text-sm text-stone-500">{pool.status==="placed"?"Your captain confirmed checkout. Meet at Gate B.":`Same restaurant · Gate B · ${Math.floor(pool.secondsRemaining/60)}:${String(pool.secondsRemaining%60).padStart(2,"0")} left`}</p><div className="my-5 rounded-2xl bg-green-50 p-4"><p className="font-bold text-green-900">₹{pool.savings} saved so far</p><p className="text-sm text-green-800">{pool.orders.length} squad joined · fees split across the gate drop</p></div>{pool.status!=="placed"?<><h3 className="font-bold">Collect UPI split from the squad</h3><div className="mt-3 divide-y divide-stone-100">{members.map(m=><div key={m.id} className="flex items-center justify-between py-3"><div><p className="font-semibold">{m.name}</p><p className="text-xs text-stone-500">{m.upiHandle} · ₹{cart?.items.find(x=>x.memberName===m.name)?.total ?? 0}</p></div><button disabled={pool.status!=="open"} onClick={()=>poolAction("payments",{memberId:m.id,paid:!payments[m.id]})} className={`rounded-full px-3 py-1.5 text-xs font-bold ${payments[m.id]?"bg-green-100 text-green-800":"bg-orange-100 text-orange-800"}`}>{payments[m.id]?"Paid ✓":"Simulate pay"}</button></div>)}</div><div className="mt-4 flex gap-3"><button disabled={pool.status!=="open"} onClick={()=>poolAction("time-lapse")} className="flex-1 rounded-xl border border-stone-300 px-3 py-3 text-sm font-bold disabled:opacity-50">⏩ Time-lapse +5 min</button><button disabled={pool.status!=="open"} onClick={()=>poolAction("close-window")} className="flex-1 rounded-xl bg-orange-50 px-3 py-3 text-sm font-bold text-orange-800 disabled:opacity-50">Close window</button></div><button disabled={pool.status!=="locked"||!members.every(m=>payments[m.id])||busy} onClick={()=>poolAction("checkout")} className="mt-4 w-full rounded-xl bg-swiggy px-4 py-3 font-bold text-white disabled:cursor-not-allowed disabled:opacity-40">Confirm checkout · {members.filter(m=>payments[m.id]).length}/{members.length} paid</button></>:<div className="mt-5 rounded-2xl bg-orange-50 p-5 text-center"><p className="text-2xl">🛵</p><p className="mt-2 font-extrabold">Meet at Gate B · Library Road</p><p className="mt-1 text-sm text-stone-600">Order placed for the whole squad.</p></div>}<button onClick={()=>setStage("cart")} className="mt-4 text-sm font-semibold text-stone-600 underline">← Back to cart</button></section>}
    </>}
    <footer className="mt-10 border-t border-orange-100 pt-5 text-center text-xs text-stone-500">Prototype for Swiggy Food for Thought 2.0; not for public distribution</footer>
  </main>;
}

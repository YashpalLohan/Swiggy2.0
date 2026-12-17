const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function getSquad() {
  try {
    const response = await fetch(`${API}/api/seed`, { cache: "no-store", signal: AbortSignal.timeout(1500) });
    if (response.ok) return await response.json();
  } catch { /* local API may still be starting */ }
  return null;
}

export default async function Home() {
  const data = await getSquad();
  const squad = data?.squad;
  return <main className="mx-auto min-h-screen max-w-5xl px-5 py-10 md:px-10">
    <header className="flex items-center justify-between"><div className="flex items-center gap-3"><span className="grid h-11 w-11 place-items-center rounded-2xl bg-swiggy text-xl font-black text-white">S</span><div><p className="font-bold">Swiggy Squad</p><p className="text-xs text-stone-500">Campus orders, together</p></div></div><span className="rounded-full bg-orange-100 px-3 py-1 text-xs font-bold text-orange-800">MOCK</span></header>
    <section className="grid gap-10 py-16 md:grid-cols-[1.1fr_.9fr] md:items-center md:py-24"><div><p className="mb-4 text-sm font-bold uppercase tracking-[.18em] text-swiggy">Good food. One gate. Your crew.</p><h1 className="max-w-xl text-5xl font-black leading-[1.05] tracking-tight md:text-6xl">Your squad eats better <span className="text-swiggy">together.</span></h1><p className="mt-5 max-w-lg text-lg leading-7 text-stone-600">Everyone says what they’re craving. Our food agent finds one great order, then you split the delivery to campus.</p><a className="mt-8 inline-flex rounded-xl bg-swiggy px-6 py-3.5 font-bold text-white shadow-sm hover:bg-orange-600" href="#squad">Open demo squad <span className="ml-2">→</span></a><p className="mt-3 text-xs text-stone-500">A 3-minute demo, ready when you are</p></div>
    <div id="squad" className="rounded-3xl border border-orange-100 bg-white p-6 shadow-[0_18px_60px_-35px_#aa5c1c]"><div className="flex items-center justify-between"><div><p className="text-xs font-bold uppercase tracking-wider text-stone-400">Your squad tonight</p><h2 className="mt-1 text-2xl font-extrabold">{squad?.name ?? "Maple Floor 4"}</h2></div><span className="rounded-full bg-green-100 px-3 py-1 text-xs font-bold text-green-800">4 ready</span></div><div className="my-5 flex -space-x-2">{["A","D","K","M"].map((x,i)=><span key={x} className={`grid h-10 w-10 place-items-center rounded-full border-2 border-white font-bold ${["bg-amber-100","bg-pink-100","bg-sky-100","bg-violet-100"][i]}`}>{x}</span>)}<span className="ml-3 self-center text-sm text-stone-500">all set their cravings</span></div><div className="rounded-2xl bg-orange-50 p-4"><div className="flex justify-between text-sm"><span className="font-semibold">📍 Meet at Gate B</span><span className="text-stone-500">15 min window</span></div><p className="mt-2 text-sm text-stone-600">One restaurant, one pooled drop. Delivery fees split fairly.</p></div><div className="mt-5 space-y-3">{(squad?.members ?? [{name:"Aarav",intentText:"Paneer bowl, medium spicy"},{name:"Diya",intentText:"Crispy South Indian"},{name:"Kabir",intentText:"Chicken biryani"},{name:"Meera",intentText:"Egg roll or a wrap"}]).map((m:{name:string;intentText:string})=><div className="flex items-center justify-between border-b border-stone-100 pb-3 last:border-0 last:pb-0" key={m.name}><span className="font-semibold">{m.name}</span><span className="max-w-[65%] truncate text-sm text-stone-500">{m.intentText}</span></div>)}</div><button className="mt-6 w-full rounded-xl bg-stone-900 px-4 py-3 font-bold text-white">Start your order <span className="ml-1">→</span></button></div></section>
    <footer className="border-t border-orange-100 pt-5 text-center text-xs text-stone-500">Prototype for Swiggy Food for Thought 2.0; not for public distribution</footer>
  </main>;
}

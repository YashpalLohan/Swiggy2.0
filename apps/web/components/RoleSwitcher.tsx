"use client";
import { useEffect, useState } from "react";
type Role="student"|"captain"|"rider"|"restaurant"|"ops";
const paths:Record<Role,string>={student:"/",captain:"/?role=captain",rider:"/rider",restaurant:"/restaurant",ops:"/?role=ops"};
export default function RoleSwitcher(){
  const [role,setRole]=useState<Role>("student");
  useEffect(()=>{const params=new URLSearchParams(window.location.search);const current=params.get("role");if(window.location.pathname==="/rider")setRole("rider");else if(window.location.pathname==="/restaurant")setRole("restaurant");else if(current==="ops"||window.location.pathname==="/"&&params.get("view")==="ops")setRole("ops");else if(current==="captain")setRole("captain");else setRole("student");},[]);
  return <label className="flex items-center gap-2 text-xs font-semibold text-stone-600">View<select aria-label="Switch role view" value={role} onChange={event=>{const next=event.target.value as Role;setRole(next);window.location.assign(paths[next]);}} className="rounded-lg border border-stone-300 bg-white px-2 py-1.5 font-bold text-stone-900"><option value="student">Student</option><option value="captain">Captain</option><option value="rider">Rider</option><option value="restaurant">Restaurant</option><option value="ops">Swiggy Ops</option></select></label>;
}

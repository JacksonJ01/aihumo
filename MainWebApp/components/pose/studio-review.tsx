"use client";

import { useState } from "react";
import { choices, fromDesktop, localDrafts, type Proposal, type Row } from "@/lib/studio-proposals";

const labels = ["Activity", "Exercise", "Sets", "Repetitions", "Phases", "Form flags"];
type Props = {
  rows: Row[]; count: number; frameTime: (i: number) => number;
  seek: (i: number) => void; accept: (p: Proposal, source: string) => string;
  width: number; height: number;
};

export default function StudioReview({rows, count, frameTime, seek, accept, width, height}: Props) {
  const [enabled, setEnabled] = useState<string[]>([...choices]);
  const [pending, setPending] = useState<Proposal[]>([]);
  const [index, setIndex] = useState(0);
  const [source, setSource] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const item = pending[index];
  const ready = !!rows.length && rows.some(row => !!row.angles);
  const current = item && enabled.includes("exercise") ? item : item && {...item,exercise:"",label:item.layer==="set"?"Set":item.label};
  async function generate(file?: File, dense=false) {
    if (!count || busy || !enabled.length) return;
    if (pending.length && !confirm("Replace the pending review list? Your saved annotations will stay unchanged.")) return;
    setBusy(true); setMessage("");
    try {
      if (count>300000) throw Error("Use a shorter recording for automatic review.");
      const times=Array.from({length:count},(_,i)=>frameTime(i));
      let drafts: Proposal[];
      if(file){
        if(file.size>20_000_000)throw Error("Choose a suggestions file under 20 MB.");
        drafts=fromDesktop(JSON.parse(await file.text()),times);
        if(!confirm("Confirm this file belongs to the current recording. Suggestions are mapped by time."))return;
      } else {
        if(rows.some((r,i)=>Number(r.frameIndex??r.frame_id??i)!==i) || rows.length!==count)
          throw Error("Load continuous pose samples for this recording.");
        if(dense){
          const response=await fetch("/api/studio/dense",{method:"POST",headers:{"Content-Type":"application/json"},
            body:JSON.stringify({width,height,frames:rows.map((r,i)=>[times[i],r.landmarks,r.worldLandmarks])})});
          if(!response.ok) throw Error("Dense analysis needs the local AiHM server and continuous 3D landmarks. Try on-device analysis or import desktop suggestions.");
          drafts=fromDesktop(await response.json(),times);
        } else drafts=localDrafts(rows,times);
      }
      const filtered=drafts.filter(d=>enabled.includes(d.layer))
        .sort((a,b)=>a.first-b.first || choices.indexOf(a.layer)-choices.indexOf(b.layer));
      setPending(filtered);setIndex(0);
      setSource(file?"Desktop import":dense?"Local dense model":"On-device motion rules");
      setMessage(filtered.length?"Review each interval before adding it.":"No matching intervals. Check the selected layers and pose visibility.");
    } catch(error){setMessage(error instanceof Error?error.message:"Unable to analyze recording.");}
    finally{setBusy(false);}
  }
  function decide(keep:boolean){
    if(!current)return;
    if(keep){
      const problem=accept(current,source);
      if(problem){setMessage(problem);return;}
    }
    setPending(pending.filter((_,i)=>i!==index));
    setIndex(Math.max(0,Math.min(index,pending.length-2)));
    setMessage(keep?"Added to annotations. Export to keep your changes.":"Skipped. Saved annotations are unchanged.");
  }
  return <details className="mt-4 min-w-0 scroll-mt-24 rounded-2xl border bg-background p-4">
    <summary className="cursor-pointer font-semibold">Automatic review {pending.length>0 && " · "+pending.length+" pending"}</summary>
    <p className="mt-2 text-sm text-muted-foreground">Analyze local video first or load a pose session. On-device rules estimate squats, curls, overhead extensions and jumping jacks. Review all labels. Form flags are observations only.</p>
    <fieldset disabled={busy || pending.length>0} className="my-3 grid grid-cols-2 gap-1 sm:grid-cols-3">
      {choices.map((c,i)=><label key={c} className="flex min-h-11 items-center gap-2 text-sm"><input type="checkbox" className="size-5 shrink-0" checked={enabled.includes(c)} onChange={e=>setEnabled(e.target.checked?[...enabled,c]:enabled.filter(v=>v!==c))}/>{labels[i]}</label>)}
    </fieldset>
    <p className="mb-2 text-xs text-muted-foreground">Exercise names accompany selected layers. Only accepted rows enter your export.</p>
    <div className="flex flex-wrap gap-2">
      <button type="button" className="button-primary min-h-11" disabled={busy||!ready||!enabled.some(k=>k!=="exercise")} onClick={()=>void generate()}>Analyze Automatically</button>
      <label className="button-secondary relative min-h-11 cursor-pointer">Import desktop suggestions<input aria-label="Desktop suggestions JSON" className="absolute inset-0 w-full opacity-0" disabled={!count||busy||!enabled.some(k=>k!=="exercise")} type="file" accept=".json,application/json" onChange={e=>{const file=e.target.files?.[0];e.target.value="";if(file)void generate(file);}}/></label>
      {process.env.NEXT_PUBLIC_LOCAL_DENSE==="1" && <button type="button" className="button-secondary min-h-11" disabled={busy||!ready||!width||!height||!enabled.some(k=>k!=="exercise")} onClick={()=>void generate(undefined,true)}>Send landmarks to local AiHM for dense analysis</button>}
    </div>
    <p role="status" className="mt-2 text-sm">{busy?"Analyzing movement…":message}</p>
    {current && <div className="mt-3 min-w-0 scroll-mt-24 break-words rounded-xl border p-3 text-sm" data-testid="proposal">
      <p className="text-xs text-muted-foreground">{source} · {index+1} of {pending.length}</p>
      <p className="my-2 break-words font-semibold">{current.layer} · {current.label} {current.exercise!==current.label?current.exercise:""}</p>
      <p>{frameTime(current.first).toFixed(2)}–{frameTime(current.last).toFixed(2)} s · Frames {current.first}–{current.last}</p>
      <div className="mt-3 grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
        <button type="button" className="button-secondary min-h-11" disabled={busy||!index} onClick={()=>setIndex(index-1)}>Previous</button>
        <button type="button" className="button-secondary min-h-11" disabled={busy||index+1===pending.length} onClick={()=>setIndex(index+1)}>Next</button>
        <button type="button" className="button-secondary min-h-11" onClick={()=>seek(current.first)}>Preview</button>
        <button type="button" className="button-primary min-h-11" disabled={busy} onClick={()=>decide(true)}>Accept</button>
        <button type="button" className="button-secondary min-h-11" disabled={busy} onClick={()=>decide(false)}>Reject</button>
        <button type="button" className="button-secondary min-h-11" disabled={busy} onClick={()=>{setPending([]);setIndex(0);setMessage("Pending list cleared.");}}>Clear pending</button>
      </div>
    </div>}
  </details>;
}

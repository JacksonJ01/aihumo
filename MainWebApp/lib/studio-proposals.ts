export type Row = Record<string, unknown>;
export type Proposal = {
  layer: "activity" | "set" | "repetition" | "phase" | "form";
  first: number; last: number; label: string; exercise: string; set: string; rep: string;
};
export const choices = ["activity","exercise","set","repetition","phase","form"] as const;
export const exerciseMap: Record<string,[string,string]> = {
  Curl:["Pull","BicepsCurl"], Extension:["Push","TricepsExtension"], Squat:["Squat","Squat"],
  Jack:["Jump","JumpingJack"], Pushup:["Push","PushUp"], "Seated lat pulldown":["Pull","SeatedLatPulldown"],
  "Seated machine press":["Push","SeatedMachinePress"], "Seated machine dip":["Push","SeatedMachineDip"],
};

export function fromDesktop(data: unknown, times: number[]): Proposal[] {
  const list = (data as {suggestions?: Row[]})?.suggestions;
  if (!Array.isArray(list) || list.length > 20000 || !times.length) throw Error("Choose a desktop suggestions JSON and a loaded recording.");
  if (times.some((v,i)=>!Number.isFinite(v) || (i>0 && v<=times[i-1]))) throw Error("Recording timestamps must increase.");
  function nearest(t: number) {
    if (!Number.isFinite(t) || t < 0 || t > times[times.length-1]+0.1) throw Error("Suggestion time outside this recording.");
    let l=0,h=times.length-1;
    while(l<h){const m=(l+h)>>1; if(times[m]<t)l=m+1;else h=m;}
    return l && t-times[l-1]<=times[l]-t ? l-1:l;
  }
  const layers = new Map<string,Proposal["layer"]>([["activity_state","activity"],["set","set"],["rep","repetition"],["phase","phase"],["form_interval","form"]]);
  return list.flatMap(r=>{
    if(r.review_status && r.review_status!=="pending")return [];
    const layer=layers.get(String(r.annotation_layer));
    if(!layer)return [];
    const first=nearest(Number(r.start_time_s)),last=nearest(Number(r.end_time_s));
    if(last<first || typeof r.start_time_s!=="number" || typeof r.end_time_s!=="number" || r.end_time_s<r.start_time_s)throw Error("Invalid suggestion boundaries.");
    const label=String(r.suggested_label??"").slice(0,100);
    if(layer==="activity"&&!["active","idle","transition"].includes(label))return [];
    if(layer==="phase"&&!["eccentric","concentric","hold"].includes(label))return [];
    return [{layer,first,last,label,exercise:String(r.exercise_hint??""),set:String(r.set_id??"N/A"),rep:String(r.rep_id??"N/A")}];
  });
}

// Lightweight offline detector. A cycle must flex and return on the same joint.
// The dense model runs separately, never in this browser heuristic.
export function localDrafts(rows: Row[], times: number[]): Proposal[] {
  const result: Proposal[]=[];
  let set=0, segment:number[]=[];
  const joints=["leftKnee","rightKnee","leftElbow","rightElbow","leftShoulder","rightShoulder"];
  const angle=(i:number,j:number)=>Number((rows[i].angles as Row)[joints[j]]);
  function finish(){
    const ids=segment;segment=[];
    if(ids.length<9)return;
    const events:{a:number;b:number;c:number;j:number;span:number}[]=[];
    for(let j=0;j<6;j++){
      const v=ids.map((i,k)=>[ids[k-1]??i,i,ids[k+1]??i].map(n=>angle(n,j)*(j>=4?-1:1)).sort((a,b)=>a-b)[1]);
      const threshold=j>=4?65:35;
      let a=0,b=0;
      for(let k=1;k<v.length;k++){
        if((v[k]>=v[a] && v[a]-v[b]<threshold) || times[ids[k]]-times[ids[a]]>8){a=b=k;continue;}
        if(v[k]<v[b])b=k;
        const span=v[a]-v[b];
        if(span<threshold || v[k]-v[b]<span*.82)continue;
        if(times[ids[k]]-times[ids[a]]>=.65 && times[ids[b]]-times[ids[a]]>.12 && times[ids[k]]-times[ids[b]]>.12)
          events.push({a:ids[a],b:ids[b],c:ids[k],j,span});
        a=b=k;
      }
    }
    const kept:typeof events=[];
    for(const e of events.sort((a,b)=>b.span-a.span)){
      if(!kept.some(x=>x.a<=e.c && e.a<=x.c))kept.push(e);
    }
    kept.sort((a,b)=>a.a-b.a);
    let cursor=ids[0];
    function background(first:number,last:number){
      if(last<=first || times[last]-times[first]<.6)return;
      const still=joints.every((_,j)=>{
        const v=Array.from({length:last-first+1},(_,k)=>angle(first+k,j));
        return Math.max(...v)-Math.min(...v)<14;
      });
      result.push({layer:"activity",first,last,label:still?"idle":"transition",exercise:"",set:"N/A",rep:"N/A"});
    }
    for(let i=0;i<kept.length;){
      const start=i, family=kept[i].j>>1;
      while(i+1<kept.length && (kept[i+1].j>>1)===family && times[kept[i+1].a]-times[kept[i].c]<3)i++;
      const first=kept[start].a,last=kept[i].c;
      background(cursor,first-1); cursor=last+1;
      const exercise=family===0?"Squat":family===2?"Jack":angle(kept[start].b,4+kept[start].j%2)>120?"Extension":"Curl";
      const base={exercise,set:String(++set),rep:"N/A",first,last};
      result.push({...base,layer:"activity",label:"active"},{...base,layer:"set",label:exercise});
      for(let k=start;k<=i;k++){
        const {a,b,c,j}=kept[k], rep={...base,first:a,last:c,rep:String(k-start+1)};
        result.push({...rep,layer:"repetition",label:"Rep "+rep.rep});
        if(family!==2){
          const down=exercise!=="Curl";
          result.push({...rep,layer:"phase",last:b-1,label:down?"eccentric":"concentric"},
                      {...rep,layer:"phase",first:b,label:down?"concentric":"eccentric"});
        }
        if(family===0 && Math.abs(angle(b,j)-angle(b,j^1))>25)
          result.push({...rep,first:b,last:b,layer:"form",label:"Review knee angle difference"});
      }
      i++;
    }
    background(cursor,ids[ids.length-1]);
  }
  if(times.length!==rows.length || times.some((t,i)=>!Number.isFinite(t) || (i>0 && t<=times[i-1])))throw Error("Check pose timestamps.");
  rows.forEach((r,i)=>{
    if(i && (times[i]-times[i-1]>.2 || times[i]<=times[i-1]))finish();
    if(r.posePresent===false || Number(r.poseScore??1)<.45 || !joints.every(j=>Number.isFinite((r.angles as Row)?.[j])))finish();
    else segment.push(i);
  });
  finish();
  return result;
}

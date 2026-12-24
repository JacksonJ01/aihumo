import test from "node:test";
import assert from "node:assert/strict";
import {fromDesktop,localDrafts} from "../lib/studio-proposals.ts";
function fixture(period=2) {
 const times=Array.from({length:15*period*2+1},(_,i)=>i/15);
 const rows=times.map(t=>{
   const knee=125+45*Math.cos(2*Math.PI*t/period);
   return {angles:{leftKnee:knee,rightKnee:knee,leftShoulder:20,rightShoulder:20,leftElbow:140,rightElbow:140}};
 });
 return {rows,times};
}
test("One set and two complete cycles at both tempos",()=>{
 for(const p of [2,5]){
  const {rows,times}=fixture(p);
  const drafts=localDrafts(rows,times);
  for(const [key,count] of [["activity",1],["set",1],["repetition",2],["phase",4]])assert.equal(drafts.filter(d=>d.layer===key).length,count);
 }
});
test("Missing tracking breaks cycles and jitter does not trigger reps",()=>{
 const {rows,times}=fixture();
 rows[15].posePresent=false; rows[45].poseScore=0;
 assert.ok(!localDrafts(rows,times).some(d=>d.layer==="repetition"));
 rows.forEach((r,i)=>{r.angles.leftKnee=r.angles.rightKnee=170+i%3;});
 assert.ok(!localDrafts(rows,times).some(d=>d.layer==="repetition"));
 assert.throws(()=>localDrafts(rows,times.map(()=>0)));
});
test("Desktop inclusive times map to local samples and exclude reviewed proposals",()=>{
 const r={annotation_layer:"rep",start_time_s:.2,end_time_s:.5,suggested_label:"rep",exercise_hint:"Squat"};
 const times=[0,.1,.2,.3,.4,.5];
 const list=fromDesktop({suggestions:[r,{...r,review_status:"accepted"}]},times);
 assert.equal(list.length,1); assert.equal(list[0].first,2); assert.equal(list[0].last,5);
 assert.throws(()=>fromDesktop({suggestions:[{...r,end_time_s:7}]},times));
});

import {webkit,devices} from 'playwright';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
(async()=>{
 const browser=await webkit.launch();
 try{
 const page=await browser.newPage({...devices['iPhone 13']});
 page.setDefaultTimeout(12000);
 page.on("pageerror",e=>console.log(e.message.slice(0,130)));
 page.on("dialog",d=>d.accept());
 const resp=await page.goto(process.env.STUDIO_URL||'http://127.0.0.1:3094/workouts/annotation',{timeout:60000});
 console.log(resp.status());
 await page.waitForSelector('summary:has-text("Automatic review")');
 const frames=Array.from({length:61},(_,i)=>{const k=125+45*Math.cos(2*Math.PI*i/30);return {frameIndex:i,timestampMs:i*1000/15,angles:{leftKnee:k,rightKnee:k,leftShoulder:20,rightShoulder:20,leftElbow:140,rightElbow:140}}});
 const upload=(name,obj)=>({name,mimeType:'application/json',buffer:Buffer.from(JSON.stringify(obj))});
 await page.locator('input[type=file][accept*="json"]').first().setInputFiles(upload("test.json",{frames,fps:15,annotations:[]}));
 await page.getByText(/Loaded test.json/).first().waitFor();
 await page.locator('summary:has-text("Automatic review")').click();
 await page.getByRole("button",{name:"Analyze Automatically",exact:true}).click();
 await page.getByTestId('proposal').waitFor();
 console.log(await page.getByTestId('proposal').innerText());
 await page.getByRole("button",{name:"Accept",exact:true}).click();
 await page.getByRole("button",{name:"Reject",exact:true}).click();
 await page.locator('input[aria-label="Desktop suggestions JSON"]').setInputFiles(upload('review.json',{suggestions:[{annotation_layer:'activity_state',suggested_label:'active',start_time_s:0,end_time_s:3}]}));
 await page.getByText(/Desktop import/).first().waitFor();
 await page.getByRole("button",{name:"Accept",exact:true}).click();
 await page.getByText(/Overlaps a saved/).first().waitFor();
 const save=async()=>{
 const download=page.waitForEvent('download');
 await page.getByRole('button',{name:'Export session',exact:true}).click();
 return JSON.parse(readFileSync(await (await download).path(),'utf8'));
};
const saved=await save();
assert.equal(saved.annotations.length,1);
assert.equal(saved.annotations[0].endFrameExclusive,57);
await page.locator('input[type=file][accept*="json"]').first().setInputFiles(upload("reload.json",saved));
await page.getByText(/Loaded reload.json/).first().waitFor();
assert.deepEqual((await save()).annotations,saved.annotations);
console.log("Round-trip passed");
await page.locator('summary:has-text("Automatic review")').click();
await page.getByRole("button",{name:"Analyze Automatically",exact:true}).click();
await page.getByTestId("proposal").waitFor();
await page.getByTestId("proposal").evaluate(e=>e.scrollIntoView({block:"center"}));
await page.waitForTimeout(400);
if(process.env.STUDIO_SCREENSHOT)await page.screenshot({path:process.env.STUDIO_SCREENSHOT,scale:'css'});
 for(const width of [320,390,844,1280]){
 await page.setViewportSize({width,height:780});
 const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
 console.log(width,overflow);
 if(overflow>1)throw Error("Layout overflow");
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})

import { spawn } from "node:child_process";
import { resolve } from "node:path";

let running=false;

// This opt-in bridge is only available from the workspace machine itself.
export async function POST(request: Request){
  const origin=request.headers.get("origin");
  if(process.env.VERCEL || process.env.NEXT_PUBLIC_LOCAL_DENSE!=="1" || !origin ||
     !/^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin) ||
     new URL(origin).host!==request.headers.get("host") ||
     request.headers.get("content-type")!=="application/json")return new Response(null,{status:403});
  if(running)return new Response(null,{status:429});
  const size=Number(request.headers.get("content-length"));
  if(!Number.isSafeInteger(size)||size<=0||size>64_000_000)return new Response(null,{status:413});
  running=true;
  try{
    const data=await request.text();
    if(Buffer.byteLength(data)!==size)return new Response(null,{status:400});
    const root=resolve(process.cwd(),"..");
    const python=resolve(root,process.platform==="win32"?".venv/Scripts/python.exe":".venv/bin/python");
    const child=spawn(python,[resolve(root,"AiHuMoPipeline/scripts/browserReview.py")],
      {windowsHide:true,signal:request.signal,timeout:150000,stdio:["pipe","pipe","ignore"]});
    const result=await new Promise<string>((ok,fail)=>{
      let out="";
      child.on("error",fail);
      child.stdin.on("error",()=>child.kill());
      child.stdout.on("data",chunk=>{out+=chunk;if(out.length>12_000_000)child.kill();});
      child.on("close",code=>code===0?ok(out):fail(Error("Analysis failed")));
      child.stdin.end(data);
    });
    return Response.json(JSON.parse(result),{headers:{"Cache-Control":"no-store"}});
  }catch{return new Response(null,{status:422});}
  finally{running=false;}
}

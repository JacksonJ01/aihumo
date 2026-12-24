// Run with Playwright installed in a separate QA folder (see docs/iPhoneAccountPlan.md).
import { createRequire } from 'node:module';
import { resolve } from 'node:path';
import assert from 'node:assert/strict';
const { webkit } = createRequire(resolve(process.env.QA_DIR || '.', 'package.json'))('playwright');
const browser = await webkit.launch();
const base = process.env.PHONE_URL || 'http://127.0.0.1:3077';
const errors = [];
try {
  const page = await browser.newPage({isMobile:true, hasTouch:true, deviceScaleFactor:1});
  // WebKit upgrades HTTP subresources on loopback under production CSP.
  if (new URL(base).hostname === '127.0.0.1') {
    await page.route(base + '/**', async route => {
      if (route.request().resourceType() !== "document") return route.continue();
      const response = await route.fetch();
      const headers = response.headers();
      const key = 'content-security-policy';
      if (headers[key]) headers[key] = headers[key].replace('upgrade-insecure-requests','');
      await route.fulfill({ response, headers });
    });
  }
  page.on('requestfailed', request => console.log('failed',request.url().slice(0,80),request.failure()?.errorText));
  page.on("pageerror", error => errors.push(error.message));
  for (const path of ['/auth/login','/auth/sign-up','/auth/forgot-password','/workouts/annotation','/profile','/community','/friends','/notifications','/programs','/progress','/workouts','/annotation-hub','/']) {
    await page.setViewportSize({ width:390, height:844 });
    await page.goto(base+path, { waitUntil:'domcontentloaded' });
    await page.waitForTimeout(900);
    for (const [width,height] of [[320,568],[375,667],[390,844],[430,932],[844,390]]) {
      await page.setViewportSize({width,height});
      await page.waitForTimeout(180);
      const result = await page.evaluate(() => {
        const w = document.documentElement.clientWidth;
        const overflow = document.documentElement.scrollWidth - w;
        const controls = [...document.querySelectorAll('input:not([type=hidden],[type=file],[type=checkbox],[type=range]), textarea, select')];
        const tiny = controls.filter(el => el.offsetWidth && parseFloat(getComputedStyle(el).fontSize)<16).map(el=>el.name || el.tagName);
        const outside = [...document.querySelectorAll('button,a,input,select,textarea,video')].filter(el=>{
          const box=el.getBoundingClientRect();
          return box.width>2 && (box.x < -1 || box.right>w+1) && !el.closest('table');
        }).map(el=>el.innerText.slice(0,25)||el.name||el.tagName);
        return { overflow, tiny, outside };
      });
      if (result.overflow>1 || result.tiny.length || result.outside.length) errors.push({path,width,...result});
      if(width===390 && process.env.QA_DIR) await page.screenshot({path:resolve(process.env.QA_DIR, (path.split('/').pop() || 'home')+'.png')});
    }
    console.log(path, page.url(), await page.title());
    if (path === '/auth/login') {
      await page.getByText('Sign in by email instead').click({timeout:4000});
      await page.locator('#password').waitFor({state:'detached',timeout:3000});
      assert.ok(await page.getByText('Email me a sign-in link').isVisible());
    }
    if (path === '/auth/sign-up') assert.ok(await page.locator('#displayName').isVisible());
    if (path === '/workouts/annotation') {
      await page.setViewportSize({width:390,height:844});
      for (const id of ['player','editor','graphs','timeline','source']) {
        await page.locator('a[href="#'+id+'"]').tap({timeout:4000});
        await page.waitForTimeout(400);
        const box=await page.locator('#'+id).boundingBox();
        if (!box || box.y<100 || box.y>800) errors.push({id,box});
      }
    }
  }
  console.log(JSON.stringify(errors));
  assert.equal(errors.length,0);
} finally { await browser.close(); }

// Drives the built atlas in Edge or Chrome. Start the local server first.
//   npm run check -- [url] [part ...]
import assert from 'node:assert/strict';
import {chromium} from 'playwright-core';

const [url='http://127.0.0.1:8727/atlas/',...wanted]=process.argv.slice(2);
const title=p=>p.locator('aside h1').innerText().then(s=>s.replace(/\s+/g,' '));
const sees=(p,text)=>p.locator('aside').getByText(text).first().waitFor();
const camera=p=>p.evaluate(()=>{const f=document.querySelector('footer');return f.innerText+' '+f.querySelector('i').style.width;});
const scroll=p=>p.evaluate(()=>document.querySelector('[data-panel-scroll]').scrollTop);
const find=async(p,text,row)=>{await p.keyboard.press('/');await p.keyboard.type(text);await p.locator('[cmdk-item]',{hasText:row}).first().click();};
const settle=p=>p.waitForTimeout(600);

const parts={
  async timetable(p){
    assert.equal(await title(p),'Budapest-Déli');
    const top=()=>p.evaluate(()=>{const b=document.querySelector('[data-panel-scroll]').getBoundingClientRect();
      return [...document.querySelectorAll('[data-sec]')].find(r=>r.getBoundingClientRect().top>=b.top+20).querySelector('time').innerText;});
    assert.equal(await top(),'07:35');
    const clock=p.getByLabel('Start time');
    await clock.fill('25:99');await clock.press('Enter');await sees(p,'Use HH:MM');
    await clock.fill('18:00');await clock.press('Enter');
    assert.match(await top(),/^18:/);
    await p.getByRole('tab',{name:/Arrivals/}).click();
    assert.match(await top(),/^18:/);
    const place=await scroll(p);
    await p.locator('[data-trip]:visible').nth(120).click();
    await sees(p,'Published stops');
    await p.keyboard.press('Escape');
    assert.equal(await title(p),'Budapest-Déli');
    assert.equal(await p.getByRole('tab',{name:/Arrivals/}).getAttribute('aria-selected'),'true');
    assert.ok(Math.abs(await scroll(p)-place)<2200,'Back returns to the same area of the board');
    await p.getByRole('button',{name:'Close',exact:true}).click();
    await sees(p,'Busiest stations');
    await p.locator('aside').getByRole('button',{name:/Debrecen/}).click();
    assert.equal(await title(p),'Debrecen');
  },
  async route(p){
    await p.locator('[data-trip]').nth(45).click();
    const distance=()=>p.locator('dl dd').first().innerText();
    assert.equal(await distance(),'0.00 km');
    await p.keyboard.press(']');await settle(p);
    const second=await distance();assert.notEqual(second,'0.00 km');
    assert.equal(await p.locator('ol [aria-current=location]').count(),1);
    await p.keyboard.press('[');assert.equal(await distance(),'0.00 km');
    const slider=p.getByRole('slider');
    await slider.focus();await slider.press('End');
    assert.ok(await p.getByRole('button',{name:'Next point'}).isDisabled());
    const box=await slider.boundingBox();
    await p.mouse.click(box.x+box.width/2,box.y+20);
    assert.ok(Math.abs(parseFloat(await distance())-65.5)<3);
    await p.getByRole('button',{name:'Track view'}).click();await settle(p);
    const close=await camera(p);assert.match(close,/\d m\b/);
    await p.getByRole('button',{name:'Overview'}).click();await settle(p);
    assert.match(await camera(p),/km/);
    await p.getByRole('combobox',{name:'Step between'}).click();
    await p.getByRole('option',{name:/Grades/}).click();
    await p.keyboard.press(']');
    assert.match(await p.locator('section[aria-label="Distance and gradient"]').innerText(),/[+-]?\d+(\.\d+)?‰/);
    await p.getByRole('button',{name:/km\/h/}).click();
    await sees(p,'Permitted speeds');
    await p.keyboard.press('Escape');await sees(p,'Published stops');
  },
  async link(p){
    await p.getByRole('tab',{name:'Tracks'}).click();
    await p.locator('aside').getByRole('button',{name:/Budapest-Kelenföld/}).click();
    const lengths=()=>p.locator('aside ol').innerText().then(s=>s.match(/\d+ m/g));
    assert.deepEqual(await lengths(),['715 m','942 m']);
    await p.getByRole('button',{name:'Reverse direction'}).click();
    assert.equal(await title(p),'Budapest-Kelenföld Budapest-Déli');
    assert.deepEqual(await lengths(),['942 m','715 m']);
    await p.locator('aside ol').getByRole('button',{name:/25\+78/}).click();
    assert.match(await title(p),/Block post 25\+78/);
    await p.keyboard.press('Escape');
    assert.equal(await title(p),'Budapest-Kelenföld Budapest-Déli');
    await p.locator('aside').getByRole('button',{name:/Kis-Gellért/}).click();
    await sees(p,'Infrastructure register');
    await p.locator('[data-spot="3644"]').click();
    await sees(p,'Signed gradients in this direction, measured from Bicske.');
  },
  async search(p){
    await p.keyboard.press('/');await p.keyboard.type('gyor');
    await p.locator('[cmdk-item][data-selected=true]',{hasText:'Győr'}).waitFor();
    await p.keyboard.press('Enter');
    assert.equal(await title(p),'Győr');
    await p.keyboard.press('/');await p.keyboard.type('xyzzy');await p.getByText(/Nothing on this service day/).waitFor();
    await p.keyboard.press('Escape');
    assert.equal(await title(p),'Győr');
    assert.equal(await p.locator('[cmdk-input]').inputValue(),'');
    await find(p,'EC 149','HORTOBÁGY');await sees(p,'Published stops');
    await find(p,'turntable','Turntable');await sees(p,'How it works');
    await p.locator('aside').getByRole('button',{name:/track/i}).first().click();await sees(p,'Electrification');
    await find(p,'marvany','Márvány utca');await sees(p,'points 48 and 34');
    await p.locator('aside').getByRole('button',{name:/way \d+/}).first().click();await sees(p,'Above this track');
    await find(p,'gellert','Gellért');await sees(p,'Map geometry');
  },
  async direct(p){
    await p.getByRole('button',{name:'Direct trains'}).click();
    assert.equal(await p.locator('#from').inputValue(),'Budapest-Déli');
    await p.locator('#to').fill('szekesf');
    await p.keyboard.press('Enter');
    await sees(p,/^\d+ direct trains$/);
    const first=await p.locator('[data-result]').first().innerText();
    await p.getByRole('button',{name:'Swap stations'}).click();
    assert.equal(await p.locator('#from').inputValue(),'Székesfehérvár');
    assert.notEqual(await p.locator('[data-result]').first().innerText(),first);
    await p.getByLabel('Depart after').fill('35:00');
    await p.getByRole('button',{name:'Show earlier trains'}).click();
    await p.locator('[data-result]').first().click();
    await p.getByRole('button',{name:'Full train route'}).click();
    assert.equal(await p.getByRole('button',{name:'Full train route'}).count(),0);
    await p.keyboard.press('Escape');
    await p.getByRole('button',{name:'Other departures'}).click();
    assert.equal(await p.locator('#to').inputValue(),'Budapest-Déli');
    await p.locator('#to').fill('szekesf');await p.keyboard.press('Enter');
    await sees(p,'Choose two different stations.');
  },
  async map(p){
    const before=await camera(p);
    await p.getByRole('button',{name:'Zoom in'}).click();await settle(p);assert.notEqual(await camera(p),before);
    await p.getByRole('button',{name:'Zoom out'}).click();
    await p.getByRole('button',{name:'Change camera tilt'}).click();await settle(p);
    await p.getByRole('button',{name:'Reset north'}).click();await settle(p);
    assert.equal(await p.locator('[aria-label="Reset north"] svg').evaluate(s=>s.style.transform),'rotate(0rad)');
    await p.getByRole('button',{name:'Frame the selection'}).click();await settle(p);
    const where=await camera(p);
    await p.mouse.move(900,500);await p.mouse.down();await p.mouse.move(820,430,{steps:4});await p.mouse.up();
    assert.notEqual(await camera(p),where);
    await p.getByRole('button',{name:'Map layers'}).click();
    for(const key of ['tracks','stations','tunnels','crossings','signals','posts','relief','buildings','train']){
      const toggle=p.locator(`[data-layer=${key}]`);
      await toggle.click();assert.equal(await toggle.getAttribute('aria-checked'),'false',key);
      await toggle.click();assert.equal(await toggle.getAttribute('aria-checked'),'true',key);
    }
    await p.keyboard.press('Escape');
    assert.equal(await title(p),'Budapest-Déli','Escape closes the menu only');
    await p.keyboard.press('h');assert.equal(await p.locator('aside').isVisible(),false);
    await p.keyboard.press('Escape');assert.equal(await p.locator('aside').isVisible(),true);
    for(const spot of ['hu','3640','3644','3393','298','3639']){await p.locator(`[data-spot="${spot}"]`).click();await settle(p);}
    assert.equal(await title(p),'Budapest-Déli');
    // Pick what is under the pointer.
    for(const [x,y] of [[700,300],[760,560],[1000,300],[1000,420],[640,700]]){await p.mouse.move(x,y);await p.mouse.click(x,y);await p.waitForTimeout(150);}
    assert.ok((await title(p)).length);
  },
  async page(p){
    await p.keyboard.press('?');
    await p.getByRole('dialog').getByText('Hide or show the controls').waitFor();
    await p.getByRole('tab',{name:'Sources and limits'}).click();
    await p.getByRole('dialog').getByText('ODbL 1.0').waitFor();
    await p.keyboard.press('Escape');
    await p.getByRole('dialog').waitFor({state:'detached'});
    await p.getByRole('button',{name:/OpenStreetMap contributors/}).click();
    await p.getByRole('dialog').getByText('Data and licences').waitFor();
    await p.keyboard.press('Escape');
    await p.getByRole('dialog').waitFor({state:'detached'});
    await p.getByRole('button',{name:/^Service day/}).click();
    if(url.startsWith('file:'))return void await p.getByText(/This portable copy contains/).waitFor();
    await p.getByRole('gridcell',{name:'18'}).getByRole('button').click();
    await p.getByRole('button',{name:/Service day, 18 Apr 2026/}).waitFor({timeout:15000});
    assert.equal(await title(p),'Budapest-Déli');
    await p.getByRole('button',{name:'Direct trains'}).click();
    await sees(p,'Saturday, 18 April 2026');
  },
  async phone(p){
    const wide=()=>p.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    await p.getByRole('button',{name:'Expand panel'}).click();await settle(p);
    await p.getByRole('button',{name:'Shrink panel'}).click();await settle(p);
    await p.locator('[data-trip]').nth(45).click();
    await p.getByRole('button',{name:'Track view'}).click();await settle(p);
    const strip=await p.locator('section[aria-label="Distance and gradient"]').boundingBox(),sheet=await p.locator('aside').boundingBox();
    assert.ok(sheet.y+sheet.height<=strip.y+1,'The sheet rests on the profile');
    await p.locator('[cmdk-input]').fill('siofok');
    await p.locator('[cmdk-item]',{hasText:'Siófok'}).first().click();
    assert.equal(await title(p),'Siófok');
    await p.getByRole('button',{name:'Direct trains'}).click();
    assert.equal(await p.locator('#from').inputValue(),'Siófok');
    assert.ok(await wide()<=0);
  }
};

let failed=0;
for(const name of wanted.length?wanted:Object.keys(parts)){
  const start=Date.now(),browser=await chromium.launch({channel:process.env.BROWSER||'msedge',args:['--enable-gpu','--ignore-gpu-blocklist']});
  const context=await browser.newContext(name==='phone'?{viewport:{width:390,height:844},hasTouch:true,isMobile:true}:{viewport:{width:1440,height:900}});
  const p=await context.newPage(),errors=[];
  p.setDefaultTimeout(4000);
  p.on('pageerror',e=>errors.push(e.message));
  p.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
  try{
    await p.goto(url,{timeout:20000});
    await p.locator('aside h1').waitFor({timeout:20000});
    await p.getByText(/Opening the railway map|Building the station view/).waitFor({state:'detached',timeout:20000});
    await parts[name](p);
    assert.deepEqual(errors,[]);
    console.log('ok   ',name,Date.now()-start,'ms');
  }catch(error){
    failed++;console.log('FAIL ',name,error.message.split('\n').slice(0,6).join('\n      '),(error.stack.match(/check\.mjs:\d+/g)||[])[0],errors);
  }
  await browser.close();
}
process.exitCode=failed?1:0;

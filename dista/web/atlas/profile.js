import {atDistance,clamp,mix} from './geography.js';
import {icon} from './icons.js';
import {atPoint,chainage,evidence,km,limitLabel,stepAt} from './route.js';
import {time} from './journeys.js';

// A cursor along the displayed route, completely independent of clock time.
export class Profile {
  constructor(view,element) {
    this.v=view;this.el=element;
    this.el.addEventListener('input',e=>{
      if(e.target.type==='range')this.move(+e.target.value,this.follow);
    });
    this.el.addEventListener('change',e=>{
      if(e.target.id==='steps'){this.setMode(e.target.value);this.move(this.m);}
    });
    this.el.addEventListener('click',e=>{
      const btn=e.target.closest('button');
      if(!btn)return;
      if(btn.dataset.jump)this.step(+btn.dataset.jump);
      if(btn.id==='openPoint')this.inspect(this.point,this.leg,this.m);
      if(btn.id==='speedAt')this.inspect(this.leg.l,this.leg,this.m);
      if(btn.id==='follow')this.track(!this.follow);
    });
    new ResizeObserver(()=>{
      if(this.el.hidden)return;
      document.documentElement.style.setProperty('--profile-height',this.el.offsetHeight+'px');
      this.paint();
    }).observe(this.el);
  }
  show(path,distance){
    this.path=path;
    this.follow=false;
    const total=path.total;
    this.marks=evidence(path);
    const modes=[['stops','Stops'],['posts','Signals'],['grades','Grades']].filter(([key])=>this.marks[key].length);
    this.el.innerHTML=`<div class="routeStep">
        <button data-jump="-1" aria-label="Previous point" title="Previous point [">${icon('left')}</button>
        <button id="openPoint"><span></span>${icon('right')}</button>
        <select id="steps" aria-label="Step between">${modes.map(([k,label])=>'<option value="'+k+'">'+label+' · '+this.marks[k].length+'</option>').join('')}</select>
        <button data-jump="1" aria-label="Next point" title="Next point ]">${icon('right')}</button></div>
      <div class="profileTop">
        <b id="pointAt" class="mono"></b><button id="speedAt" title="Section reference. Open the link for sources and limits."></button><span id="gradeAt"></span><span id="heightAt"></span>
        <button id="follow" title="Move the camera with the distance cursor" aria-pressed="false">${icon('target')}Follow</button>
      </div>
      <div class="plot">
        <canvas aria-hidden="true"></canvas>
        <input aria-label="Distance along the route in metres" type="range" min="0" max="${total}" step="1" value="${distance}">
      </div>
      <div class="row plotAxis"><span>0 km</span><span id="context"></span><span>${km(total)}</span></div>`;
    this.slider=this.el.querySelector('input');
    this.setMode(path.t?'stops':this.marks.grades.length?'grades':this.marks.posts.length?'posts':'stops');
    this.el.hidden=false;
    document.body.classList.add('route');
    this.samples=[];
    const n=clamp(Math.round(total/80),40,1100);
    for(let i=0;i<=n;i++){
      const m=total*i/n;
      const {p}=atDistance(path,m);
      this.samples.push(this.v.geo.height(p[0],p[1]));
    }
    this.move(distance,false);
  }
  setMode(mode){
    this.mode=this.marks[mode]?.length?mode:'stops';
    this.el.querySelector('#steps').value=this.mode;
  }
  step(direction){
    const item=stepAt(this.marks[this.mode],this.m,direction);
    if(item)this.move(item.at,true,true);
  }
  track(mode=true,focus=true) {
    this.follow=mode;
    const b=this.el.querySelector('#follow');
    b.setAttribute('aria-pressed',mode);
    b.classList.toggle('active',mode);
    if(mode&&focus)this.move(this.m,true,true);
  }
  move(m,focus=false,animate=false){
    const path=this.path;
    if(!path)return;
    const metres=clamp(Math.round(m),0,path.total);
    this.m=metres;
    this.slider.value=metres;
    const {leg,p}=atDistance(path,metres);
    const {call,grade,post,block,radius}=atPoint(path,this.marks,leg,metres);
    const slope=grade?.grade;
    this.leg=leg;
    const {l,rev}=leg;
    const stations=this.v.net.stations;
    const a=stations.get(rev?l.b:l.a),b=stations.get(rev?l.a:l.b);
    this.point=call?.s||leg.l;
    let title=call?call.s.name+(call.arr==null?'':' · '+time(call===path.calls.at(-1)?call.arr:call.dep)):a.name+' → '+b.name;
    if(post&&this.mode==='posts'){
      title=post.item.kind+' · '+chainage(post.item.chain);
      this.point=post.item;
    }
    const point=this.el.querySelector('#openPoint');
    point.querySelector('span').textContent=title;
    point.title=title+' · Open details';
    for(const button of this.el.querySelectorAll('[data-jump]')){
      const d=+button.dataset.jump;
      const dst=stepAt(this.marks[this.mode],metres,d);
      button.disabled=!dst;
      button.title=(d===1?'Next':'Previous')+(dst?' · '+(dst.s?.name||dst.item?.kind||'Grade')+' · '+km(dst.at):'')+(d===1?' ]':' [');
    }
    this.onmove?.(call?.at,focus);
    this.v.cursor=p;
    this.el.querySelector('#pointAt').textContent=km(metres);
    this.el.querySelector('#speedAt').textContent=l.road?.speed?'Max '+limitLabel(l.road):'Speed unknown';
    this.el.querySelector('#heightAt').textContent='~'+Math.round(this.v.geo.height(p[0],p[1]))+' m surface';
    this.el.querySelector('#gradeAt').textContent=slope==null?'Grade unknown':(slope>0?'+':'')+slope+'‰ rail';
    const status=[];
    if(l.evidence!=='osm')status.push('Estimated alignment');
    if(block)status.push('Block '+block.metres+' m · '+chainage(block.a)+' → '+chainage(block.b));
    if(radius)status.push('Radius ~'+Math.round(radius)+' m');
    if(!status.length)status.push('Surface estimate · published grades in colour');
    this.el.querySelector('#context').textContent=status.join(' · ');
    this.slider.setAttribute('aria-valuetext',title+' · '+km(metres)+' of '+km(path.total));
    if(focus){
      const heading=p[2];
      const yaw=Math.atan2(-Math.cos(heading),-Math.sin(heading))+.46;
      const d=animate?335:clamp(this.v.pose.d,95,1900);
      this.v.jump(p,d,yaw,.51,animate);
    }else this.v.invalidate();
    this.paint();
  }
  paint(){
    if(!this.path||this.el.hidden)return;
    const plot=this.el.querySelector('canvas'),dpr=Math.min(devicePixelRatio,2);
    const w=plot.clientWidth,h=plot.clientHeight;
    if(!w||!h)return;
    plot.width=w*dpr;plot.height=h*dpr;
    const c=plot.getContext('2d');c.scale(dpr,dpr);
    const values=this.samples,lo=Math.min(...values),hi=Math.max(...values);
    const y=n=>h-12-(h-19)*(n-lo)/Math.max(hi-lo,8);
    const x=m=>w*m/this.path.total;
    c.lineWidth=1;c.strokeStyle='#e2e8e4';
    for(let i=1;i<4;i++){c.beginPath();c.moveTo(i*w/4,2);c.lineTo(i*w/4,h-4);c.stroke();}
    c.beginPath();
    for(let i=0;i<values.length;i++)c.lineTo(i*w/(values.length-1),y(values[i]));
    c.strokeStyle='#56635f';c.lineWidth=1.6;c.stroke();
    c.lineTo(w,h-6);c.lineTo(0,h-6);c.closePath();c.fillStyle='#74877b25';c.fill();
    for(const {from:a,to:b,grade} of this.marks.grades){
      c.fillStyle=grade>0?'#ab7151':'#427d81';c.fillRect(x(a),h-5,Math.max(1,x(b-a)),5);
    }
    if(this.mode==='posts')for(const post of this.marks.posts){
      c.fillStyle='#ab692e';c.fillRect(x(post.at)-1,h-16,2,14);
    }
    if(this.path.t){
      for(const stop of this.path.calls){
        c.beginPath();c.arc(x(stop.at),h-8,2,0,Math.PI*2);c.fillStyle='#313d3a';c.fill();
      }
    }
    const offset=this.m/this.path.total*(values.length-1);
    const v=mix(values[Math.floor(offset)],values[Math.ceil(offset)],offset%1);
    const u=clamp(x(this.m),1,w-1);
    c.beginPath();c.strokeStyle='#c44828';c.moveTo(u,0);c.lineTo(u,h);c.stroke();
    c.beginPath();c.arc(u,y(v),4,0,Math.PI*2);c.fillStyle='#c44828';c.fill();c.strokeStyle='white';c.stroke();
  }
  close(){
    this.el.hidden=true;this.path=null;this.marks=null;
    document.body.classList.remove('route');
  }
}

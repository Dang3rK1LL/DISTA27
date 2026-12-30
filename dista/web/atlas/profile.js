import {atDistance,clamp,mix} from './geography.js';
import {icon} from './icons.js';

const km=m=>(m/1000).toFixed(2)+' km';
function gradeAt(leg,m) {
  const local=leg.rev?leg.end-m:m-leg.start;
  const interval=leg.l.road?.slopes.find(([a,b])=>a<=local&&local<b);
  if(!interval)return null;
  return (leg.rev?-1:1)*interval[2];
}

// A cursor along the displayed route, completely independent of clock time.
export class Profile {
  constructor(view,element) {
    this.v=view;this.el=element;
    this.el.addEventListener('input',e=>{
      if(e.target.type==='range')this.move(+e.target.value,this.follow);
    });
    this.el.addEventListener('click',e=>{
      const btn=e.target.closest('button');
      if(!btn)return;
      if(btn.dataset.jump){
        const direction=Number(btn.dataset.jump);
        const stops=this.path.calls;
        const at=direction===1?stops.find(s=>s.at>this.m+1):stops.findLast(s=>s.at<this.m-1);
        this.move(at?.at??this.m,true,true);
      }
      if(btn.id==='follow')this.track(!this.follow);
    });
    new ResizeObserver(()=>this.paint()).observe(this.el);
  }
  show(path,distance){
    this.path=path;
    this.follow=false;
    const total=path.total;
    this.el.innerHTML=`<div class="profileTop">
        <b id="pointAt" class="mono"></b><span id="heightAt"></span><span id="gradeAt"></span>
        <button id="follow" title="Move the camera with the distance cursor" aria-pressed="false">${icon('target')}Follow</button>
      </div>
      <div class="plot">
        <canvas aria-hidden="true"></canvas>
        <input aria-label="Distance along the route in metres" type="range" min="0" max="${total}" step="1" value="${distance}">
      </div>
      <div class="row plotAxis"><span>0 km</span><span>Surface estimate · signed rail grades where published</span><span>${km(total)}</span></div>`;
    this.slider=this.el.querySelector('input');
    this.el.hidden=false;
    document.body.classList.add('route');
    this.samples=[];
    this.grades=[];
    for(const leg of path.legs){
      const road=leg.l.road;
      if(!road)continue;
      for(const [a,b,g] of road.slopes){
        this.grades.push(leg.rev?[leg.end-b,leg.end-a,-g]:[leg.start+a,leg.start+b,g]);
      }
    }
    const n=clamp(Math.round(total/80),40,1100);
    for(let i=0;i<=n;i++){
      const m=total*i/n;
      const {p}=atDistance(path,m);
      this.samples.push(this.v.geo.height(p[0],p[1]));
    }
    this.move(distance,false);
  }
  track(mode=true) {
    this.follow=mode;
    const b=this.el.querySelector('#follow');
    b.setAttribute('aria-pressed',mode);
    b.classList.toggle('active',mode);
    if(mode)this.move(this.m,true,true);
  }
  move(m,focus=false,animate=false){
    const path=this.path;
    if(!path)return;
    const metres=clamp(Math.round(m),0,path.total);
    this.m=metres;
    this.slider.value=metres;
    const {leg,p}=atDistance(path,metres),slope=gradeAt(leg,metres);
    this.v.cursor=p;
    this.el.querySelector('#pointAt').textContent=km(metres);
    this.el.querySelector('#heightAt').textContent='~'+Math.round(this.v.geo.height(p[0],p[1]))+' m surface';
    this.el.querySelector('#gradeAt').textContent=slope==null?'Grade unknown':(slope>0?'+':'')+slope+'‰ rail';
    this.slider.setAttribute('aria-valuetext',km(metres)+' of '+km(path.total));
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
    for(const [a,b,grade] of this.grades){
      c.fillStyle=grade>0?'#ab7151':'#427d81';c.fillRect(x(a),h-5,Math.max(1,x(b-a)),5);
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
    this.el.hidden=true;this.path=null;
    document.body.classList.remove('route');
  }
}

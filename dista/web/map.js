// Local cartography. The static map is cached separately from the train layer.
const keyFor = (a,b) => a < b ? a + '|' + b : b + '|' + a;
const delayColor = s => s > 300 ? '#c94432' : s > 60 ? '#d98820' : '#353a3c';
const places = [
  'Budapest-Nyugati','Debrecen','Szeged','Pécs','Győr','Miskolc-Tiszai','Szombathely',
  'Nyíregyháza','Székesfehérvár','Szolnok','Kecskemét','Békéscsaba','Veszprém',
  'Sopron','Kaposvár','Zalaegerszeg','Nagykanizsa','Eger','Siófok','Tatabánya',
  'Dunaújváros','Szekszárd','Baja','Balassagyarmat','Záhony','Keszthely','Csorna',
  'Hatvan','Tokaj','Szentes','Mátészalka','Sátoraljaújhely','Pápa','Komárom','Vác'
];

class Atlas {
  constructor(canvas, callbacks) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.bg = document.createElement('canvas');
    this.layer = 'delay';
    this.select = callbacks;
    this.zoom = 1;
    this.offset = [0,0];
    this.hits = [];
    this.pointers = new Map();
    this.bind();
    new ResizeObserver(() => this.redraw()).observe(canvas);
    document.fonts.ready.then(() => this.redraw());
  }

  load(data, land) {
    this.land = land;
    this.stops = data.stops;
    this.edges = new Map();
    this.rank = {};
    for (const [a,b,length,tracks,basis,evidence,points,section,following,line,tariff,raw,road,documented,trackSource] of data.links) {
      let d = [0];
      points.slice(1).forEach(([x,y],i) =>
        d.push(d[i]+Math.hypot((x-points[i][0])*.68,y-points[i][1])));
      this.edges.set(keyFor(a,b), {a,b,length,tracks,basis,evidence,points,d,section,following,line,tariff,raw,road,documented,trackSource});
      for (const k of [a,b]) this.rank[k] = (this.rank[k] || 0) + 1;
    }
    const priority = k => {
      const index = places.indexOf(this.stops[k][0]);
      return index < 0 ? 100 - this.rank[k] : index;
    };
    this.keys = Object.keys(this.stops).sort((a,b) => priority(a) - priority(b));
    this.active = [];
    this.selected = this.station = this.section = null;
    this.rules = [];
    this.fit();
  }

  // Local equirectangular view centred on the Hungarian service area.
  xy([lon,lat]) {
    return [this.w/2 + this.offset[0] + (lon-19.43)*.68*this.scale,
            this.h/2 + this.offset[1] + (47.16-lat)*this.scale];
  }
  point(k) { const [,x,y] = this.stops[k]; return this.xy([x,y]); }
  fit() { this.offset = [0,0]; this.zoom = 1; this.redraw(); }
  fitLinks(links) {
    if(!links.length) return;
    if(!this.canvas.clientWidth) {this.pendingFit=links;return;}
    if(this.w!==this.canvas.clientWidth || this.h!==this.canvas.clientHeight)this.redraw();
    let left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity;
    for (const l of links) for (const [x,y] of l.points) {
      left=Math.min(left,x);right=Math.max(right,x);
      top=Math.min(top,y);bottom=Math.max(bottom,y);
    }
    this.scale=this.unit*(this.zoom=Math.min(65,Math.max(1,Math.min(
      (this.w-110)/(.68*(right-left)*this.unit||1),(this.h-150)/((bottom-top)*this.unit||1)))));
    this.offset=[(19.43-(left+right)/2)*.68*this.scale,((top+bottom)/2-47.16)*this.scale];
    this.redraw();
  }
  focus(k,zoom=4) {
    this.zoom = zoom;
    this.offset = [0,0];
    this.scale = this.unit * zoom;
    const [x,y] = this.point(k);
    this.offset = [this.w/2-x,this.h/2-y];
    this.redraw();
  }
  magnify(factor,x=this.w/2,y=this.h/2) {
    const next = Math.max(.8,Math.min(65,this.zoom*factor));
    const r = next/this.zoom;
    this.offset = this.offset.map((v,i) => v*r+(1-r)*(i ? y-this.h/2 : x-this.w/2));
    this.zoom = next;
    this.redraw();
  }
  path(ctx, points) {
    ctx.beginPath();
    for (let i=0;i<points.length;i++) {
      const [x,y] = this.xy(points[i]);
      if (i) ctx.lineTo(x,y); else ctx.moveTo(x,y);
    }
  }
  redraw() {
    if (!this.land || !this.canvas.clientWidth) return;
    const oldUnit=this.unit;
    this.w = this.canvas.clientWidth;
    this.h = this.canvas.clientHeight;
    this.unit = Math.max(1,Math.min((this.w-48)/4.96,(this.h-102)/3.03));
    if (oldUnit && this.unit!==oldUnit) this.offset=this.offset.map(v=>v*this.unit/oldUnit);
    if (this.pendingFit) {
      const links=this.pendingFit;this.pendingFit=null;
      return this.fitLinks(links);
    }
    this.scale = this.unit*this.zoom;
    const res = Math.min(2,window.devicePixelRatio || 1);
    for (const el of [this.bg,this.canvas]) {
      el.width = Math.round(this.w*res); el.height = Math.round(this.h*res);
      el.getContext('2d').setTransform(res,0,0,res,0,0);
    }
    const ctx = this.bg.getContext('2d');
    ctx.fillStyle = '#ebedec'; ctx.fillRect(0,0,this.w,this.h);
    ctx.strokeStyle = '#d1d4d4'; ctx.lineWidth = .8;
    this.land.borders.forEach(p => { this.path(ctx,p); ctx.stroke(); });
    this.path(ctx,this.land.hungary);
    ctx.fillStyle = '#fdfdfb'; ctx.fill();
    ctx.strokeStyle = '#b7baba'; ctx.lineWidth = 1.4; ctx.stroke();
    ctx.fillStyle = '#cadce2'; ctx.strokeStyle = '#c9dde3';
    this.land.lakes.forEach(p => { this.path(ctx,p); ctx.fill(); });
    this.land.rivers.forEach(([rank,p]) => {
      this.path(ctx,p);
      ctx.lineWidth = (rank <= 2 ? 2.8 : 1.15)*Math.min(4,Math.sqrt(this.zoom)); ctx.stroke();
    });
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    if (this.w > 520 && this.zoom < 2.8) {
      ctx.font = '600 11px "Plex Sans"'; ctx.fillStyle = '#969c9d';
      for (const [lon,lat,label] of [[18.7,48.42,'S L O V A K I A'],[16.39,47.91,'A U S T R I A'],
        [22.17,46.74,'R O M A N I A'],[17.11,45.68,'C R O A T I A'],[20.3,45.73,'S E R B I A']])
        ctx.fillText(label,...this.xy([lon,lat]));
    }
    const capacity = this.layer === 'tracks', source = this.layer === 'source';
    ctx.lineJoin = ctx.lineCap = 'round';
    const width = Math.min(3.2,1.3+Math.log2(this.zoom)*.55);
    for (const l of this.edges.values()) {
      ctx.strokeStyle = capacity ? (l.documented?(l.documented===1?'#8a8f92':'#25282a'):'#aa6626') :
        this.layer==='blocks' && l.span ? blockColors[l.span.basis] :
        source ? (l.evidence === 'osm' ? '#3d4244' : l.evidence === 'shape' ? '#996322' : '#aaadaf') :
        l.tracks === 2 ? '#686e70' : '#a2a7a9';
      ctx.lineWidth = width*(l.tracks === 2 ? 1.28 : 1);
      this.path(ctx,l.points); ctx.stroke();
    }
    this.visibleStops = [];
    const boxes = [], labels = [];
    for (const k of this.keys) {
      const [x,y] = this.point(k);
      if (x < -5 || y < -5 || x > this.w+5 || y > this.h+5) continue;
      const name = this.stops[k][0], rank = places.indexOf(name);
      const major = rank >= 0;
      if (!major && this.zoom < 1.5 && this.rank[k] < 3) continue;
      const radius = major ? 3.5 : this.zoom > 3 ? 2.8 : 1.7;
      this.visibleStops.push({x,y,k});
      ctx.beginPath(); ctx.arc(x,y,radius,0,Math.PI*2);
      ctx.fillStyle = '#fff'; ctx.fill();
      ctx.strokeStyle = major ? '#202427' : '#676b6c'; ctx.lineWidth = major ? 1.7 : 1; ctx.stroke();
      if (major && rank > (this.w < 480 ? 7 : 17) && this.scale < 150) continue;
      if (!major && this.zoom < (this.rank[k] >= 3 ? 1.8 : 3.3)) continue;
      const capital = name === 'Budapest-Nyugati' && this.zoom < 3;
      const label = capital ? 'BUDAPEST' : this.zoom < 2 ? name.replace('-Tiszai','') : name;
      const font = capital ? '700 16px Barlow' : (major ? (this.w<480?'600 11px':'600 13px') : '400 12px')+' "Plex Sans"';
      ctx.font = font;
      let w = ctx.measureText(label).width+8;
      const options = [[0,-15],[0,16],[w/2+5,0],[-w/2-5,0]];
      for (const [dx,dy] of options) {
        const cx = x+dx, cy = y+dy;
        if (cx-w/2 < 0 || cx+w/2>this.w || cy<8 || cy>this.h-8) continue;
        if (boxes.some(([bx,by,bw])=>Math.abs(cx-bx)<(bw+w)/2 && Math.abs(cy-by)<18)) continue;
        boxes.push([cx,cy,w]);
        labels.push({cx,cy,font,label,major});
        break;
      }
    }
    this.labels=labels;
    this.draw();
  }

  // Move along a polyline by distance, keeping reverse journeys on the same link.
  locate({t,i,part}) {
    const a=t.calls[i][0], b=t.calls[i+1][0];
    const l=this.edges.get(keyFor(a,b));
    return this.along(l,a,part);
  }
  along(l,a,part) {
    const pos = (a === l.a ? part : 1-part)*l.d.at(-1);
    let j=1;
    while (j<l.d.length-1 && l.d[j]<pos) j++;
    const [x1,y1]=this.xy(l.points[j-1]), [x2,y2]=this.xy(l.points[j]);
    const f=(pos-l.d[j-1])/(l.d[j]-l.d[j-1] || 1);
    const angle=Math.atan2(y2-y1,x2-x1)+(a === l.a ? 0 : Math.PI);
    return {x:x1+f*(x2-x1),y:y1+f*(y2-y1),angle};
  }
  render(active,selected,station,rules,section) {
    Object.assign(this,{active,selected,station,rules,section});
    this.draw();
  }
  drawPosts(ctx,s) {
    if (this.zoom<4) return;
    for (const m of s.forward) {
      const j=s.distances.findIndex(x=>x>=m);
      const i=Math.max(0,j-1), link=s.links[i];
      const {x,y,angle}=this.along(link,s.nodes[i],(m-s.distances[i])/link.length);
      ctx.save();ctx.translate(x,y);ctx.rotate(angle);
      ctx.beginPath();ctx.moveTo(0,-7);ctx.lineTo(0,7);
      ctx.strokeStyle='white';ctx.lineWidth=5;ctx.stroke();
      ctx.strokeStyle='#191b1d';ctx.lineWidth=2;ctx.stroke();ctx.restore();
    }
  }
  draw() {
    if (!this.w) return;
    const ctx=this.ctx;
    ctx.drawImage(this.bg,0,0,this.w,this.h);
    ctx.lineJoin=ctx.lineCap='round';
    const selected = this.selected;
    if (this.section) {
      if (this.layer==='blocks') {
        ctx.strokeStyle='#363a3c';ctx.lineWidth=6;
        for (const l of this.section.span.links) {this.path(ctx,l.points);ctx.stroke();}
      }
      this.path(ctx,this.section.points);
      ctx.lineWidth=9;ctx.strokeStyle='#302f2e';ctx.stroke();
      ctx.lineWidth=4;ctx.strokeStyle='#ed6939';ctx.stroke();
      if (this.layer==='blocks') this.drawPosts(ctx,this.section.span);
    }
    if (selected) {
      for (let i=1;i<selected.calls.length;i++) {
        const l = this.edges.get(keyFor(selected.calls[i-1][0],selected.calls[i][0]));
        this.path(ctx,l.points);
        ctx.strokeStyle='#252829'; ctx.lineWidth=7; ctx.stroke();
        ctx.strokeStyle='#ed6939'; ctx.lineWidth=4; ctx.stroke();
      }
    }
    for (const r of this.rules) {
      this.path(ctx,this.edges.get(keyFor(r.a,r.b)).points);
      ctx.strokeStyle='#bc392b'; ctx.lineWidth=6;
      ctx.setLineDash([6,4]); ctx.stroke(); ctx.setLineDash([]);
    }
    this.hits=[];
    let focus;
    const spacing = this.zoom>3 ? 5 : this.w<550 ? 12 : 9;
    const occupied = new Set();
    for (const item of this.active) {
      if (this.layer!=='delay' && selected!==item.t) continue;
      const {x,y,angle}=this.locate(item);
      if (x<-10 || y<-10 || x>this.w+10 || y>this.h+10) continue;
      const grid=Math.round(x/spacing)+','+Math.round(y/spacing);
      if (selected===item.t) { focus={x,y,item}; continue; }
      if (occupied.has(grid)) continue;
      occupied.add(grid);
      this.hits.push({x,y,item});
      ctx.save(); ctx.translate(x,y); ctx.rotate(angle);
      const d = this.zoom < 1.6 ? (this.w<550 ? 2.8 : 3.8) : 5.7;
      ctx.fillStyle=delayColor(item.late);
      ctx.strokeStyle='white';ctx.lineWidth=1.3;
      ctx.beginPath();
      ctx.moveTo(d*1.35,0);ctx.lineTo(0,d);ctx.lineTo(-d,d*.8);
      ctx.lineTo(-d,-d*.8);ctx.lineTo(0,-d);ctx.closePath();
      ctx.fill();ctx.stroke();ctx.restore();
    }
    ctx.textAlign='center';ctx.textBaseline='middle';
    for (const {cx,cy,font,label,major} of this.labels) {
      if (focus && Math.abs(focus.x-cx)<84 && Math.abs(focus.y-cy)<40 && label!=='BUDAPEST') continue;
      const labelY=focus && label==='BUDAPEST' && Math.abs(focus.x-cx)<60 && Math.abs(focus.y-cy)<40 ? focus.y+19 : cy;
      ctx.font=font;ctx.strokeStyle='#fffffff0';ctx.lineWidth=3.5;ctx.strokeText(label,cx,labelY);
      ctx.fillStyle=major?'#222426':'#494e4f';ctx.fillText(label,cx,labelY);
    }
    if (this.station || focus) {
      const [x,y] = focus ? [focus.x,focus.y] : this.point(this.station);
      if (focus) this.hits.unshift(focus);
      ctx.beginPath();ctx.arc(x,y,7,0,Math.PI*2);ctx.fillStyle='#ed6939';ctx.fill();
      ctx.lineWidth=3;ctx.strokeStyle='#1c1f20';ctx.stroke();
      const label=focus ? selected.name.split(' ').slice(0,2).join(' ') : this.stops[this.station][0];
      ctx.font='600 13px "Plex Sans"';
      const w=ctx.measureText(label).width+20;
      const cx=x+(x+w+24>this.w?-1:1)*(w/2+15),cy=y+(y<98?25:-25);
      ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(cx,cy);ctx.lineWidth=1.8;ctx.stroke();
      ctx.beginPath();ctx.roundRect(cx-w/2,cy-13,w,26,4);
      ctx.fillStyle='#1c1f20';ctx.fill();ctx.fillStyle='#fff';ctx.fillText(label,cx,cy);
    }
  }
  hit(x,y) {
    let best=null, nearest=12;
    for (const p of [...this.hits,...this.visibleStops]) {
      const d=Math.hypot(x-p.x,y-p.y);
      if (d<nearest) {nearest=d;best=p;}
    }
    if (best) return best;
    nearest=5;
    for (const link of this.edges.values()) {
      for (let j=1;j<link.points.length;j++) {
        const [u,v]=this.xy(link.points[j-1]),[a,b]=this.xy(link.points[j]);
        const dx=a-u,dy=b-v;
        const t=Math.max(0,Math.min(1,((x-u)*dx+(y-v)*dy)/(dx*dx+dy*dy||1)));
        const distance=Math.hypot(x-u-t*dx,y-v-t*dy);
        if (distance<nearest) {nearest=distance;best={link};}
      }
    }
    return best;
  }
  bind() {
    const c=this.canvas, tip=document.querySelector('#tip');
    const pos=e=>{const r=c.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]};
    const dist=()=>{const [a,b]=this.pointers.values();return Math.hypot(a[0]-b[0],a[1]-b[1])};
    c.addEventListener('wheel',e=>{
      e.preventDefault(); tip.hidden=true;
      this.magnify(Math.exp(-Math.sign(e.deltaY)*.27),...pos(e));
    },{passive:false});
    c.onpointerdown=e=>{
      c.setPointerCapture(e.pointerId);
      this.pointers.set(e.pointerId,pos(e));this.dragged=this.pointers.size>1;
      tip.hidden=true;
    };
    c.onpointermove=e=>{
      const [x,y]=pos(e);
      if (this.pointers.has(e.pointerId)) {
        const [px,py]=this.pointers.get(e.pointerId);
        if (!this.dragged && Math.hypot(px-x,py-y)<3) return;
        this.dragged=true;
        const old=this.pointers.size===2 ? dist() : 0;
        this.pointers.set(e.pointerId,[x,y]);
        if (old) this.magnify(dist()/old,x,y);
        else {this.offset[0]+=x-px;this.offset[1]+=y-py;this.redraw();}
      } else if (this.visibleStops) {
        const match=this.hit(x,y);
        c.style.cursor=match?'pointer':'grab';
        tip.hidden=!match;
        if (!match) return;
        tip.textContent=match.item ? match.item.t.name+' → '+this.stops[match.item.t.calls.at(-1)[0]][0]
          : match.link ? this.stops[match.link.a][0]+' – '+this.stops[match.link.b][0] : this.stops[match.k][0];
        tip.style.left=Math.max(4,Math.min(this.w-tip.offsetWidth-5,x+12))+'px';
        tip.style.top=Math.max(6,y-tip.offsetHeight-9)+'px';
      }
    };
    c.onpointerleave=()=>tip.hidden=true;
    c.onpointercancel=e=>this.pointers.delete(e.pointerId);
    c.onpointerup=e=>{
      this.pointers.delete(e.pointerId);
      if (this.dragged || !this.visibleStops) return;
      const hit=this.hit(...pos(e));tip.hidden=true;
      if (hit) this.select(hit);
    };
    c.onkeydown=e=>{
      if (['+','=','-','Home'].includes(e.key)) {
        e.preventDefault();
        if (e.key==='Home') this.fit(); else this.magnify(e.key==='-'?.7:1.4);
      }
    };
  }
}

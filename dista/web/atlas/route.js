// Distances stay in the line table's coordinate system, independent of
// the chord lengths on the map. A reversed journey reads every interval
// from the other end and changes the sign of a published grade.
export const chainage=value=>Math.floor(value/100)+'+'+String(value%100).padStart(2,'0');
export const km=m=>(m/1000).toFixed(m>100000?1:2)+' km';
export function limitLabel(r){
  if(!r?.speed)return 'No maximum matched';
  const assumed=r.motor_speed||(r.rinf_speed&&r.line_speed&&r.rinf_speed!==r.line_speed);
  return r.speed+' km/h'+(assumed?' est.':'');
}

export function evidence(path){
  const grades=[],posts=[],blocks=[];
  for(const leg of path.legs){
    const {l,rev,start,end}=leg;
    for(const [a,b,g,source,url] of l.road?.slopes||[]){
      const from=rev?end-b:start+a,to=rev?end-a:start+b;
      grades.push({from,to,grade:rev?-g:g,at:Math.round((from+to)/2),source,url,leg});
    }
    const span=l.span;
    if(!span?.chainages?.length)continue;
    const origin=span.nodes.indexOf(rev?l.b:l.a);
    const target=span.nodes.indexOf(rev?l.a:l.b);
    if(origin<0||target<0)continue;
    const back=origin>target;
    if(back&&span.mirrored)continue;
    const limits=back?span.reverse:span.forward;
    const values=span.chainages[Number(back)];
    const zero=back?span.distances.at(-1)-span.distances[origin]:span.distances[origin];
    for(let i=0;i<limits.length;i++){
      const chain=values[i];
      if(chain==null)continue;
      const at=start+limits[i]-zero;
      if(i&&values[i-1]!=null&&span.basis==='posts'){
        // Keep the full documented block length when a passenger halt
        // divides it into two timetable links.
        const metres=limits[i]-limits[i-1];
        const from=Math.max(start,at-metres),to=Math.min(end,at);
        if(to>from)blocks.push({from,to,metres,a:values[i-1],b:chain});
      }
      if(at<start||at>end)continue;
      const m=back?span.distances.at(-1)-limits[i]:limits[i];
      const item=span.marks.find(v=>v.chain===chain&&v.m===m);
      if(item&&posts.at(-1)?.item!==item)posts.push({at,item,leg});
    }
  }
  grades.sort((a,b)=>a.at-b.at);
  return {grades,posts,blocks,stops:path.calls};
}

export function atPoint(path,marks,leg,m){
  const {l,rev,start,end}=leg;
  const local=rev?end-m:m-start;
  // A true zero is stored as unknown curvature in the drawing profile.
  const samples=l.road?.radii||[];
  const radius=samples[Math.round(local/l.metres*(samples.length-1))]||null;
  const inside=v=>v.from<=m&&m<v.to;
  const grade=marks.grades.find(inside);
  const block=marks.blocks.find(inside);
  const post=marks.posts.find(q=>q.at===m);
  const call=path.calls.find(q=>q.at===m);
  return {grade,block,post,call,radius};
}

export function stepAt(stops,m,dir){
  return dir>0?stops.find(s=>s.at>m):stops.findLast(s=>s.at<m);
}

// Read one signal span from the chosen end. A null length is the first mark,
// and only surveyed posts or station limits give a length without an estimate.
export function spanMarks(span,backward){
  const limits=backward?span.reverse:span.forward;
  if(span.mirrored&&backward||!limits?.length||!span.chainages?.length)return [];
  const chain=span.chainages[Number(backward)];
  return limits.map((limit,i)=>{
    const m=backward?span.distances.at(-1)-limit:limit;
    return {
      chain:chain[i],post:span.marks.find(q=>q.chain===chain[i]&&q.m===m),
      length:i?limit-limits[i-1]:null,
      estimated:Boolean(i)&&(chain[i-1]==null||chain[i]==null||!['posts','station'].includes(span.basis))
    };
  });
}

export function linkGrades(l,backward){
  return (l.road?.slopes||[]).map(([from,to,grade,ref,url])=>({
    from:backward?l.metres-to:from,to:backward?l.metres-from:to,
    grade:backward?-grade:grade,ref,url
  })).sort((a,b)=>a.from-b.from);
}

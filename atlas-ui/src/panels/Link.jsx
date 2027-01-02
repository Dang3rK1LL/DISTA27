import {ArrowUpDown} from 'lucide-react';
import {alongLink,lineName,trackName} from '@map/features.js';
import {chainage,km,limitLabel,linkGrades,spanMarks} from '@map/route.js';
import {inspect,map,move,place,reverseLink,useAtlas} from '@/atlas';
import {fmt} from '@/format';
import {Facts,Header,IconButton,Note,Row,Scroll,Section,Source} from '@/parts';
import {TunnelRow} from './Station';

export function SignalSpan({span,backward}){
  const marks=spanMarks(span,backward);
  const start=place(span.nodes.at(backward?-1:0)),end=place(span.nodes.at(backward?0:-1));
  const refs=span.references?.length?span.references:[[span.source,span.url]];
  return <Section title="Signal span">
    <Note>{start} to {end}</Note>
    {marks.length?<ol className="my-2">{marks.map(({chain,post,length,estimated},i)=><li key={i}>
      {length!=null&&<div className="ml-[6px] flex h-9 items-center border-l-2 border-chainage/30 pl-[18px] text-[13px] text-muted-foreground">{fmt(length)} m{estimated?' est.':''}</div>}
      {post?<button type="button" onClick={()=>inspect(post)} className="-mx-2 flex min-h-8 w-[calc(100%+1rem)] items-center gap-3 rounded-md px-2 text-left text-sm outline-none transition-colors duration-100 hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring">
        <i className="mx-[1.5px] size-[11px] shrink-0 rotate-45 border-2 border-chainage bg-background" aria-hidden="true"/>
        <b className="font-semibold">{chainage(chain)}</b><span className="text-[13px] text-muted-foreground">{post.kind}</span></button>:
        <Note className="my-0 pl-7">Undocumented boundary</Note>}
    </li>)}</ol>:<Note>{span.mirrored&&backward?'No published block sequence in this direction.':
      (span.basis==='station'?'Only the spacing between stations is known.':'Individual signals are undocumented here.')+' No intermediate posts are placed from the spacing assumption.'}</Note>}
    {refs.map(([title,url],i)=><Source key={i} url={url}>{title}</Source>)}
  </Section>;
}

const drawing={osm:'OpenStreetMap',shape:'GTFS fragment',chord:'Straight estimate',direct:'Straight estimate'};
export function Link({l}){
  const path=useAtlas(s=>s.path),reverse=useAtlas(s=>s.reverse);
  const [a,b]=path.calls.map(c=>c.s),r=l.road||{},tunnels=alongLink(map.geo,l),grades=linkGrades(l,reverse);
  const radii=(r.radii||[]).filter(n=>n>0),refs=new Map(grades.map(g=>[g.url,g.ref]));
  const estimated=r.motor_speed||(r.rinf_speed&&r.line_speed&&r.rinf_speed!==r.line_speed);
  const {nodes}=l.span;
  return <>
    <Header title={<><span className="block">{a.name}</span><span className="block">{b.name}</span></>}
      action={<IconButton label="Reverse direction" className="mt-px shrink-0" onClick={reverseLink}><ArrowUpDown/></IconButton>}>
      {lineName(l)}, {trackName(l)}, {km(l.metres)} {l.tariff?'tariff distance':'estimated distance'}</Header>
    <Scroll className="border-t pt-3">
      <Section title="Permitted speeds">
        {r.speed?<Facts rows={[r.line_speed&&[r.motor_speed?'Locomotive':'Line maximum',r.line_speed+' km/h'],
          r.motor_speed&&['Motor coach',r.motor_speed+' km/h'],r.rinf_speed&&['ERA section',r.rinf_speed+' km/h'],
          estimated&&['Profile estimate',limitLabel(r)]]}/>:null}
        <Note>{r.speed?'Local restrictions may be lower.'+(estimated?' The model uses the lower figure.':''):'No matched speed. The timetable supplies no limit.'}</Note>
        {r.speed_source&&<Source url={r.speed_url}>{r.speed_source}</Source>}
        {r.reference&&<Source url={r.era_record?'https://zenodo.org/records/'+r.era_record:''}>ERA {r.reference}</Source>}
      </Section>
      {tunnels.length>0&&<Section title="Railway tunnels">{tunnels.map(t=><TunnelRow key={t.id} t={t}/>)}</Section>}
      <SignalSpan span={l.span} backward={nodes.indexOf(a.id)>nodes.indexOf(b.id)}/>
      <Section title="Gradients and curves">
        {grades.length?<><Note>Signed gradients in this direction, measured from {a.name}.</Note>
          {grades.map((g,i)=><Row key={i} className="min-h-8 py-1" onClick={()=>move((g.from+g.to)/2,{focus:true,animate:true})}>
            <b className={'w-16 font-semibold '+(g.grade>0?'text-[#9a4722]':g.grade<0?'text-[#17688a]':'')}>{g.grade>0?'+':''}{g.grade}‰</b>
            <span className="flex-1 text-[13px] text-muted-foreground">{fmt(g.from)} to {fmt(g.to)} m</span></Row>)}
          {[...refs].map(([url,ref])=><Source key={url} url={url}>{ref}</Source>)}</>:<Note>No signed gradient intervals on this link.</Note>}
        {(r.interval||radii.length>0)&&<Facts rows={[r.interval&&['Peak rise and fall',(reverse?r.fall:r.rise)+'‰, '+(reverse?r.rise:r.fall)+'‰'],
          radii.length>0&&['Smallest estimated radius',fmt(Math.round(Math.min(...radii)))+' m']]}/>}
        {r.interval&&<Note>{r.interval}, {r.annex}</Note>}
      </Section>
      <Section title="Track evidence">
        <Facts rows={[['Route drawing',drawing[l.evidence]||'Estimated'],['Track count',trackName(l)]]}/>
        <Note>{l.trackSource||'Inferred from network or timetable'}. {l.tariff||'Distance estimated'}</Note>
      </Section>
      <Section title="Stations">
        <Row title={a.name} note="Start of link" onClick={()=>inspect(a)}/>
        <Row title={b.name} note="End of link" onClick={()=>inspect(b)}/>
      </Section>
    </Scroll>
  </>;
}

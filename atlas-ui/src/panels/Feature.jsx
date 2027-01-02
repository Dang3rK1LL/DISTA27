import {Crosshair} from 'lucide-react';
import {bridgeName,lineName,nearbyLinks,railName,roadKind,tableName} from '@map/features.js';
import {chainage} from '@map/route.js';
import {signalTitle} from '@map/overlay.js';
import {Button} from '@/components/ui/button';
import {closeup,inspect,map,place} from '@/atlas';
import {capital,coord,fmt,mapCoord,words} from '@/format';
import {Facts,Header,Note,Osm,Row,Scroll,Section,Source} from '@/parts';
import {SignalSpan} from './Link';
import {RailRow} from './Station';

const way=id=>map.geo.ways.get(id);
const Body=({children})=><Scroll className="border-t pt-3">{children}</Scroll>;

export function Tunnel({t}){
  const r=t.record,height=r&&(r.height_min_m===r.height_max_m?r.height_min_m.toFixed(2):r.height_min_m.toFixed(2)+' to '+r.height_max_m.toFixed(2))+' m';
  const disagrees=r&&Math.abs(t.metres-r.length_m)>Math.max(4,r.length_m*.08);
  return <>
    <Header title={t.title}>Tunnel{t.line?' on line '+t.line:''}, {r?.section||'mapped underground alignment'}</Header>
    <Body>
      {r&&<Section title="Infrastructure register">
        <Facts rows={[['Length',r.length_m+' m'],['Chainage',chainage(r.start_m)+' to '+chainage(r.end_m)],['Height above rail',height]]}/>
        {Math.abs(r.end_m-r.start_m-r.length_m)>1&&<Note>The published length differs from the chainage difference. Both are shown as listed.</Note>}
        <Source url="https://vpe.kti.hu/wp-content/uploads/2026/04/husz-2025-2026-10b-sz-modositas-2.zip">VPE 2025/26, 10B annex 2.4.4, p. 1</Source>
        {t.id===8074705&&<><Note>Two tracks share one horseshoe bore. MÁV gives 360.80 m. The network statement rounds it to 361 m.</Note>
          <Source url="https://beszerzes.mavcsoport.hu/sites/default/files/upload/public-procurement/document/public/szerzodes_kis_gellerthegy.pdf#page=19">MÁV, Déli engineering brief, p. 19</Source></>}
      </Section>}
      <Section title="Map geometry">
        <Facts rows={[t.portals.length===2?['Mapped path',Math.round(t.metres)+' m est.']:['Mapped openings',t.portals.length]]}/>
        <Note>The dashed line follows the underground track. Portal shapes, wall details and ground height are illustrative.{disagrees?' Mapped endpoints disagree with the published length. Treat these portal positions as approximate.':''}</Note>
        {t.ways.map(id=><Osm key={id} id={id}/>)}
        {r&&<Source url="https://zenodo.org/records/24899606">ERA {r.era_tunnel_ids}</Source>}
      </Section>
    </Body>
  </>;
}

const closed={construction:'Under construction',abandoned:'Abandoned',disused:'Disused',
  proposed:'Proposed',razed:'Removed',demolished:'Demolished',dismantled:'Dismantled'};
function TrackEnd({end}){
  const buffer=end.kind==='buffer_stop';
  return <Section title={buffer?'Buffer stop':'Mapped track end'}>
    <Note>{mapCoord(end.p)}</Note><Osm kind="node" id={end.node}/>
    {end.connections.map(([kind,id])=>{
      const table=map.geo.byTable.get(id);
      return table?<Row key={id} title={tableName(table)} note={'OpenStreetMap way '+id} onClick={()=>inspect(table)}/>:
        <Source key={id} url={'https://www.openstreetmap.org/way/'+id}>{closed[kind]||kind}, way {id}</Source>;
    })}
    {!end.connections.length&&!buffer&&<Note>The mapped track ends here. No onward connection was inferred.</Note>}
  </Section>;
}
function Deck({l}){
  const below=l.deck[3].map(way);
  return <Section title="Bridge">
    {l.danube&&<><Facts rows={[['Support spacing','49.26 + 4 × 98.52 + 49.26 m']]}/>
      <Note>Three steel structures are shown. The January 2026 map marks the northern track as disused, so only two carry mapped tracks.</Note>
      <Source url="https://gleisbild.hu/images/2021/02/004aTakacs-Peter_eloadas_tp_02_23.pdf#page=8">Construction design, pp. 8–9</Source>
      <Source url="https://kereso-core.kozbeszerzes.hu/data/dokumentumtar/38540/9d1ec554-56f9-42a1-a4f0-ad2eba14c863.pdf#page=3">Crossing layout, p. 3</Source></>}
    <Note>Deck height, approaches and supports are estimates for the 3D view. They do not determine train speed or gradient.</Note>
    {below.map(t=><RailRow key={t.id} t={t} note={'Below this bridge, way '+t.id}/>)}
  </Section>;
}
export function Track({l}){
  const platform=l.type==='platform',related=nearbyLinks(map.net,l);
  const ferencvaros=l.revision?.includes('ferencvaros')||[1026752733,1027041400,131174470].includes(l.id);
  return <>
    <Header title={railName(l)}>Mapped {platform?'platform':'track'}, OpenStreetMap way {l.id}</Header>
    <Body>
      <Section title={platform?'Platform':'Track'}>
        <Facts rows={[[platform?'Outline length':'Mapped length',Math.round(l.length)+' m est.'],
          ...platform?[]:[l.ref&&['Reference',l.ref],l.service&&['Use',capital(words(l.service))],
            ['Gauge',l.gauge?l.gauge+' mm':'Unknown'],['Electrification',l.power?capital(words(l.power)):'Unknown'],
            l.posted&&['Mapped speed tag',l.posted+(/^\d+$/.test(l.posted)?' km/h':'')],
            l.buffers&&['Buffer stops',l.buffers===3?'2 mapped':'1 mapped']]]}/>
        <Note>{platform?'The timetable does not assign a service to this particular platform.':'A map tag describes an individual piece of track. Operational speeds and signal spans come from separate line references.'}</Note>
        {l.revision&&<Note>{ferencvaros?'Switch 733 uses the 4 April 2026 OSM correction.':'The Csengele station section uses revised OSM geometry from autumn 2026.'} Timetable distances are unchanged.</Note>}
        {l.uncertain&&<Note>The lines cross on the map. Their vertical order and physical connection are unverified.</Note>}
        <Osm id={l.id}/>
      </Section>
      {l.deck&&<Deck l={l}/>}
      {(l.railAbove||l.overpasses)&&<Section title="Above this track">
        {l.railAbove?.map(t=><RailRow key={t.id} t={t} note={'Railway, way '+t.id}/>)}
        {l.overpasses?.map(t=><Row key={t.id} title={bridgeName(t)} note={roadKind(t)+', way '+t.id} onClick={()=>inspect(t)}/>)}</Section>}
      {l.ends?.map(end=><TrackEnd key={end.node} end={end}/>)}
      {related.length>0&&<Section title="Nearby timetable links">
        <Note>Proximity does not establish a train’s assigned track.</Note>
        {related.map(q=><Row key={q.id} title={place(q.a)+' – '+place(q.b)} note={lineName(q)} onClick={()=>inspect(q)}/>)}</Section>}
    </Body>
  </>;
}

export function Crossing({t}){
  const bridge=t.type==='overpass',kind=bridge?roadKind(t):'Level crossing';
  return <>
    <Header title={bridge?bridgeName(t):kind}>{bridge?'Above the railway':'At rail level'}, {mapCoord(t.p)}</Header>
    <Body>
      <Section title={bridge?'Bridge':'Crossing'}>
        <Facts rows={bridge?[['Mapped segment',Math.round(t.length)+' m est.'],['Type',kind]]:[['Map tag',capital(words(t.kind))]]}/>
        <Note>{bridge?'A mapped bridge crosses the railway here. Street connections follow the map. Heights, approach slopes, widths and supports are illustrative.':
          'The road and rail share a crossing node. Its surface is illustrative. Barrier positions and operating rules are unknown.'}</Note>
        {t.id===60255961&&<><Note>The station instructions identify the Márvány utca overpass by points 48 and 34.</Note>
          <Source url="https://www.mavcsoport.hu/sites/default/files/upload/page/budapest-deli_0.pdf#page=16">MÁV, Budapest-Déli, p. 16</Source></>}
        {bridge?<Osm id={t.id}/>:<><Osm kind="node" id={t.id}/><Osm id={t.road}/></>}
      </Section>
      {t.ends&&<Section title="Bridge ends">{t.ends.map(e=><div key={e.node+'/'+e.side}>
        <Note>{e.kind==='unresolved'?'No connecting street is mapped at this end.':`This end meets a mapped ${words(e.kind)}.`}</Note>
        <Osm kind="node" id={e.node}/>{e.way&&<Osm id={e.way}/>}</div>)}</Section>}
      <Section title="Mapped railway segments">{(bridge?t.below:t.rails).map(id=><RailRow key={id} t={way(id)}/>)}</Section>
    </Body>
  </>;
}

export function Table({t}){
  return <>
    <Header title={tableName(t)}>Mapped yard equipment, {mapCoord(t.p)}</Header>
    <Body>
      <Section title="How it works">
        <Note>{t.kind==='turntable'?'A short bridge rotates to line up with one of the radial tracks.':'A sliding bridge carries vehicles sideways between parallel tracks.'} The pit outline is mapped. The bridge position and details are illustrative. No through route is assumed.</Note>
        <Osm id={t.id}/>
      </Section>
      <Section title="Mapped track ends" aside={fmt(t.connections.length)}>
        {t.connections.map(e=><RailRow key={e.node+'/'+e.way} t={way(e.way)} note={'Node '+e.node}/>)}
        {!t.connections.length&&<Note>No mapped track ends share the outline.</Note>}
      </Section>
    </Body>
  </>;
}

export function Signal({s}){
  return <>
    <Header title={s.ref?'Signal '+s.ref:'Signal point'}>{capital(signalTitle(s))}</Header>
    <div className="shrink-0 border-b px-5 pb-3 phone:px-4"><Button variant="outline" size="sm" onClick={closeup}><Crosshair data-icon="inline-start"/>Look closer</Button></div>
    <Scroll className="pt-3">
      <Section title="Equipment">
        <Facts rows={[['Function',capital(words(s.kind))],['Form',capital(s.form||'unspecified')],['Side',capital(s.side||'unspecified')],
          ['OSM way direction',capital(s.direction||'unspecified')],s.chain&&['Mapped km mark',s.chain]]}/>
      </Section>
      <Section title="Mapped position">
        <Note>{coord([s.lon,s.lat])}</Note><Osm kind="node" id={s.id}/>
        <Note>This position comes from a mapped point. The mast and its offset are illustrative. No live signal aspect is shown.</Note>
      </Section>
    </Scroll>
  </>;
}
export function Post({m}){
  return <>
    <Header title={m.kind+' '+chainage(m.chain)}>Published chainage, approximate map position</Header>
    <Body>
      <Section title="Position"><Note>The document gives the distance along the railway. The map projects that distance onto a representative path. It does not locate the individual mast.</Note>
        <Row title={place(m.link.a)+' – '+place(m.link.b)} note={lineName(m.link)} onClick={()=>inspect(m.link)}/></Section>
      <SignalSpan span={m.span} backward={m.rev}/>
    </Body>
  </>;
}

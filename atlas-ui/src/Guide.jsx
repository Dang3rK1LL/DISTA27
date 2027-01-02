import {useRef} from 'react';
import {Dialog,DialogContent,DialogDescription,DialogTitle} from '@/components/ui/dialog';
import {Kbd} from '@/components/ui/kbd';
import {Tabs,TabsContent,TabsList,TabsTrigger} from '@/components/ui/tabs';
import {map,useAtlas} from '@/atlas';
import {fmt,shortDay} from '@/format';
import {Note,Section,Source} from '@/parts';

const keys=[
  ['Find a station or train','/'],['Previous or next point on a route','[',']'],['Move','W','A','S','D'],['Turn','Q','E'],['Tilt','R','F'],
  ['Zoom','+','-'],['Go back','Esc'],['Hide or show the controls','H'],['This guide','?']
];
function Help(){
  return <>
    <Note className="mt-0 mb-5">This is a static timetable atlas. No traffic is running, and the parked train only shows scale.</Note>
    <Section title="Timetable and routes">
      <Note>Find a station or a train, then select a departure to see its scheduled stops. Direct trains compares journeys between two stations on the same service day.</Note>
      <Note>Drag the route profile to inspect any point. The arrows step through stops, signal chainages or gradients, and Track view keeps the camera on that point. Select a track or a structure to read its sources.</Note>
    </Section>
    <Section title="Camera">
      <Note>Drag to pan and scroll or pinch to zoom. Right-drag, or hold Shift while dragging, to turn and tilt. On a touch screen, twist with two fingers and use the tilt button.</Note>
    </Section>
    <Section title="Keyboard">
      <dl className="mt-2 grid grid-cols-[1fr_auto] gap-y-1.5 text-[13px]">{keys.map(([label,...list])=><div key={label} className="contents">
        <dt className="text-muted-foreground">{label}</dt><dd className="flex gap-1">{list.map(k=><Kbd key={k}>{k}</Kbd>)}</dd></div>)}</dl>
    </Section>
  </>;
}
function Sources(){
  const {audit,feed,day,mapped}=map.net.data;
  return <>
    <Section title="Published timetable">
      <Note>{shortDay(day)}, feed {feed}. {fmt(audit.trains)} trips and {fmt(audit.calls)} calls from MÁV GTFS. The map uses only trips with two or more timed calls. No minimum frequency applies.</Note></Section>
    <Section title="Railway">
      <Note>{fmt(mapped)} of {fmt(audit.links)} links follow a mapped rail path. Each represents one possible route. The train timetable does not identify a particular platform or track.</Note>
      <Note>Speeds have a published match on {fmt(audit.speed_links)} links. Sources include VPE 10B annex 2.3.1, the European register of infrastructure and local operator publications. The lower figure is an estimate when values differ or the vehicle is unknown.</Note>
      <Note>{audit.block_spans.posts||0} spans use documented block layouts. Mapped signals are a separate layer. Values shown as 24+00 are chainages in hundred-metre units, here 2,400 m from the line origin. A documented distance alone gives no exact GPS position.</Note>
      <Note>The map shows MÁV and GYSEV railways. Unlabelled station tracks are included by connection. Tram and HÉV tracks are omitted. Timetabled tram-train calls remain searchable.</Note></Section>
    <Section title="Surface and gradients">
      <Note>The ground uses Mapzen elevation tiles, with vertical exaggeration in wide views. It includes trees and roofs. Only the coloured intervals below a profile show published signed rail gradients. Rust marks a climb and blue a descent.</Note>
      <Note>The Hungary extract of 1 January 2026 supplies the map. Local corrections at Ferencváros and Csengele use later 2026 OSM coordinates. The scenery simplifies buildings, heights, trees, platforms, wires, signals and a parked scale train.</Note>
      <Note>Railway decks and ramps have estimated heights. Where map layers and bridge documents cannot establish which way passes above, the crossing remains unresolved.</Note></Section>
    <Section title="Data and licences">
      <Source url="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors, ODbL 1.0</Source>
      <Source url="https://download.geofabrik.de/europe/hungary.html">Geofabrik, Hungary</Source>
      <Source url="https://github.com/tilezen/joerd/blob/master/docs/attribution.md">Mapzen, elevation sources and credits</Source>
      <Source url="https://zenodo.org/records/24899606">European Union Agency for Railways, RINF v12.0, 6 Dec 2026, EUPL-1.2</Source>
      <Source url="https://vpe.kti.hu/husz-archiv/archiv-husz-dokumentumok-2025-2026/">VPE, 2025/26 network statement</Source>
      <Note>European terrain uses Copernicus data and information funded by the European Union, EU-DEM layers. Austria © offene Daten Österreichs. SRTM and GMTED2010 courtesy of the U.S. Geological Survey. Surrounding terrain and map imagery are illustrative.</Note></Section>
  </>;
}
export function Guide(){
  const dialog=useAtlas(s=>s.dialog),show=value=>useAtlas.setState({dialog:value}),box=useRef(null);
  return <Dialog open={dialog!=null} onOpenChange={open=>{if(!open)show(null);}}>
    <DialogContent ref={box} initialFocus={box} className="max-h-[min(720px,88dvh)] grid-rows-[auto_minmax(0,1fr)] gap-0 overflow-hidden p-0 sm:max-w-[560px]">
      <div className="px-6 pt-5"><DialogTitle className="font-display text-[28px] leading-tight font-semibold">About the atlas</DialogTitle>
        <DialogDescription className="sr-only">How to use the map, and where its data comes from</DialogDescription></div>
      <Tabs value={dialog||'guide'} onValueChange={show} className="min-h-0 gap-0">
        <TabsList variant="line" className="mt-2 h-9! w-full shrink-0 justify-start gap-5 border-b px-6 py-0">
          {[['guide','Guide'],['sources','Sources and limits']].map(([key,title])=><TabsTrigger key={key} value={key} className="flex-none px-0 after:bottom-[-9px]!">{title}</TabsTrigger>)}
        </TabsList>
        <TabsContent value="guide" className="scroll min-h-0 px-6 pt-4 pb-5"><Help/></TabsContent>
        <TabsContent value="sources" className="scroll min-h-0 px-6 pt-4 pb-5"><Sources/></TabsContent>
      </Tabs>
    </DialogContent>
  </Dialog>;
}

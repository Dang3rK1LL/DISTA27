import {inspect,map,useAtlas} from '@/atlas';
import {fmt,longDay} from '@/format';
import {Facts,Row,Scroll,Section} from '@/parts';

export function Home(){
  const day=useAtlas(s=>s.day),{audit,mapped}=map.net.data;
  return <>
    <header className="shrink-0 px-5 pt-4 pb-3 phone:px-4 phone:pt-1">
      <h1 className="font-display text-[30px] leading-[1.1] font-semibold tracking-[-.01em] phone:text-[26px]">Hungarian railways</h1>
      <p className="mt-1 text-[13px] text-muted-foreground">{longDay(day)}</p>
    </header>
    <Scroll>
      <Section title="On this service day">
        <Facts rows={[['Trains',fmt(audit.trains)],['Timetable calls',fmt(audit.calls)],
          ['Links drawn on mapped track',fmt(mapped)+' of '+fmt(audit.links)],
          ['Links with a published speed',fmt(audit.speed_links)+' of '+fmt(audit.links)]]}/>
      </Section>
      <Section title="Busiest stations" aside="Calls">
        {map.net.places.slice(0,24).map(s=><Row key={s.id} title={s.name} value={fmt(s.board.length)} onClick={()=>inspect(s)}/>)}
      </Section>
    </Scroll>
  </>;
}

import {useLayoutEffect,useRef} from 'react';
import {ArrowLeft,ArrowUpRight,ChevronRight,X} from 'lucide-react';
import {cn} from 'cn';
import {Button} from '@/components/ui/button';
import {Tooltip,TooltipContent,TooltipTrigger} from '@/components/ui/tooltip';
import {Kbd} from '@/components/ui/kbd';
import {back,close,useAtlas} from '@/atlas';

export function IconButton({label,keys,side='bottom',children,render,...props}){
  return <Tooltip>
    <TooltipTrigger render={render||<Button variant="ghost" size="icon" aria-label={label} {...props}/>}>{children}</TooltipTrigger>
    <TooltipContent side={side}>{label}{keys&&<Kbd>{keys}</Kbd>}</TooltipContent>
  </Tooltip>;
}

export function Header({title,children,action}){
  const depth=useAtlas(s=>s.depth);
  return <header className="shrink-0 px-5 pt-4 pb-3 phone:px-4 phone:pt-1 phone:pb-2">
    <div className="flex items-start gap-1">
      {depth>0&&<IconButton label="Back" keys="Esc" className="-ml-2 mt-px shrink-0" onClick={back}><ArrowLeft/></IconButton>}
      <h1 className="min-w-0 flex-1 font-display text-[30px] leading-[1.1] font-semibold tracking-[-.01em] text-balance break-words phone:text-[26px]">{title}</h1>
      {action}
      <IconButton label="Close" className="-mr-2 mt-px shrink-0" onClick={close}><X/></IconButton>
    </div>
    {children&&<div className={cn('mt-1 text-[13px] text-muted-foreground',depth>0&&'pl-7')}>{children}</div>}
  </header>;
}

// Each new selection starts at the top, or where Back left it.
export function Scroll({className,children,...props}){
  const ref=useRef(null),selection=useAtlas(s=>s.selection);
  useLayoutEffect(()=>{ref.current.scrollTop=useAtlas.getState().scroll??0;},[selection]);
  return <div ref={ref} data-panel-scroll tabIndex={-1} className={cn('scroll min-h-0 flex-1 px-5 pb-6 outline-none phone:px-4',className)} {...props}>{children}</div>;
}
export function Section({title,aside,children}){
  return <section className="border-t py-4 first:border-t-0 first:pt-1">
    <div className="mb-1.5 flex items-baseline justify-between gap-3">
      <h2 className="text-sm font-semibold">{title}</h2>
      {aside&&<span className="text-[13px] text-muted-foreground">{aside}</span>}
    </div>
    {children}
  </section>;
}
export const Note=({className,children})=><p className={cn('my-1.5 max-w-[65ch] text-[13px] leading-[1.45] text-muted-foreground',className)}>{children}</p>;

export function Facts({rows}){
  return <dl className="my-1 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1.5 text-[13px]">
    {rows.filter(Boolean).map(([label,value])=><div key={label} className="contents">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-semibold break-words">{value}</dd>
    </div>)}
  </dl>;
}
export function Row({title,note,value,className,children,...props}){
  return <button type="button" className={cn('group -mx-2 flex min-h-10 w-[calc(100%+1rem)] items-center gap-3 rounded-md px-2 py-1.5 text-left text-sm outline-none transition-colors duration-100 hover:bg-muted active:bg-secondary focus-visible:ring-2 focus-visible:ring-ring',className)} {...props}>
    {children||<span className="min-w-0 flex-1">
      <span className="block font-semibold break-words">{title}</span>
      {note&&<span className="block text-[13px] text-muted-foreground">{note}</span>}
    </span>}
    {value!=null&&<span className="shrink-0 text-[13px] text-muted-foreground">{value}</span>}
    <ChevronRight className="size-4 shrink-0 text-muted-foreground/60" aria-hidden="true"/>
  </button>;
}
export function Source({url,children}){
  if(!url?.startsWith('https://'))return <Note className="my-0 py-0.5">{children}</Note>;
  return <a href={url} target="_blank" rel="noopener noreferrer"
    className="block w-fit max-w-full rounded-sm py-0.5 text-[13px] break-words text-muted-foreground underline decoration-border underline-offset-3 outline-none transition-colors hover:text-foreground hover:decoration-current focus-visible:ring-2 focus-visible:ring-ring">
    {children}<ArrowUpRight className="ml-0.5 inline size-3.5 align-[-2px]" aria-hidden="true"/></a>;
}
export const Osm=({kind='way',id})=><Source url={`https://www.openstreetmap.org/${kind}/${id}`}>OpenStreetMap {kind} {id}</Source>;
export function Label({className,children}){
  return <span className={cn('inline-flex h-[22px] min-w-10 items-center justify-center rounded-[4px] border border-input bg-background px-1.5 text-xs font-semibold whitespace-nowrap',className)}>{children}</span>;
}

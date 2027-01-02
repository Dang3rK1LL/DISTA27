import {degrees} from '@map/geography.js';

export const fmt=n=>n.toLocaleString('en-GB');
export const count=(n,word,plural=word+'s')=>fmt(n)+' '+(n===1?word:plural);
const date=(day,options)=>new Date(day+'T12:00:00').toLocaleDateString('en-GB',options);
export const shortDay=day=>date(day,{day:'numeric',month:'short',year:'numeric'});
export const longDay=day=>date(day,{weekday:'long',day:'numeric',month:'long',year:'numeric'});
export const isoDay=d=>[d.getFullYear(),d.getMonth()+1,d.getDate()].map(n=>String(n).padStart(2,'0')).join('-');
export const coord=([lon,lat])=>lat.toFixed(5)+'° N, '+lon.toFixed(5)+'° E';
export const mapCoord=p=>coord(degrees(...p));
export const words=s=>s.replaceAll('_',' ');
export const capital=s=>s[0].toUpperCase()+s.slice(1);
// "IC 852 TÓPART" has a category that riders scan for and a longer name.
export const trainLabel=name=>{
  const [label,...rest]=name.split(' ');
  return [label,rest.join(' ')];
};

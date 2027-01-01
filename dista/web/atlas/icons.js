const paths={
  direct:'<circle cx="5" cy="5" r="2.5"/><circle cx="19" cy="19" r="2.5"/><path d="M7.5 5H16a3.5 3.5 0 0 1 0 7H8a3.5 3.5 0 1 0 0 7h8.5"/>',
  swap:'<path d="M8 3v18m-4-4 4 4 4-4m4 4V3m-4 4 4-4 4 4"/>',
  tunnel:'<path d="M3 19v-7a9 9 0 0 1 18 0v7h-3v-7a6 6 0 0 0-12 0v7zM8 21l2-7m6 7-2-7m-5 4h6"/>',
  search:'<circle cx="10.6" cy="10.6" r="7.1"/><path d="m16 16 5 5"/>',
  calendar:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18M8 15h.2m3.8 0h.2"/>',
  help:'<circle cx="12" cy="12" r="9.4"/><path d="M9.3 9a2.73 2.73 0 1 1 4.1 2.4c-1 .55-1.4 1.1-1.4 2.2m0 3h.01"/>',
  full:'<path d="M3 9V4a1 1 0 0 1 1-1h5m6 0h5a1 1 0 0 1 1 1v5M3 15v5a1 1 0 0 0 1 1h5m6 0h5a1 1 0 0 0 1-1v-5"/>',
  plus:'<path d="M5 12h14M12 5v14"/>',minus:'<path d="M5 12h14"/>',
  layers:'<path d="m2 8 10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5"/>',
  target:'<circle cx="12" cy="12" r="7.4"/><path d="M2 12h4m12 0h4M12 2v4m0 12v4"/><circle cx="12" cy="12" r="1"/>',
  tilt:'<path d="m2 18 10-4 10 4-10 4zM7 11 11 4a8 8 0 0 1 7 6m-4-1 4 2 2-4"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>',
  right:'<path d="m9 6 6 6-6 6"/>',left:'<path d="m15 6-6 6 6 6"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  train:'<rect x="5" y="3" width="14" height="15" rx="3"/><path d="M5 11h14M8 18l-3 3m11-3 3 3M9 14.5h.2m5.8 0h.2M12 4v7"/>',
  track:'<path d="M8 3 5 21M16 3l3 18M6 6h12M5 10h14M4 14h16M3 18h18"/>',
  station:'<path d="M12 22S4.5 14 4.5 9.5a7.5 7.5 0 1 1 15 0C19.5 14 12 22 12 22Z"/><circle cx="12" cy="9.5" r="2.7"/>',
  country:'<path d="M3 16 5 9l4 1 1-3 4 1 3-4 5 2-4 4-2 5-6 2-1 3-4-1Z"/>',
  lake:'<path d="m4 10 7-6v8H4Zm11 2V7l5 5zM2 16q2 2 5 0 2-2 5 0 2 2 5 0 2-2 5 0M3 20h18"/>',
  hills:'<path d="m2 19 8-14 5 9 3-5 5 10ZM7 10l3 2 3-2"/>',
  signal:'<rect x="8" y="2" width="8" height="14" rx="4"/><path d="M12 6h.01M12 11h.01M12 16v6m-4 0h8"/>',
  more:'<path d="M5 12h.2m6.8 0h.2m6.8 0h.2" stroke-width="3"/>',
  back:'<path d="M20 12H4m7-7-7 7 7 7"/>',
  frame:'<path d="M3 8V3h5m8 0h5v5M3 16v5h5m8 0h5v-5"/><circle cx="12" cy="12" r="3.5"/>',
  check:'<path d="m4 12 5 5L20 6"/>',
  external:'<path d="M11 5H5v14h14v-6M13 3h8v8M21 3l-10 10"/>'
};
export const icon=k=>'<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+paths[k]+'</svg>';
export function symbols(){
  for(const el of document.querySelectorAll('[data-symbol]'))el.insertAdjacentHTML('afterbegin',icon(el.dataset.symbol));
  document.getElementById('compass').innerHTML='<svg viewBox="0 0 42 42" aria-hidden="true"><text x="21" y="9" font-size="9" font-weight="600" font-family="Plex Sans" text-anchor="middle" fill="#222b2e">N</text><path d="M21 12 26 23H16Z" fill="#be462a"/><path d="M21 34 16 23H26Z" fill="#4a5455"/></svg>';
}

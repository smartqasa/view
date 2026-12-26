// SmartQasa View Android Auto editor. The preview never invokes a control.
/* ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

- --

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE. */
const shapes = {
  circle: '<circle cx="12" cy="12" r="10"/>',
  "chart-no-axes-combined":
    '<path d="M12 16v5"/><path d="M16 14.639V21"/><path d="M20 10.656V21"/><path d="m22 3-8.646 8.646a.5.5 0 0 1-.708 0L9.354 8.354a.5.5 0 0 0-.707 0L2 15"/><path d="M4 18.463V21"/><path d="M8 14.656V21"/>',
  activity:
    '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>',
  smartphone: '<rect x="6" y="2" width="12" height="20" rx="2" ry="2"/><path d="M12 18h.01"/>',
  "rotate-ccw": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>',
  "undo-2": '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 5.5 5.5 5.5 5.5 0 0 1-5.5 5.5H11"/>',
  "redo-2": '<path d="m15 14 5-5-5-5"/><path d="M20 9H9.5A5.5 5.5 0 0 0 4 14.5 5.5 5.5 0 0 0 9.5 20H13"/>',
  "chevron-down": '<path d="m6 9 6 6 6-6"/>',
  plus: '<path d="M5 12h14"/><path d="M12 5v14"/>',
  "grip-vertical":
    '<circle cx="9" cy="12" r="1"/><circle cx="9" cy="5" r="1"/><circle cx="9" cy="19" r="1"/><circle cx="15" cy="12" r="1"/><circle cx="15" cy="5" r="1"/><circle cx="15" cy="19" r="1"/>',
  "rectangle-horizontal": '<rect x="2" y="5" width="20" height="14" rx="2"/>',
  square: '<rect width="18" height="18" x="3" y="3" rx="2"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
  moon: '<path d="M20.985 12.486a9 9 0 1 1-9.473-9.472c.405-.022.617.46.402.803a6 6 0 0 0 8.268 8.268c.344-.215.825-.004.803.401"/>',
  "maximize-2": '<path d="M15 3h6v6"/><path d="m21 3-7 7"/><path d="m3 21 7-7"/><path d="M9 21H3v-6"/>',
  "minimize-2": '<path d="m14 10 7-7"/><path d="M20 10h-6V4"/><path d="m3 21 7-7"/><path d="M4 14h6v6"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  "door-closed":
    '<path d="M19 21V5a2 2 0 0 0-2-2H7a2 2 0 0 0-2 2v16"/><path d="M2 21h20"/><path d="M9 12h.01"/>',
  thermometer: '<path d="M14 4v10.54a4 4 0 1 1-4 0V4a2 2 0 0 1 4 0"/>',
  lightbulb:
    '<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/>',
  waves:
    '<path d="M2 12q2.5 2 5 0t5 0 5 0 5 0"/><path d="M2 19q2.5 2 5 0t5 0 5 0 5 0"/><path d="M2 5q2.5 2 5 0t5 0 5 0 5 0"/>',
  trees:
    '<path d="M10 10v.2A3 3 0 0 1 8.9 16H5a3 3 0 0 1-1-5.8V10a3 3 0 0 1 6 0"/><path d="M7 16v6"/><path d="M13 19v3"/><path d="M12 19h8.3a1 1 0 0 0 .7-1.7L18 14h.3a1 1 0 0 0 .7-1.7L16 9h.2a1 1 0 0 0 .8-1.7L13 3l-1.4 1.5"/>',
  droplet:
    '<path d="M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5S5 13 5 15a7 7 0 0 0 7 7"/>',
  ellipsis: '<circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/><circle cx="5" cy="12" r="1"/>',
  "chevron-right": '<path d="m9 18 6-6-6-6"/>',
  "arrow-up-down":
    '<path d="m21 16-4 4-4-4"/><path d="M17 20V4"/><path d="m3 8 4-4 4 4"/><path d="M7 4v16"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  search: '<path d="m21 21-4.34-4.34"/><circle cx="11" cy="11" r="8"/>',
  "trash-2":
    '<path d="M10 11v6"/><path d="M14 11v6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  "car-front":
    '<path d="m21 8-2 2-1.5-3.7A2 2 0 0 0 15.646 5H8.4a2 2 0 0 0-1.903 1.257L5 10 3 8"/><path d="M7 14h.01"/><path d="M17 14h.01"/><rect width="18" height="8" x="3" y="10" rx="2"/><path d="M5 18v2"/><path d="M19 18v2"/>',
  "shield-check":
    '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
};
const logo = `<svg viewBox="682 772 171 124"><path fill-rule="evenodd" fill="#845D20" d="M709,827 L752,795.9 Q758,791.3 764.4,794.3 L792.8,807.4 V794.2 H805.1 V813.2 L828.6,824.3 Q819.5,823.5 813.6,820.8 L762.4,799.6 Q759,798.1 756,799.8 Z M797,798.8 V809.3 L800.4,810.9 V798.8 Z"/><path transform="translate(34 0)" fill-rule="evenodd" fill="#252828" d="M749.1,879.8 V858.1 C745.1,862.9 739.6,865.3 733,865.3 C721.5,865.3 712.8,857.6 712.8,846.8 C712.8,836 721.4,828.5 733,828.5 Q743.2,828.5 749.1,835.9 V829.5 H754 V879.8 Z M718,846.8 C718,854.9 724.7,860.9 733.6,860.9 C742.4,860.9 749.2,854.8 749.2,846.8 C749.2,838.8 742.4,832.9 733.6,832.9 C724.7,832.9 718,838.8 718,846.8 Z"/></svg>`;
const paths = {
  qr: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M6 6h1v1H6z M17 6h1v1h-1z M6 17h1v1H6z M14 14h2v3h-2v4 M20 14v1 M18 21v-3h3v3",
  favorites: "M12 2.8 14.9 8.7 21.5 9.6 16.7 14.3 17.9 20.9 12 17.8 6.1 20.9 7.3 14.3 2.5 9.6 9.1 8.7Z",
  scenes: "M3 7 12 2 21 7 12 12Z M3 12 12 17 21 12M3 17 12 22 21 17",
  status: "M2 12H6L9 4 14 20 17 12H22",
  garage: "M2 8 12 2 22 8M4 7V21H20V7 M7 21V10H17V21 M7 13H17 M7 16H17 M7 19H17",
  garageOpen: "M2 8 12 2 22 8M4 7V21H20V7 M7 21V10H17V21 M7 12H17",
  gate: "M3 5V21M21 5V21M3 9Q12 4 21 9V18H3Z M7 8V18 M12 7V18 M17 8V18",
  gateOpen: "M3 4V21M21 4V21M3 7 8 10V20L3 18Z M21 7 16 10V20L21 18Z M5.5 9V18 M18.5 9V18",
  porch: "M9 17H15V15C15 13 18 12 18 9A6 6 0 1 0 6 9C6 12 9 13 9 15Z M10 20H14 M11 22H13",
  on: "M9 16H15C15 13 17 13 17 10A5 5 0 1 0 7 10C7 13 9 13 9 16Z M10 19H14 M11 22H13 M12 1V2 M4 3L5 4 M20 3L19 4 M2 10H3 M21 10H22",
  arrive: "M2 10 12 2 22 10M5 8V10M19 8V21H5V19 M2 14.5H13 M10 11.5 13 14.5 10 17.5",
  leave: "M2 10 12 2 22 10M19 8V10M5 8V21H19V19 M11 14.5H22 M19 11.5 22 14.5 19 17.5",
  evening: "M2 16H22M6 20H18M6 16A6 6 0 0 1 18 16M12 3V6M4 7 6 9M20 7 18 9",
  off: "M12 2V11M6 5A9 9 0 1 0 18 5",
  lock: "M5 10H19V21H5Z M8 10V6A4 4 0 0 1 16 6V10M12 14V17",
  house: "M2 10 12 2 22 10M5 8V21H19V8M9 21V14H15V21",
  check: "M4 12L9 17L20 6",
};

const styles = `
:host {
 --ground:#F2F0EB; --card:#FFFEFA; --subtle:#E9E6DE; --ink:#252828; --hint:#595D5B;
 --accent:#845D20; --line:#D5D4CE; --handle:#656963; --error:#A52A22; --warning:#925400;
 --on-accent:#FFFEFA;
}
:host([dark]) {
 --ground:#111111; --card:#292725; --subtle:#33302D; --ink:#F1EEE8; --hint:#C1BDB6;
 --accent:#D0B27C; --line:#403D39; --handle:#96918A; --error:#EFB4AA; --warning:#FFC15A;
 --on-accent:#252828;
}

.primary:enabled:hover{filter:brightness(.94)}
.toggle[aria-checked=true]:before{background:var(--on-accent)}
.field .grow{min-width:0}
#phoneName{overflow:hidden}
#save[aria-busy=true]{cursor:progress}

:host{display:block;height:100%;font:15px/1.42 var(--paper-font-body1_-_font-family,Roboto,Arial,sans-serif);
 --primary:var(--accent);--bright:var(--accent);--sky:color-mix(in srgb,var(--accent) 12%,var(--card));--pad:22px;color:var(--ink);background:var(--ground)}
.app{height:100%;overflow:auto;container:workspace / inline-size;}
.titlebar{position:sticky;top:0;z-index:2;color:var(--ink);background:var(--card);border-bottom:1px solid var(--line);height:64px;padding:0 25px 0 8px}
.titlebar a{font-size:14px;text-decoration:none;color:inherit;padding:10px;border-radius:8px}
.titlebar a:hover{text-decoration:underline}
.panelActions{display:flex;align-items:center;gap:12px;font-size:14px}
@container workspace (max-width:500px){
 .app .titlebar{height:auto;flex-wrap:wrap;gap:0;padding:4px 12px 10px}
 .panelActions{width:100%;justify-content:space-between;gap:4px}
 .panelActions .plain{padding:0 10px}
}
.dialog:has(.enrollment)>.heading{margin-bottom:10px}
.enrollment{display:grid;gap:10px;font-size:14px}
@media(min-width:650px){
 .app~.dialog:has(.enrollment){max-width:min(820px,96vw);padding:20px}
 .enrollment{grid-template-columns:1fr 1fr;column-gap:24px;align-items:center}
 .enrollment .code{grid-area:1/1/6/2;align-self:start}
 .enrollment .code:empty{align-self:stretch;background:var(--subtle);border-radius:10px}
}
@media(max-width:649px){
 .app~.dialog:has(.enrollment){padding:16px}
}
.enrollment label{display:flex;gap:12px;align-items:center;justify-content:space-between;font-weight:500}
.enrollment select{border-radius:8px;padding:9px 15px;min-height:42px;color:var(--ink);background:var(--card);border:1px solid var(--handle)}
.enrollment .code img{width:min(100%,348px,max(222px,100vh - 120px));height:auto;margin:auto;background:white;border:10px solid white;image-rendering:pixelated}
.enrollment .verification{display:grid;gap:4px;overflow-wrap:anywhere}
.enrollment .verification strong{font-size:16px}
.enrollment .plain{justify-self:end}
.enrollment .cached{color:var(--warning)}
.enrollment .error{color:var(--error)}
*{box-sizing:border-box}h1,h2,h3,p{margin:0}svg,img{display:block;flex-shrink:0}svg{width:21px;height:21px}button,select,input{font:inherit;color:inherit}button,select{cursor:pointer}button{background:none;border:0;line-height:1.24;display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:0;font-weight:500;white-space:nowrap}
[hidden]{display:none!important}
button:disabled{opacity:.42;cursor:default}button:enabled:hover{background-color:var(--subtle)}button:focus-visible,select:focus-visible,input:focus-visible,[tabindex]:focus-visible{outline:3px solid var(--accent);outline-offset:1px}
main,section,.row,.devicePicker,.info,.grow,form,div{min-width:0}
.row,.heading,.tools,.control,.toggle,.selector,.line,.tabs,.field,.seg,.titlebar{display:flex;align-items:center}
.grow{flex:1}
.row,.tools,.heading,.titlebar{gap:12px}
.tools{gap:8px}
.space,.heading,.titlebar{justify-content:space-between}
.info{line-height:1.34;text-align:left}
.info>*{display:block;text-overflow:ellipsis;white-space:nowrap;overflow:hidden}
h1{font-weight:540;letter-spacing:-.65px;font-size:29px;line-height:1.24}
h2{font-weight:540;letter-spacing:-.3px;font-size:19px}h3{font-weight:500;font-size:16px}
small,.muted{color:var(--hint);font-size:13px;font-weight:400}small{display:block}
.iconbtn{width:36px;height:36px;border-radius:50%;flex:none;color:var(--hint)}
.product{font-size:20px;font-weight:510;letter-spacing:-.38px}
main{max-width:1370px;margin:auto;padding:25px 31px 28px}
.hero{margin-bottom:21px}
.hero p{color:var(--hint);font-size:14px;margin-top:5px}
.primary,.plain,.danger{min-height:41px;border-radius:10px;padding:0 17px;gap:8px}
.primary{background:var(--primary);color:var(--on-accent)}
.primary:enabled:hover{background:var(--accent)}
.primary svg,.plain svg,.danger svg{width:18px;height:18px}
.plain{border:1px solid var(--line);background:var(--card)}
.undoGroup{border-right:1px solid var(--line);padding-right:10px;margin-right:6px}
.workspace{display:grid;grid-template-columns:clamp(320px,29%,380px) minmax(0,1fr);gap:20px;align-items:start}
.column{display:grid;gap:18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;box-shadow:0 2px 4px #20345004;overflow:hidden}
.card>.heading{min-height:60px;padding:13px var(--pad)}
#phoneCard{padding:17px 18px}
.caption,.label{font-size:13px;font-weight:510;color:var(--hint);margin-bottom:7px;display:block}
.devicePicker{position:relative;display:flex;align-items:center;gap:11px}
.devicePicker svg{color:var(--hint)}
.devicePicker>.phone{width:38px;height:41px;background:var(--sky);color:var(--accent);display:grid;place-items:center;border-radius:10px}
.phone svg{color:inherit;width:23px;height:23px}
.devicePicker strong{font-size:16px;font-weight:540}
.devicePicker select{position:absolute;inset:0;width:100%;opacity:0}
.devicePicker:focus-within{outline:2px solid var(--accent);outline-offset:4px;border-radius:6px}
.ready{color:var(--accent);font-size:13px;display:flex;align-items:center;gap:6px;margin-top:2px}
.ready:before{content:"";width:7px;height:7px;background:currentColor;border-radius:50%}
.tiny{font-size:14px;gap:6px;min-height:32px;padding:0 9px;color:var(--primary);border-radius:8px}
.tiny svg{width:18px;height:18px}
.heading .tiny,.heading .danger{margin-right:-9px}
.controls{padding:0 10px 11px;display:grid;gap:4px}
.control{border-radius:10px;min-height:50px;padding:0 5px 0 2px;border:1px solid transparent;gap:3px;transition:background .14s}
.control:hover{background:var(--subtle)}
.control.pick{background:var(--sky);color:var(--accent)}
.control.pick .itemicon{color:var(--accent)}
.control.pick .info small{color:var(--hint)}
.control.pick .badge{color:var(--accent);background:var(--card)}
.control.drop{border-top:2px solid var(--primary)}
.grip{color:var(--handle);width:24px;height:40px;cursor:grab;border-radius:6px;flex:none}
.grip svg{width:17px}
.choose{min-width:0;justify-content:flex-start;gap:12px;min-height:48px;flex:1}
.choose:enabled:hover{background:transparent}
.choose .info{flex:1}
.choose small{font-size:12.5px;margin-top:3px}
.control.entry .choose{min-height:64px}
.entry .itemicon{width:36px;height:36px;border-radius:10px;background:var(--subtle)}
.entry.pick .itemicon{background:var(--card)}
.itemicon{color:var(--hint);flex:none;display:grid;place-items:center;width:25px}
.itemicon svg{width:22px;height:22px}
.badge{background:var(--subtle);font-size:12px;color:var(--hint);min-width:23px;border-radius:12px;text-align:center;line-height:22px}
.control .iconbtn{width:31px;height:31px}
.iconbtn svg{width:20px}
.hint{color:var(--hint);font-size:13px;display:flex;align-items:center;justify-content:center;gap:7px;padding:11px;border-top:1px solid var(--line)}
.hint svg{width:16px}
.preview{padding:0 var(--pad) 15px}
.preview>.heading{padding:16px 0}
.seg{background:var(--subtle);border-radius:10px;gap:2px;padding:3px}
.seg button{font-size:13px;color:var(--hint);min-width:35px;height:30px;gap:6px;border-radius:8px;padding:0 10px}
.seg svg{width:17px;height:17px}
.seg button[aria-pressed=true]{background:var(--card);box-shadow:0 1px 4px #22334224;color:var(--accent)}
.carnote{color:var(--hint);font-size:13px;display:flex;gap:7px;align-items:center;margin-top:13px}
.carnote svg{width:16px;height:16px}
#inspect{padding:0 var(--pad) 18px}
#inspect>.heading{padding:16px 0 14px}
.danger{color:var(--error);padding:0 10px;font-size:14px;min-height:34px}
.danger:enabled:hover{background:var(--subtle)}
.fields{display:grid;grid-template-columns:1fr 1fr;gap:15px 18px}
.fields .full{grid-column:1/-1}
.field{width:100%;position:relative;gap:10px;min-height:44px;border:1px solid var(--line);border-radius:9px;padding:0 12px;background:var(--card);font-weight:400;text-align:left;justify-content:flex-start}
.field input,.field select{width:100%;min-width:0;background:transparent;border:0;outline:none;height:42px;padding:0}
.field select{appearance:none;position:absolute;inset:0;opacity:0;height:100%;cursor:pointer}
.field:focus-within{border-color:var(--bright);box-shadow:0 0 0 1px var(--bright)}
.field svg{color:var(--hint)}
.field .grow{overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.field svg:last-child{width:17px;margin-left:auto}
.field .id{color:var(--hint);font-size:13px}
.line{justify-content:space-between;gap:15px;margin-top:17px;padding-top:15px;border-top:1px solid var(--line)}
.line b{font-weight:510}
.line small{margin-top:2px}
.toggle{width:42px;min-width:42px;justify-content:flex-start;border-radius:20px;background:var(--handle);height:24px;padding:3px}
.toggle:before{content:'';width:18px;height:18px;background:var(--card);border-radius:50%;box-shadow:0 1px 3px #17202730}
.toggle[aria-checked=true]{background:var(--bright);justify-content:flex-end}
.toggle:hover:enabled{filter:brightness(.92);background:var(--handle)}
.toggle[aria-checked=true]:hover:enabled{background:var(--bright)}
.empty{display:grid;place-content:center;min-height:110px;color:var(--hint);padding:20px;text-align:center}
.dialog{border:1px solid var(--line);padding:23px;border-radius:20px;color:var(--ink);max-width:min(480px,92%);width:100%;box-shadow:0 18px 52px #18324c28}
.dialog::backdrop{background:rgba(12,25,40,.34)}
.dialog>.heading{margin-bottom:18px}
.dialog .field{margin-bottom:15px}
.dialog .results{max-height:min(53vh,400px);overflow:auto}
.dialog .results button{width:100%;gap:15px;justify-content:flex-start;text-align:left;padding:12px;border-radius:9px}
.results .info small{margin-top:3px}
.dialog .actions{display:flex;gap:10px;justify-content:flex-end;margin-top:18px}
.dialog .actions .danger{margin-right:auto}
#toast{position:fixed;bottom:26px;left:50%;transform:translateX(-50%);padding:12px 22px;max-width:90%;background:var(--ink);color:var(--card);border-radius:12px;box-shadow:0 4px 18px #19273733;z-index:5}
/* The car preview follows the car display setting independently of View. */
.device{--bg:#161b21;--fg:#f3f6fb;--muted:#b9c4d0;--line:#323940;--sel:#c2defc;--active:#293c50;--btn:#252e38;--lit:#ffcf79;--onbg:#4b3921;--mint:#8de1bd;--mintbg:#1b3d35;
background:var(--bg);color:var(--fg);border:8px solid #07090b;border-radius:25px;overflow:hidden;box-shadow:0 3px 8px #16273420;width:100%;margin:auto;container-type:inline-size}
.device.day{--bg:#fff;--fg:#161c23;--muted:#445366;--line:#ccd4de;--sel:#174e80;--active:#d6e9ff;--btn:#e3e9f2;--lit:#855100;--onbg:#ffe8b9;--mint:#137457;--mintbg:#c9f1df}

.carstage{background:var(--subtle);border-radius:20px}
.device.compact{max-width:454px}
.tabs{gap:2%;padding:1.75% 3%;border-bottom:1px solid var(--line)}
.logo{border-radius:50%;background:#f2f0eb;width:5.75%;aspect-ratio:1;display:grid;place-items:center;flex:none;margin-right:1.5%}
.logo svg{width:100%;height:100%}
.tabs button{color:var(--muted);flex:1;gap:7px;height:5.65cqw;font-size:clamp(14px,2.25cqw,24px);border-radius:28px;overflow:hidden}
.tabs button span{overflow:hidden;text-overflow:ellipsis}
.tabs button svg{width:1.19em;height:1.19em}
.device button:hover:enabled{background:var(--btn)}
.tabs button[aria-current=true],.tabs button[aria-current=true]:hover:enabled{background:var(--active);color:var(--sel)}
.tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));min-height:28.9cqw;padding:9px 1.8%}
.tile{flex-direction:column;gap:.45cqw;padding:2.5cqw .8cqw;white-space:nowrap;border-radius:18px;min-width:0}
.tile b,.tile small{max-width:100%;overflow:hidden;text-overflow:ellipsis}
.glyph{background:var(--btn);border-radius:50%;width:11cqw;aspect-ratio:1;display:grid;place-items:center;margin-bottom:1.1cqw;color:var(--sel)}
.glyph svg{width:57%;height:57%}
.device button.tile:enabled:hover{background:color-mix(in srgb,var(--fg) 6%,transparent)}
.lit .glyph{color:var(--lit);background:var(--onbg)}
.lit small,.lit .state{color:var(--lit)}
.scene .glyph {color:var(--mint);background:var(--mintbg)}
.tile b{font-weight:570;font-size:clamp(16px,2.65cqw,28px);letter-spacing:-.025em}
.tile small{color:var(--muted);font-size:clamp(14px,2.2cqw,22px)}
.tile.lit small{color:var(--lit)}
.tile.alert .glyph,.tile.alert small{color:#ffaaa4}
.device.day .tile.alert .glyph,.device.day .tile.alert small{color:#ab2514}
.tiles.three,.tiles.more{grid-template-columns:repeat(3,minmax(0,1fr))}
.more .glyph{width:8cqw}
.more .tile{padding:1.3cqw}
.tiles.list{grid-template-columns:1fr;padding:5px 3%}
.list .tile{flex-direction:row;gap:2cqw;justify-content:flex-start;padding:1cqw;border-radius:10px}
.list .tile b,.list .tile small{font-size:clamp(16px,2.2cqw,23px)}
.list .glyph{width:4.8cqw;margin:0}
.list .tile small{margin-left:auto}
.large{margin:auto;max-width:1240px}
.large .device{max-width:1200px}
.large .compact{max-width:460px}
@container (max-width:560px){
.tabs{padding:10px;gap:3px}
.tabs button{height:46px;font-size:14px}
.logo{width:32px}
.tiles:not(.list){grid-template-columns:repeat(2,minmax(0,1fr))}
.tiles{min-height:253px}
.tile{padding:14px 4px;gap:2px}
.tile .glyph{width:58px;margin-bottom:5px}
.list .tile .glyph{width:34px;margin:0}
.list .tile{gap:9px}
.tabs button{gap:4px}
.tabs button svg{width:16px}
}
@container(max-width:396px){.logo{display:none}
.tabs button{font-size:13px;flex-direction:column;gap:3px;border-radius:14px}
.tile b{font-size:15px}
.tiles.list .tile b,.tiles.list .tile small{font-size:14px}
.list .tile{gap:4px} }

@container workspace (max-width:1250px){main{padding:21px 24px;--pad:18px}
.workspace,.column{gap:16px}}
@container workspace (max-width:1020px){main{padding:18px;--pad:16px}
.workspace{grid-template-columns:300px minmax(0,1fr)}
.preview>.heading{flex-wrap:wrap}
.seg button{padding:0 7px}}
@container workspace (max-width:885px){.workspace{grid-template-columns:1fr}
.column{display:contents}
.preview{order:1}
#phoneCard{order:0}
.tabsCard{order:2}
.entryCard{order:3}
#inspect{order:4}
.titlebar{height:54px;padding:0 14px 0 6px}
.titlebar .row{gap:6px}
.product{font-size:17px}
.hero p{display:none}main{max-width:705px}
.hero{margin-bottom:14px}h1{font-size:23px}
.workspace{gap:13px}
#phoneCard{padding:12px 16px}
.devicePicker .info{display:flex;gap:15px}
.ready{margin-top:0}
#phoneCard>.caption{display:none}
.fields{gap:13px}
.control.entry .choose{min-height:52px}
.control{min-height:44px}
.control .choose{min-height:42px}
.controls{gap:1px}
.preview{padding-bottom:9px}
.preview>.heading{padding:12px 0}
.hint{padding:8px}}
@container workspace (max-width:570px){main{padding:13px 10px}h1{font-size:21px}h2{font-size:17px}
.hero .tools,.undoGroup{gap:0}
.hero .tools{gap:4px}
.undoGroup{padding-right:3px;margin-right:2px}
.hero .primary{font-size:14px;min-height:36px;padding:0 12px}
.hero .primary svg{display:none}
.hero .primary span{display:none}
.seg button{min-width:31px;padding:0 6px}
.seg button span{display:none}
.tools{gap:4px}
.preview{padding:0 10px 9px}
.preview .heading{padding:9px 2px;gap:2px}
.preview .heading button{font-size:12px}
.carnote{font-size:12px;line-height:1.3}
.fields{grid-template-columns:1fr}
.devicePicker .info{display:block}
.info small{font-size:12px}
.device{border-width:6px;border-radius:18px}
.hint{font-size:12px}
.carstage{border-radius:18px}
.titlebar,.hero{gap:3px}
.iconbtn{width:32px}
.line small{max-width:224px}
.product{font-size:16px}}

#message{padding:20px;display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:16px}
#retry{flex-shrink:0}
dialog{background:var(--card);color:var(--ink)}
#zoom{width:100%;height:100%;max-width:none;max-height:none;border:none;padding:clamp(12px,4vw,50px)}
#zoom[open]{display:grid;align-items:center}
#zoom .preview{width:100%;border:none;box-shadow:none}
#zoom .heading{flex-wrap:wrap}
#zoom .seg button{padding:0 7px}
@media(max-width:600px){#zoom .seg span{display:none}}
.grip{touch-action:none;user-select:none}
.grip:active{cursor:grabbing}
.control.target{box-shadow:inset 0 2px var(--primary)}
.control.after{box-shadow:inset 0 -2px var(--primary)}
.control.dragging{opacity:.5}
.control .info,.results .info,.tabs button{min-width:0}
.tiles .empty{grid-column:1/-1;color:var(--muted)}
.field select,.devicePicker select{background:var(--card)}
#phoneName,#tabName{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ready.offline{color:var(--hint)}
.dialog .field:last-child{margin-bottom:0}
#results button{white-space:normal}
#results .info{flex:1}
.dialog .actions{flex-wrap:wrap}
#phoneCard .ready{flex-shrink:0}
@container workspace (max-width:380px){.preview .heading{flex-wrap:wrap}
.seg button{padding:0 4px}
.hero h1{font-size:19px}
.hero .iconbtn{width:29px}}
`;
const template = /* HTML */ `
  <div class="app">
    <header class="titlebar">
      <div class="row"><ha-menu-button></ha-menu-button><span class="product">SmartQasa View</span></div>
      <div class="panelActions">
        <a id="apps" href="/smartqasa-view-apps">View apps</a>
        <button type="button" id="provision" class="plain" hidden>
          <i data-ic="qr"></i>Provision Tablet
        </button>
      </div>
    </header>
    <main>
      <div class="row space hero">
        <div>
          <h1>Android Auto</h1>
          <p>Choose what appears on your car display when you connect this phone.</p>
        </div>
        <div class="tools">
          <div class="tools undoGroup">
            <button disabled id="undo" class="iconbtn" title="Undo" aria-label="Undo">
              <i data-ic="undo-2"></i></button
            ><button disabled id="redo" class="iconbtn" title="Redo" aria-label="Redo">
              <i data-ic="redo-2"></i>
            </button>
          </div>
          <button disabled id="save" class="primary">
            <i data-ic="check"></i>
            <div>Save<span> layout</span></div>
          </button>
        </div>
      </div>
      <div id="message" role="status" class="card">
        <p id="notice">Loading View phones…</p>
        <button id="retry" class="plain" hidden>Refresh</button>
      </div>
      <div class="workspace" id="workspace" hidden>
        <div class="column">
          <div class="card" id="phoneCard">
            <span class="caption">View phone</span>
            <div class="devicePicker">
              <div class="phone"><i data-ic="smartphone"></i></div>
              <div class="info grow">
                <strong id="phoneName"></strong>
                <div class="ready" id="connected"></div>
              </div>
              <i data-ic="chevron-down"></i
              ><select id="phone" aria-label="View phone"></select>
            </div>
          </div>
          <section class="card tabsCard">
            <div class="heading">
              <h2>Driving tabs</h2>
              <button class="tiny" id="newTab"><i data-ic="plus"></i>Add tab</button>
            </div>
            <div class="controls" id="tabList"></div>
          </section>
          <section class="card entryCard">
            <div class="heading">
              <h2 id="tabName">Favorites</h2>
              <button class="tiny" id="add"><i data-ic="plus"></i>Add control</button>
            </div>
            <div class="controls" id="items"></div>
            <div class="hint"><i data-ic="grip-vertical"></i>Drag to reorder or use the arrow keys</div>
          </section>
        </div>
        <div class="column">
          <section class="card preview" id="preview">
            <div class="heading">
              <h2>Car preview</h2>
              <div class="tools">
                <div class="seg">
                  <button id="wide" title="Wide display" aria-label="Wide" aria-pressed="true">
                    <i data-ic="rectangle-horizontal"></i><span>Wide</span></button
                  ><button id="compact" title="Compact display" aria-label="Compact" aria-pressed="false">
                    <i data-ic="square"></i><span>Compact</span>
                  </button>
                </div>
                <div class="seg">
                  <button id="day" aria-label="Day" title="Day" aria-pressed="false">
                    <i data-ic="sun"></i></button
                  ><button id="night" aria-label="Night" title="Night" aria-pressed="true">
                    <i data-ic="moon"></i>
                  </button>
                </div>
                <button id="expand" class="iconbtn" title="Expand preview" aria-label="Expand preview">
                  <i data-ic="maximize-2"></i>
                </button>
              </div>
            </div>
            <div class="carstage">
              <div id="car" class="device">
                <div class="tabs" id="carTabs"></div>
                <div id="tiles" class="tiles"></div>
              </div>
            </div>
            <div class="carnote">
              <i data-ic="info"></i>Select a control to edit it. The preview shows Home Assistant states and
              never runs actions.
            </div>
          </section>
          <section class="card" id="inspect"></section>
        </div>
      </div>
    </main>
  </div>
  <dialog id="zoom" aria-label="Car preview"></dialog>
  <dialog class="dialog" id="dialog" aria-labelledby="dialogTitle"></dialog>
  <div id="toast" role="status" hidden></div>
`;

// Only local, fixed markup is parsed. All phone, state and layout values go into text or form properties.
function node(tag, cls, ...content) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  el.append(...content);
  return el;
}
function icon(key) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [key, value] of Object.entries({
    "aria-hidden": "true",
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    "stroke-width": "1.8",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
  }))
    svg.setAttribute(key, value);
  if (Object.hasOwn(paths, key)) {
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute("d", paths[key]);
    svg.append(path);
  } else {
    svg.innerHTML = Object.hasOwn(shapes, key) ? shapes[key] : shapes.circle;
  }
  return svg;
}
function button(title, css, click, ...content) {
  const b = node("button", css, ...content);
  b.type = "button";
  b.title = title;
  b.setAttribute("aria-label", title);
  b.onclick = click;
  return b;
}
const tabIcons = {
  favorites: "Favorites",
  scenes: "Scenes",
  status: "Status",
  house: "Home",
  lock: "Lock",
  lightbulb: "Lighting",
  trees: "Garden",
  waves: "Pool",
  "shield-check": "Security",
  "car-front": "Car",
  sun: "Sun",
  moon: "Moon",
};
const itemIcons = {
  auto: "Match state",
  garage: "Garage",
  gate: "Gate",
  lock: "Lock",
  arrive: "Arrive home",
  leave: "Leave home",
  porch: "Light",
  off: "Power",
  house: "Home",
  sun: "Sun",
  moon: "Moon",
  waves: "Pool",
  trees: "Garden",
  "shield-check": "Alarm",
  "car-front": "Car",
};
const defaults = () =>
  ["favorites", "scenes", "status"].map((icon) => ({
    title: tabIcons[icon],
    icon,
    mode: icon === "status" ? "list" : "grid",
    items: [],
  }));
const domain = (entity) => entity.split(".")[0];
const toggle = { toggle: "Toggle", on: "Turn on", off: "Turn off" };
const actions = {
  cover: { toggle: "Open / close", open: "Open only", close: "Close only" },
  light: toggle,
  switch: toggle,
  scene: { run: "Run scene" },
  script: { run: "Run script" },
  lock: {},
  alarm_control_panel: {},
  sensor: {},
  binary_sensor: {},
};
const choices = (id) => ({ ...actions[domain(id)], status: "Show status only" });
const text = (value, max) =>
  Array.from(
    String(value)
      .replace(/[^\p{L}\p{M}\p{N}\p{P}\p{S} ]/gu, " ")
      .trim(),
  )
    .slice(0, max)
    .join("")
    .trim();
const goodName = (name, max) => name && name === text(name, max);
const entityName = (id, state) => state?.attributes?.friendly_name || id.split(".")[1].replaceAll("_", " ");
function makeItem(id, state, readOnly) {
  const action = readOnly ? "status" : Object.keys(choices(id))[0];
  return {
    entity: id,
    label: text(entityName(id, state), 24) || text(id, 24),
    icon: "auto",
    action,
    confirm: action !== "status" && domain(id) === "cover",
  };
}
function glyph(id, state) {
  const kind = state?.attributes?.device_class;
  switch (domain(id)) {
    case "cover": {
      const gate = kind === "gate";
      if (state?.state === "open") return gate ? "gateOpen" : "garageOpen";
      return gate ? "gate" : "garage";
    }
    case "light":
      return state?.state === "on" ? "on" : "porch";
    case "switch":
      return "off";
    case "scene":
      return "scenes";
    case "script":
      return "circle";
    case "lock":
      return "lock";
    case "alarm_control_panel":
      return "shield-check";
    case "binary_sensor":
      return kind === "moisture" ? "droplet" : "door-closed";
    default:
      return kind === "temperature" ? "thermometer" : "activity";
  }
}
function status(hass, item) {
  const state = hass.states[item.entity];
  if (!state || state.state === "unavailable") return "Unavailable";
  if (item.action === "run") {
    if (domain(item.entity) === "script" && state.state === "on") return "Running";
    return actions[domain(item.entity)].run;
  }
  const formatted = hass.formatEntityState?.(state);
  if (formatted) return formatted.charAt(0).toUpperCase() + formatted.slice(1);
  const value = String(state.state).replaceAll("_", " ");
  return value.charAt(0).toUpperCase() + value.slice(1) + (state.attributes?.unit_of_measurement || "");
}
function field(label, id, child) {
  const caption = node("label", "label", label);
  caption.htmlFor = id;
  return node("div", null, caption, child);
}
function select(label, id, values, value, change, displayIcon) {
  const select = node("select");
  select.id = id;
  const name = node("span", "grow");
  const box = node("div", "field", name, icon("chevron-down"), select);
  for (const [key, title] of Object.entries(values)) select.add(new Option(title, key));
  select.value = value;
  function draw() {
    name.textContent = values[select.value];
    if (displayIcon) {
      if (box.firstChild !== name) box.firstChild.remove();
      box.prepend(icon(displayIcon(select.value)));
    }
  }
  draw();
  select.onchange = () => {
    draw();
    change?.(select.value);
  };
  return field(label, id, box);
}

// A draft, selection and undo history for each phone. Nothing persists until the user saves.
function draft(phone) {
  const tabs = phone.revision ? phone.tabs : defaults();
  return { tabs: structuredClone(tabs), tab: 0, index: 0, before: [], after: [] };
}
const snapshot = ({ tabs, tab, index }) => structuredClone({ tabs, tab, index });
const changed = (d, p) => JSON.stringify(d.tabs) !== JSON.stringify(p.tabs);
const validId = (id) => /^[a-z_]+\.[a-z0-9_]+$/.test(id) && Object.hasOwn(actions, domain(id));

class ViewAuto extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = "<style>" + styles + "</style>" + template;
    this.$ = (id) => this.shadowRoot.getElementById(id);
    this.menu = this.shadowRoot.querySelector("ha-menu-button");
    this.shadowRoot.querySelectorAll("[data-ic]").forEach((el) => el.replaceWith(icon(el.dataset.ic)));
    this.epoch = 0;
    this.drafts = new Map();
    this.$("phone").onchange = () => this.choosePhone(this.$("phone").value);
    this.$("undo").onclick = () => this.restore("before", "after");
    this.$("redo").onclick = () => this.restore("after", "before");
    this.$("save").onclick = () => this.save();
    this.$("newTab").onclick = () => this.editTab();
    this.$("add").onclick = () => this.pick(true);
    this.$("expand").onclick = () => this.zoom();
    this.$("zoom").onclose = () => {
      this.$("inspect").before(this.$("preview"));
      this.$("preview").classList.remove("large");
      this.expandButton(false);
      this.$("expand").focus({ preventScroll: true });
    };
    for (const [a, b] of [
      ["wide", "compact"],
      ["night", "day"],
    ]) {
      for (const id of [a, b])
        this.$(id).onclick = () => {
          this.$("car").classList.toggle(b, id === b);
          this.$(a).setAttribute("aria-pressed", id === a);
          this.$(b).setAttribute("aria-pressed", id === b);
        };
    }
    this.$("provision").onclick = () => this.provisionTablet();
    this.$("apps").onclick = (event) => {
      if (this.unsaved() && !window.confirm("Leave the editor and discard unsaved changes?"))
        event.preventDefault();
    };
    this.beforeUnload = (event) => {
      if (this.unsaved()) {
        event.preventDefault();
        event.returnValue = true;
      }
    };
  }

  set narrow(value) {
    this.menu.narrow = value;
  }

  set hass(value) {
    const old = this._hass;
    this._hass = value;
    this.menu.hass = value;
    this.$("provision").hidden = value.user?.is_admin !== true;
    if (this.$("provision").hidden && this.$("dialog").querySelector(".enrollment"))
      this.$("dialog").close();
    this.toggleAttribute(
      "dark",
      value.themes?.darkMode ?? window.matchMedia("(prefers-color-scheme: dark)").matches,
    );
    if (!this.isConnected) return;
    if (!old || old.connection !== value.connection || old.user?.id !== value.user?.id) {
      this.load();
    } else if (
      this.d &&
      this.current.items.some((it) => old.states[it.entity] !== value.states[it.entity])
    ) {
      // Do not recreate the inspector, focus or drag handles when HA state updates arrive.
      this.renderStates();
    }
  }

  connectedCallback() {
    window.addEventListener("beforeunload", this.beforeUnload);
    if (this._hass) this.load();
  }

  disconnectedCallback() {
    window.removeEventListener("beforeunload", this.beforeUnload);
    this.epoch++;
    this.$("dialog").close();
    this.$("zoom").close();
    clearTimeout(this.timer);
  }

  get current() {
    return this.d.tabs[this.d.tab];
  }
  get selected() {
    return this.current.items[this.d.index];
  }
  get phone() {
    return this.phones.find((p) => p.id === this.$("phone").value);
  }
  unsaved() {
    return this.phones?.some((p) => {
      const d = this.drafts.get(p.id);
      return d && changed(d, p.revision ? p : { tabs: defaults() });
    });
  }

  notice(message, retry) {
    this.$("message").hidden = !message;
    this.$("notice").textContent = message || "";
    this.$("retry").hidden = !retry;
    this.$("retry").onclick = retry || null;
  }
  toast(message) {
    clearTimeout(this.timer);
    this.$("toast").hidden = false;
    this.$("toast").textContent = message;
    this.timer = setTimeout(() => (this.$("toast").hidden = true), 3200);
  }

  async load(preferred) {
    const epoch = ++this.epoch;
    this.$("dialog").close();
    this.$("zoom").close();
    this.$("workspace").hidden = true;
    this.$("workspace").inert = false;
    this.$("toast").hidden = true;
    this.$("phone").replaceChildren();
    this.phones = [];
    this.drafts.clear();
    this.d = null;
    this.busy = false;
    this.buttons();
    this.notice("Loading View phones…");
    const retry = () => this.load(preferred);
    let phones;
    try {
      ({ phones } = await this._hass.callWS({ type: "smartqasa_view/v1/auto_list" }));
    } catch (error) {
      if (epoch === this.epoch)
        this.notice(
          error?.code === "not_authorized"
            ? "Administrator access is required to edit Android Auto."
            : "Could not load View phones. Check your connection.",
          retry,
        );
      return;
    }
    if (this.epoch !== epoch) return;
    if (!phones?.length) {
      this.notice("Register a View phone with this home to set up Android Auto.", retry);
      return;
    }
    this.phones = phones;
    this.$("phone").replaceChildren(...phones.map((p) => new Option(p.name, p.id)));
    this.$("workspace").hidden = false;
    this.choosePhone(phones.find((p) => p.id === preferred)?.id || phones[0].id);
  }

  choosePhone(id) {
    this.$("phone").value = id;
    const phone = this.phone;
    this.$("phoneName").textContent = phone.name;
    this.$("connected").textContent = phone.connected ? "Connected" : "Offline";
    this.$("connected").classList.toggle("offline", !phone.connected);
    this.d = this.drafts.get(id) || draft(phone);
    this.drafts.set(id, this.d);
    this.notice();
    if (this.d.conflict) this.conflict();
    this.render();
  }

  conflict() {
    this.d.conflict = true;
    this.notice("This layout changed elsewhere. Refresh to load the latest version.", () => {
      if (window.confirm("Refresh all phones and discard unsaved changes?")) this.load(this.phone.id);
    });
  }

  async save() {
    const phone = this.phone;
    if (!phone || this.$("save").disabled) return;
    const epoch = this.epoch;
    this.busy = true;
    this.$("workspace").inert = true;
    this.notice();
    this.buttons();
    try {
      const result = await this._hass.callWS({
        type: "smartqasa_view/v1/auto_save",
        phone: phone.id,
        revision: phone.revision,
        tabs: structuredClone(this.d.tabs),
      });
      if (epoch !== this.epoch) return;
      this.phones[this.phones.indexOf(phone)] = result;
      this.$("connected").textContent = result.connected ? "Connected" : "Offline";
      this.$("connected").classList.toggle("offline", !result.connected);
      this.toast(
        result.connected ? "Layout saved." : "Layout saved. This phone will sync when it reconnects.",
      );
    } catch (error) {
      if (epoch !== this.epoch) return;
      if (error?.code === "conflict") this.conflict();
      else if (error?.code === "not_authorized")
        this.notice("Administrator access is required to save this layout.");
      else if (error?.code === "invalid_layout")
        this.notice("Check the tab names, labels and selected entities before saving.");
      else this.notice("Could not save. Check your connection and try again.");
    } finally {
      if (epoch === this.epoch) {
        this.busy = false;
        this.$("workspace").inert = false;
        this.buttons();
      }
    }
  }

  buttons() {
    const d = this.d;
    this.$("undo").disabled = this.busy || !d?.before.length;
    this.$("redo").disabled = this.busy || !d?.after.length;
    this.$("save").disabled = this.busy || !d || d.conflict || !changed(d, this.phone);
    this.$("save").setAttribute("aria-busy", this.busy);
    this.$("newTab").disabled = !d || d.tabs.length >= 4;
    this.$("add").disabled = !d || this.current.items.length >= 6;
  }
  checkpoint() {
    this.d.before.push(snapshot(this.d));
    if (this.d.before.length > 60) this.d.before.shift();
    this.d.after = [];
  }
  restore(source, target) {
    const d = this.d;
    if (!d?.[source].length || this.busy) return;
    d[target].push(snapshot(d));
    Object.assign(d, d[source].pop());
    this.render();
  }
  chooseTab(index) {
    this.d.tab = index;
    this.d.index = 0;
    this.render();
  }
  chooseItem(index) {
    this.d.index = index;
    this.render();
    if (this.$("zoom").open) this.$("zoom").close();
    if (this.clientWidth <= 885) this.$("inspect").scrollIntoView({ block: "nearest" });
  }
  move(tabs, from, to) {
    const data = tabs ? this.d.tabs : this.current.items;
    if (to === from || !data[to] || !data[from]) return;
    this.checkpoint();
    const current = this.current,
      selected = this.selected;
    data.splice(to, 0, data.splice(from, 1)[0]);
    this.d.tab = this.d.tabs.indexOf(current);
    this.d.index = Math.max(0, current.items.indexOf(selected));
    this.render();
    this.$(tabs ? "tabList" : "items")
      .children[to].querySelector(".grip")
      .focus();
  }
  grip(tabs, i, title, root) {
    const data = tabs ? this.d.tabs : this.current.items;
    const handle = button(
      "Reorder " + title,
      "grip",
      () => {
        if (dragged) {
          dragged = false;
          return;
        }
        const positions = node("div", "results");
        data.forEach((entry, j) => {
          const label = "Position " + (j + 1) + " · " + (tabs ? entry.title : entry.label);
          const b = button(
            label,
            null,
            () => {
              this.$("dialog").close();
              this.move(tabs, i, j);
            },
            icon("arrow-up-down"),
            label,
          );
          b.dataset.move = j;
          b.disabled = i === j;
          positions.append(b);
        });
        this.popup("Move " + title, positions);
      },
      icon("grip-vertical"),
    );
    handle.disabled = data.length < 2;
    handle.onkeydown = (event) => {
      if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
      event.preventDefault();
      this.move(tabs, i, i + (event.key === "ArrowUp" ? -1 : 1));
    };
    let pointer, start, target, dragged;
    const clear = () => {
      pointer = undefined;
      for (const row of root.children) row.classList.remove("dragging", "target", "after");
    };
    handle.onpointerdown = (event) => {
      if (!event.isPrimary || event.button !== 0) return;
      pointer = event.pointerId;
      handle.setPointerCapture(pointer);
      start = event.clientY;
      target = i;
      dragged = false;
    };
    handle.onpointermove = (event) => {
      if (pointer !== event.pointerId || (!dragged && Math.abs(event.clientY - start) < 5)) return;
      dragged = true;
      const list = [...root.children];
      target = list.findIndex((row) => event.clientY < row.getBoundingClientRect().bottom);
      if (target < 0) target = list.length - 1;
      list.forEach((row, j) => {
        row.classList.toggle("dragging", i === j);
        row.classList.toggle("target", j === target && target < i);
        row.classList.toggle("after", j === target && target > i);
      });
    };
    handle.onpointerup = (event) => {
      if (pointer !== event.pointerId) return;
      clear();
      if (dragged) this.move(tabs, i, target);
    };
    handle.onlostpointercapture = handle.onpointercancel = clear;
    return handle;
  }

  list(tabs) {
    const root = this.$(tabs ? "tabList" : "items");
    const data = tabs ? this.d.tabs : this.current.items;
    root.replaceChildren();
    if (!data.length) root.append(node("div", "empty", "Add your first control."));
    data.forEach((entry, i) => {
      const title = tabs ? entry.title : entry.label;
      const row = node("div", tabs ? "control" : "control entry");
      const active = i === (tabs ? this.d.tab : this.d.index);
      row.classList.toggle("pick", active);
      const info = node("span", "info", node("span", null, title));
      if (!tabs) info.append(node("small", null, entry.entity));
      const choose = button(
        title,
        "choose",
        () => {
          if (tabs) this.chooseTab(i);
          else this.chooseItem(i);
        },
        node("span", "itemicon", icon(tabs ? entry.icon : this.image(entry))),
        info,
      );
      choose.setAttribute("aria-pressed", active);
      if (tabs) choose.append(node("span", "badge", String(entry.items.length)));
      row.append(
        this.grip(tabs, i, title, root),
        choose,
        button(
          "Edit " + title,
          "iconbtn",
          () => {
            if (tabs) this.editTab(i);
            else this.chooseItem(i);
          },
          icon(tabs ? "ellipsis" : "chevron-right"),
        ),
      );
      root.append(row);
    });
  }

  image(item) {
    return item.icon === "auto" ? glyph(item.entity, this._hass.states[item.entity]) : item.icon;
  }
  preview() {
    const nav = this.$("carTabs");
    const brand = node("div", "logo");
    brand.innerHTML = logo;
    nav.replaceChildren(brand);
    this.d.tabs.forEach((tab, i) => {
      const b = button(
        tab.title,
        null,
        () => this.chooseTab(i),
        icon(tab.icon),
        node("span", null, tab.title),
      );
      b.setAttribute("aria-current", i === this.d.tab);
      nav.append(b);
    });
    const tab = this.current;
    const tiles = this.$("tiles");
    tiles.replaceChildren();
    tiles.className =
      "tiles" +
      (tab.mode === "list"
        ? " list"
        : tab.items.length > 4
          ? " more"
          : tab.items.length === 3
            ? " three"
            : "");
    if (!tab.items.length) tiles.append(node("div", "empty", "Add a control to this tab"));
    tiles.style.gridTemplateColumns =
      tab.items.length > 0 && tab.items.length < 3 && tab.mode === "grid"
        ? "repeat(" + tab.items.length + ",minmax(0,1fr))"
        : "";
    tab.items.forEach((item, index) => {
      tiles.append(
        button(
          "Edit " + item.label,
          "tile",
          () => this.chooseItem(index),
          node("span", "glyph"),
          node("b", null, item.label),
          node("small"),
        ),
      );
    });
    this.renderStates();
  }
  renderStates() {
    this.current.items.forEach((item, index) => {
      const tile = this.$("tiles").children[index];
      const state = this._hass.states[item.entity];
      const run = item.action === "run";
      tile.classList.toggle("scene", run && state && state.state !== "unavailable");
      tile.classList.toggle(
        "lit",
        !run && ["on", "open", "opening", "closing", "unlocked"].includes(state?.state),
      );
      tile.classList.toggle("alert", state?.state === "triggered");
      tile.querySelector(".glyph").replaceChildren(icon(this.image(item)));
      tile.querySelector("small").textContent = status(this._hass, item);
      this.$("items")
        .children[index].querySelector(".itemicon")
        .replaceChildren(icon(this.image(item)));
    });
    if (this.selected && this.$("glyph")) {
      const id = this.selected.entity;
      this.$("glyph").parentElement.firstChild.replaceWith(icon(this.image(this.selected)));
      this.$("entity").firstChild.replaceWith(icon(glyph(id, this._hass.states[id])));
    }
  }
  expandButton(expanded) {
    const el = this.$("expand");
    el.replaceChildren(icon(expanded ? "minimize-2" : "maximize-2"));
    el.title = expanded ? "Close preview" : "Expand preview";
    el.setAttribute("aria-label", el.title);
  }
  zoom() {
    const dialog = this.$("zoom");
    if (dialog.open) {
      dialog.close();
      return;
    }
    this.$("preview").classList.add("large");
    this.expandButton(true);
    dialog.append(this.$("preview"));
    dialog.showModal();
  }
  popup(title, ...content) {
    const dialog = this.$("dialog");
    const heading = node("h2", null, title);
    heading.id = "dialogTitle";
    dialog.replaceChildren(
      node(
        "div",
        "heading",
        heading,
        button("Close", "iconbtn", () => dialog.close(), icon("x")),
      ),
      ...content,
    );
    dialog.showModal();
  }
  provisionTablet() {
    const hass = this._hass;
    if (!this.isConnected || hass?.user?.is_admin !== true) return;
    const dialog = this.$("dialog");
    const channel = node("select", null, new Option("Stable", "stable"), new Option("Beta", "beta"));
    const code = node("div", "code");
    const status = node("div", "verification");
    status.setAttribute("role", "status");
    status.setAttribute("aria-atomic", "true");
    const retry = button("Retry", "plain", () => load(), "Retry");
    const card = node(
      "div",
      "enrollment",
      node("p", null, "View Kiosk for Home Assistant"),
      node("label", null, "Release channel", channel),
      code,
      status,
      node("p", "muted", "On a new or factory-reset tablet, tap the Android welcome screen six times in one spot. Scan this code and connect to Wi-Fi. Android downloads View Kiosk and grants Device Owner access during setup."),
      retry,
    );
    let request = 0;
    const load = async () => {
      const ticket = ++request;
      const choice = channel.value;
      const current = () =>
        ticket === request && dialog.open && card.isConnected && channel.value === choice &&
        this._hass?.connection === hass.connection && this._hass.user?.id === hass.user.id &&
        this._hass.user?.is_admin === true;
      if (!current()) return;
      code.replaceChildren();
      retry.disabled = true;
      status.className = "verification";
      status.textContent = "Checking the " + channel.selectedOptions[0].text + " release…";
      try {
        const result = await hass.callWS({
          type: "smartqasa_view/v1/provision_tablet",
          channel: choice,
        });
        if (!current()) return;
        const { version, image, cached, verified_at } = result;
        if (
          result.channel !== choice || typeof version !== "string" || !version.trim() ||
          typeof cached !== "boolean" || typeof verified_at !== "string" ||
          !Number.isFinite(Date.parse(verified_at)) || typeof image !== "string" ||
          !/^data:image\/png;base64,iVBORw0KGgo[A-Za-z0-9+/]*={0,2}$/.test(image)
        ) throw new Error("Invalid enrollment response");
        const qr = new Image();
        qr.alt = "Scan to provision View Kiosk " + version;
        qr.src = image;
        await qr.decode();
        if (!current()) return;
        if (qr.naturalWidth !== qr.naturalHeight) throw new Error("Invalid code dimensions");
        code.replaceChildren(qr);
        status.replaceChildren(
          node("strong", null, channel.selectedOptions[0].text + " · " + version),
          node("span", "muted", "Verified " + new Date(verified_at).toLocaleString()),
        );
        if (cached)
          status.append(node("span", "cached", "Showing the last verified code. Retry online to check for a newer release."));
      } catch (error) {
        if (!current()) return;
        status.classList.add("error");
        switch (error?.code) {
          case "unauthorized":
          case "not_authorized":
            status.textContent = "Open SmartQasa View with a Home Assistant administrator account.";
            break;
          case "unknown_command":
            status.textContent = "Update the SmartQasa View integration to provision tablets.";
            break;
          case "not_loaded":
            status.textContent = "The SmartQasa View integration is not ready. Retry after it loads.";
            break;
          case "enrollment_withdrawn":
            status.textContent = "This release was withdrawn. Retry when a replacement is available.";
            break;
          default:
            status.textContent = "No verified code is available. Check this home’s internet connection and retry.";
        }
      } finally {
        if (current()) retry.disabled = false;
      }
    };
    channel.onchange = load;
    this.popup("Provision Tablet", card);
    dialog.addEventListener("close", () => card.remove(), { once: true });
    load();
  }

  editTab(i) {
    const d = this.d;
    const adding = i === undefined;
    const tab = adding ? { title: "", mode: "grid", icon: "house", items: [] } : d.tabs[i];
    const form = node("form");
    form.id = "tabForm";
    const title = node("input");
    title.id = "title";
    title.required = true;
    title.value = tab.title;
    title.placeholder = "Outdoor";
    title.oninput = () => title.setCustomValidity("");
    const controls = node("div", "actions");
    const dialog = this.$("dialog");
    if (!adding && d.tabs.length > 2) {
      const remove = button(
        "Remove tab",
        "danger",
        () => {
          this.checkpoint();
          d.tabs.splice(i, 1);
          dialog.close();
          this.chooseTab(Math.max(0, i - 1));
          this.toast("Tab removed. Use Undo to restore it.");
        },
        "Remove tab",
      );
      remove.id = "deleteTab";
      controls.append(remove);
    }
    const cancel = button("Cancel", "plain", () => dialog.close(), "Cancel");
    cancel.id = "cancel";
    controls.append(cancel, node("button", "primary", adding ? "Add tab" : "Done"));
    form.append(
      field("Tab name", "title", node("div", "field", title)),
      select("Icon", "tabIcon", tabIcons, tab.icon, null, (key) => key),
      select("Layout", "format", { grid: "Grid", list: "List" }, tab.mode),
      controls,
    );
    form.onsubmit = (event) => {
      event.preventDefault();
      const name = title.value.trim();
      if (
        !goodName(name, 14) ||
        d.tabs.some((t, j) => i !== j && t.title.toLowerCase() === name.toLowerCase())
      ) {
        title.setCustomValidity("Choose a unique name of 1–14 printable characters.");
        title.reportValidity();
        return;
      }
      this.checkpoint();
      tab.title = name;
      tab.mode = this.$("format").value;
      tab.icon = this.$("tabIcon").value;
      if (adding) d.tabs.push(tab);
      dialog.close();
      this.chooseTab(adding ? d.tabs.length - 1 : i);
    };
    this.popup(adding ? "Add tab" : "Edit tab", form);
    title.focus();
  }

  pick(adding) {
    const items = this.current.items;
    const query = node("input");
    query.type = "search";
    query.id = "search";
    query.placeholder = "Search entities";
    query.setAttribute("aria-label", query.placeholder);
    const results = node("div", "results");
    results.id = "results";
    const catalog = Object.entries(this._hass.states)
      .filter(
        ([id]) =>
          validId(id) && !items.some((entry, i) => entry.entity === id && (adding || i !== this.d.index)),
      )
      .map(([id, state]) => ({ id, name: String(entityName(id, state)) }))
      .sort((a, b) => a.name.localeCompare(b.name));
    const search = () => {
      const term = query.value.toLowerCase().trim();
      const matching = catalog.filter(({ id, name }) => (id + " " + name).toLowerCase().includes(term));
      results.replaceChildren();
      results.scrollTop = 0;
      if (!matching.length) results.append(node("div", "empty", "No other matching entities."));
      const page = (start) => {
        for (const { id, name } of matching.slice(start, start + 60)) {
          const pick = button(
            name,
            null,
            () => {
              this.checkpoint();
              if (adding) this.d.index = items.length;
              items[this.d.index] = makeItem(id, this._hass.states[id], this.current.mode === "list");
              this.$("dialog").close();
              this.render();
            },
            icon(glyph(id, this._hass.states[id])),
            node("span", "info", node("span", null, name), node("small", null, id)),
          );
          pick.dataset.entity = id;
          results.append(pick);
        }
        if (start + 60 < matching.length) {
          const more = button(
            "Show more",
            "tiny",
            () => {
              more.remove();
              page(start + 60);
            },
            "Show more",
          );
          results.append(more);
        }
      };
      page(0);
    };
    this.popup(
      adding ? "Add control" : "Choose an entity",
      node("div", "field", icon("search"), query),
      results,
    );
    query.oninput = search;
    search();
    query.focus();
  }

  inspector() {
    const root = this.$("inspect");
    const item = this.selected;
    if (!item) {
      const add = button("Choose an entity", "tiny", () => this.pick(true), "Choose an entity");
      add.id = "startAdd";
      root.replaceChildren(node("div", "empty", node("h2", null, "Empty tab"), add));
      return;
    }
    const remove = button(
      "Remove",
      "danger",
      () => {
        this.checkpoint();
        const entries = this.current.items;
        entries.splice(this.d.index, 1);
        this.d.index = Math.max(0, Math.min(this.d.index, entries.length - 1));
        this.render();
        this.toast("Control removed. Use Undo to restore it.");
      },
      icon("trash-2"),
      "Remove",
    );
    remove.id = "remove";
    const id = item.entity;
    const state = this._hass.states[id];
    const entity = button(
      "Choose an entity",
      "field",
      () => this.pick(false),
      icon(glyph(id, state)),
      node("span", "grow", id),
      icon("chevron-down"),
    );
    entity.id = "entity";
    const label = node("input");
    label.id = "label";
    label.value = item.label;
    let typing = false;
    label.oninput = () => {
      if (!typing) this.checkpoint();
      typing = true;
      if (Array.from(label.value).length > 24) label.value = Array.from(label.value).slice(0, 24).join("");
      item.label = text(label.value, 24) || text(entityName(id, state), 24) || text(id, 24);
      this.list(false);
      this.preview();
      this.buttons();
    };
    label.onblur = () => {
      typing = false;
      label.value = item.label;
    };
    const fields = node(
      "div",
      "fields",
      field("Home Assistant entity", "entity", entity),
      field("Display name", "label", node("div", "field", label)),
      select(
        "Icon",
        "glyph",
        itemIcons,
        item.icon,
        (value) => {
          this.checkpoint();
          item.icon = value;
          this.render();
        },
        (key) => (key === "auto" ? glyph(id, state) : key),
      ),
      select("Tap action", "action", choices(id), item.action, (value) => {
        this.checkpoint();
        item.action = value;
        if (value === "status") item.confirm = false;
        else if (domain(id) === "cover") item.confirm = true;
        this.render();
      }),
    );
    const confirm = button("Require confirmation", "toggle", () => {
      this.checkpoint();
      item.confirm = !item.confirm;
      confirm.setAttribute("aria-checked", item.confirm);
      this.buttons();
    });
    confirm.id = "confirm";
    confirm.disabled = item.action === "status";
    confirm.setAttribute("role", "switch");
    confirm.setAttribute("aria-checked", item.confirm);
    const note = confirm.disabled
      ? "This control only displays its current state."
      : "Ask before sending this command from the car.";
    root.replaceChildren(
      node("div", "heading", node("h2", null, "Edit control"), remove),
      fields,
      node(
        "div",
        "line",
        node("div", null, node("b", null, "Require confirmation"), node("small", null, note)),
        confirm,
      ),
    );
  }
  render() {
    this.$("tabName").textContent = this.current.title;
    this.list(true);
    this.list(false);
    this.inspector();
    this.preview();
    this.buttons();
  }
}
if (!customElements.get("smartqasa-view-auto")) customElements.define("smartqasa-view-auto", ViewAuto);

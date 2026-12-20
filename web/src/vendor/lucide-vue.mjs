/* Lucide for Vue 1.90.0, selected icons. See lucide.LICENSE. */
import{h as ae}from"vue";import{h as E}from"vue";var s={xmlns:"http://www.w3.org/2000/svg",width:24,height:24,viewBox:"0 0 24 24",fill:"none",stroke:"currentColor","stroke-width":2,"stroke-linecap":"round","stroke-linejoin":"round"};var T=(...a)=>{let e=new Set;for(let d of a)if(typeof d=="string")for(let o of d.split(/\s+/))o&&e.add(o);return[...e].join(" ")};function y(a){return a!=null}function H(a,e={}){let d=e.attributeNames??{},o=u=>d[u]??u,f=a.size??a.width??s.width,L=a.size??a.height??s.height,m=a.aliases?.filter(u=>typeof u=="string"&&u.trim()!=="").map(u=>`lucide-${u}`)??[],I=[...a.name?[`lucide-${a.name}`]:[],...m],x=e.className?.split(" ").filter(Boolean)??[],C=e.includeDefaultClasses===!1?T(...x):T("lucide",...I,...x),l=e.strokeWidth??s["stroke-width"];if(e.absoluteStrokeWidth){let u=Number(l)*Number(a.size??a.width??s.width)/Number(e.size??e.width??s.width);Number.isFinite(u)&&(l=u)}return["svg",{...Object.entries(s).reduce((u,[c,r])=>(u[o(c)]=r,u),{}),..."color"in e&&e.color&&{[o("stroke")]:e.color},..."size"in e&&y(e.size)&&{[o("width")]:e.size,[o("height")]:e.size},..."width"in e&&y(e.width)&&{[o("width")]:e.width},..."height"in e&&y(e.height)&&{[o("height")]:e.height},[o("stroke-width")]:l,...C&&{[o("class")]:C},[o("viewBox")]:`0 0 ${f} ${L}`,...e.hasA11yProp===!1?{[o("aria-hidden")]:"true"}:{},..."attributes"in e&&e.attributes},a.node.map(u=>{let[c,r,S]=u,n=e.nonScalingStroke?{[o("vector-effect")]:"non-scaling-stroke",...r}:r;return S?[c,n,S]:[c,n]})]}var U=a=>{if(a==null||typeof a!="object")return!1;for(let e in a)if(Object.prototype.hasOwnProperty.call(a,e)&&(e.startsWith("aria-")||e==="role"||e==="title")&&a[e]!=null)return!0;return!1};var p=a=>a==="";var v=a=>(a.match(/\d+[xX]\d+|[A-Z]?[a-z]+|[A-Z]|\d+/g)??[]).join("-").toLowerCase();import{provide as we,inject as $}from"vue";var ee=Symbol("lucide-icons");function O(){return $(ee,{})}var G=({name:a,iconNode:e,"icon-node":d,icon:o={name:a&&v(a),node:e??d??[],size:24,aliases:[]},absoluteStrokeWidth:f,"absolute-stroke-width":L,nonScalingStroke:m,"non-scaling-stroke":I,strokeWidth:x,"stroke-width":C,size:l,width:b=l,height:u=l,color:c,...r},{slots:S})=>{let{size:n,color:V,strokeWidth:W=2,absoluteStrokeWidth:z=!1,nonScalingStroke:X=!1,class:N=""}=O(),K=p(f)||p(L)||f===!0||L===!0||z===!0,Z=p(m)||p(I)||m===!0||I===!0||X===!0;delete r.class;let J=S.default?.(),[,Q,_=[]]=H(o,{color:c??V,width:b??l??n,height:u??l??n,strokeWidth:x??C??W,absoluteStrokeWidth:K,nonScalingStroke:Z,className:N,hasA11yProp:U(r),attributes:r});return E("svg",Q,[..._.map(([j,Y])=>E(j,Y)),...J??[]])};function t(a,e=[]){let d=typeof a=="string"?{name:a,node:e}:a;return(o,{slots:f})=>ae(G,{...o,icon:d},f.default?{default:f.default}:void 0)}var te={name:"audio-lines",size:24,node:[["path",{d:"M2 10v3",key:"1fnikh"}],["path",{d:"M6 6v11",key:"11sgs0"}],["path",{d:"M10 3v18",key:"yhl04a"}],["path",{d:"M14 8v7",key:"3a1oy3"}],["path",{d:"M18 5v13",key:"123xd1"}],["path",{d:"M22 10v3",key:"154ddg"}]]},h=t(te);var oe={name:"chevron-up",size:24,node:[["path",{d:"m18 15-6-6-6 6",key:"153udz"}]]},g=t(oe);var ue={name:"eighth-note",size:24,node:[["path",{d:"m19 6-5.2-3.9a.5.5 0 0 0-.8.4V18",key:"nsdg4r"}],["circle",{cx:"9",cy:"18",r:"4",key:"1972g7"}]],aliases:["music-2"]},i=t(ue);var de={name:"maximize",size:24,node:[["path",{d:"M8 3H5a2 2 0 0 0-2 2v3",key:"1dcmit"}],["path",{d:"M21 8V5a2 2 0 0 0-2-2h-3",key:"1e4gt3"}],["path",{d:"M3 16v3a2 2 0 0 0 2 2h3",key:"wsl5sc"}],["path",{d:"M16 21h3a2 2 0 0 0 2-2v-3",key:"18trek"}]]},k=t(de);var le={name:"minimize",size:24,node:[["path",{d:"M8 3v3a2 2 0 0 1-2 2H3",key:"hohbtr"}],["path",{d:"M21 8h-3a2 2 0 0 1-2-2V3",key:"5jw1f3"}],["path",{d:"M3 16h3a2 2 0 0 1 2 2v3",key:"198tvr"}],["path",{d:"M16 21v-3a2 2 0 0 1 2-2h3",key:"ph8mxp"}]]},P=t(le);var re={name:"pause",size:24,node:[["rect",{x:"14",y:"3",width:"5",height:"18",rx:"1",key:"kaeet6"}],["rect",{x:"5",y:"3",width:"5",height:"18",rx:"1",key:"1wsw3u"}]]},w=t(re);var fe={name:"play",size:24,node:[["path",{d:"M5 5a2 2 0 0 1 3.008-1.728l11.997 6.998a2 2 0 0 1 .003 3.458l-12 7A2 2 0 0 1 5 19z",key:"10ikf1"}]]},A=t(fe);var se={name:"rotate-ccw",size:24,node:[["path",{d:"M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8",key:"1357e3"}],["path",{d:"M3 3v5h5",key:"1xhq8a"}]]},B=t(se);var ie={name:"skip-back",size:24,node:[["path",{d:"M17.971 4.285A2 2 0 0 1 21 6v12a2 2 0 0 1-3.029 1.715l-9.997-5.998a2 2 0 0 1-.003-3.432z",key:"15892j"}],["path",{d:"M3 20V4",key:"1ptbpl"}]]},D=t(ie);var ce={name:"skip-forward",size:24,node:[["path",{d:"M21 4v16",key:"7j8fe9"}],["path",{d:"M6.029 4.285A2 2 0 0 0 3 6v12a2 2 0 0 0 3.029 1.715l9.997-5.998a2 2 0 0 0 .003-3.432z",key:"zs4d6"}]]},M=t(ce);var ne={name:"volume-2",size:24,node:[["path",{d:"M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z",key:"uqj9uw"}],["path",{d:"M16 9a5 5 0 0 1 0 6",key:"1q6k2b"}],["path",{d:"M19.364 18.364a9 9 0 0 0 0-12.728",key:"ijwkga"}]]},F=t(ne);var pe={name:"volume-x",size:24,node:[["path",{d:"M11 4.702a.7.7 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.7.7 0 0 0 11 19.298z",key:"1p7khw"}],["path",{d:"m16.5 14.5 5-5",key:"cul3yw"}],["path",{d:"m16.5 9.5 5 5",key:"1akey5"}]]},q=t(pe);var Le={name:"x",size:24,node:[["path",{d:"M18 6 6 18",key:"1bl5f8"}],["path",{d:"m6 6 12 12",key:"d8bk6v"}]]},R=t(Le);export{h as AudioLines,g as ChevronUp,k as Maximize,P as Minimize,i as Music2,w as Pause,A as Play,B as RotateCcw,D as SkipBack,M as SkipForward,F as Volume2,q as VolumeX,R as X};
export const BunnyMark = t('bunny-mark', [
  ['path', { d: 'M8 10C5 7 5 2 7.5 2 9.4 2 10.5 6 10.5 8h3c0-2 1.1-6 3-6C19 2 19 7 16 10c2.5 1.1 4 3.1 4 5.5 0 3.4-3.6 6.5-8 6.5s-8-3.1-8-6.5c0-2.4 1.5-4.4 4-5.5Z', key: 'ears-and-head' }],
  ['path', { d: 'M8.5 15h.01m7 0h.01M11 18l1 1 1-1', key: 'face' }],
]);
export const Speech = t('speech', [
  ['path', { d: 'M8.8 20v-4.1l1.9.2a2.3 2.3 0 0 0 2.164-2.1V8.3A5.37 5.37 0 0 0 2 8.25c0 2.8.656 3.054 1 4.55a5.8 5.8 0 0 1 .029 2.758L2 20', key: 'head' }],
  ['path', { d: 'M19.8 17.8a7.5 7.5 0 0 0 .003-10.603M17 15a3.5 3.5 0 0 0-.025-4.975', key: 'voice' }],
]);
export const Captions = t('captions', [
  ['rect', { x: 2, y: 4, width: 20, height: 16, rx: 2, key: 'frame' }],
  ['path', { d: 'M6 12h3m4 0h5M6 16h7m4 0h1', key: 'caption-lines' }],
]);
export const MusicPitch = t('music-pitch', [
  ['circle', { cx: 6, cy: 17, r: 3, key: 'notehead' }],
  ['path', { d: 'M9 17V4l4 2M18 5v14m-3-11 3-3 3 3m-6 8 3 3 3-3', key: 'note-and-arrows' }],
]);
export const Search = t('search', [
  ['circle', { cx: 11, cy: 11, r: 8, key: 'lens' }],
  ['path', { d: 'm21 21-4.35-4.35', key: 'handle' }],
]);
export const Pencil = t('pencil', [
  ['path', { d: 'M21.174 6.812a2 2 0 0 0-3.986-3.986L3.842 16.174a2 2 0 0 0-.5.846l-1.321 4.353a.5.5 0 0 0 .623.623l4.353-1.321a2 2 0 0 0 .846-.5Z', key: 'body' }],
  ['path', { d: 'm15 5 4 4', key: 'tip' }],
]);
export const Trash2 = t('trash-2', [
  ['path', { d: 'M3 6h18', key: 'rim' }],
  ['path', { d: 'M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6', key: 'body' }],
  ['path', { d: 'M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2', key: 'handle' }],
  ['path', { d: 'M10 11v6m4-6v6', key: 'lines' }],
]);
export const MusicPlus = t('music-plus', [
  ['circle', { cx: 6, cy: 18, r: 3, key: 'notehead' }],
  ['path', { d: 'M9 18V5l6-2v5l-6 2M14 17h8m-4-4v8', key: 'note-and-plus' }],
]);
export const Save = t('save', [
  ['path', { d: 'M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z', key: 'body' }],
  ['path', { d: 'M17 21v-8H7v8M7 3v5h8', key: 'panels' }],
]);
export const QrCode = t('qr-code', [
  ['rect', { x: 3, y: 3, width: 6, height: 6, rx: 1, key: 'top-left' }],
  ['rect', { x: 15, y: 3, width: 6, height: 6, rx: 1, key: 'top-right' }],
  ['rect', { x: 3, y: 15, width: 6, height: 6, rx: 1, key: 'bottom-left' }],
  ['path', { d: 'M21 15h-3v-3m-6 6v3m9-3v3h-3m-3-6h.01M12 12h.01m0 0v-3m3 12v-3', key: 'bits' }],
]);
export const Mic = t('mic', [
  ['rect', { x: 9, y: 2, width: 6, height: 13, rx: 3, key: 'capsule' }],
  ['path', { d: 'M5 10v2a7 7 0 0 0 14 0v-2m-7 9v3', key: 'stand' }],
]);
export const Focus = t('focus', [
  ['circle', { cx: 12, cy: 12, r: 3, key: 'center' }],
  ['path', { d: 'M3 7V5a2 2 0 0 1 2-2h2m10 0h2a2 2 0 0 1 2 2v2m0 10v2a2 2 0 0 1-2 2h-2m-10 0H5a2 2 0 0 1-2-2v-2', key: 'corners' }],
]);
export const Ellipsis = t('ellipsis',
  [5, 12, 19].map(cx => ['circle', { cx, cy: 12, r: 1, key: String(cx) }]));
export const GripVertical = t('grip-vertical',
  [9, 15].flatMap(cx => [5, 12, 19].map(cy => ['circle', { cx, cy, r: 1, key: `${cx}-${cy}` }])));
export const ScrollText = t('scroll-text', [
  ['path', { d: 'M15 12h-5', key: 'line-2' }],
  ['path', { d: 'M15 8h-5', key: 'line-1' }],
  ['path', { d: 'M19 17V5a2 2 0 0 0-2-2H4', key: 'top' }],
  ['path', { d: 'M8 21h12a2 2 0 0 0 2-2v-1a1 1 0 0 0-1-1H11a1 1 0 0 0-1 1v1a2 2 0 1 1-4 0V5a2 2 0 1 0-4 0v2a1 1 0 0 0 1 1h3', key: 'body' }],
]);
/**
 * @license @lucide/vue v1.90.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */

export const Settings = t('settings', [
  ['path', { d: 'M10 2h4l.6 2.5 2 .9 2.3-1.1 2 3.5-1.8 1.8v2.8l1.8 1.8-2 3.5-2.3-1.1-2 .9L14 20h-4l-.6-2.5-2-.9-2.3 1.1-2-3.5 1.8-1.8V9.6L3.1 7.8l2-3.5 2.3 1.1 2-.9Z', transform: 'translate(0 1)', key: 'gear' }],
  ['circle', { cx: 12, cy: 12, r: 3, key: 'hub' }],
]);

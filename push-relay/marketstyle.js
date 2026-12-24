export const CSS = `
:root{
  --bg:#050506;--cream:#f4f3f1;--ink:#111113;--muted:rgba(240,240,243,.74);--line:rgba(240,240,245,.14);--line-2:rgba(240,240,245,.34);
  --card:rgba(10,10,12,.84);--card-2:rgba(22,22,25,.92);--on:#9fd0ae;--idle:#dcc491;--dnd:#d99a9a;
  --display:"Unbounded",system-ui,sans-serif;--body:"Onest",system-ui,-apple-system,"Segoe UI",sans-serif;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  --safe-t:calc(env(safe-area-inset-top,0px)*var(--z,1));--safe-b:calc(env(safe-area-inset-bottom,0px)*var(--z,1));
  --gut:max(clamp(16px,3.4vw,48px),env(safe-area-inset-left,0px)*var(--z,1),env(safe-area-inset-right,0px)*var(--z,1));
  --ease:cubic-bezier(.2,.7,.2,1);color-scheme:dark}
*{box-sizing:border-box;min-width:0}
html{background:var(--bg);overscroll-behavior-y:none;-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{margin:0;min-height:100vh;min-height:100lvh;display:flex;flex-direction:column;color:var(--cream);font:17px/1.6 var(--body);overflow-x:hidden;overflow-x:clip;-webkit-font-smoothing:antialiased}
h1,h2,h3,p,ul{margin:0;padding:0}
ul{list-style:none}
a{color:inherit}
::selection{background:var(--cream);color:var(--ink)}
:focus-visible{outline:2px solid var(--cream);outline-offset:4px;border-radius:8px}
.hush{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}

.sky{position:fixed;inset:0;height:100vh;height:100lvh;z-index:-1;overflow:hidden;pointer-events:none;background:radial-gradient(90% 42% at 50% 55%,#24232a 0,#121216 45%,transparent 75%),linear-gradient(#050506,#09090b 50%,#050506)}
.sky canvas{position:absolute;inset:0;width:100%;height:100%}
#svh{position:fixed;left:0;top:0;width:0;height:100vh;height:100svh;visibility:hidden;pointer-events:none}
.planet{position:absolute;right:clamp(-34px,1.4vw,40px);top:clamp(30px,4vh,60px);width:clamp(130px,min(17vw,24vh),300px);height:auto;overflow:visible}
.shade{--corners:radial-gradient(ellipse at 50% 45%,transparent 56%,rgba(5,5,6,.62));position:absolute;inset:0;background:var(--corners)}

@supports(-webkit-touch-callout:none){.shade{--end:min(130px,17lvh);background:linear-gradient(#050506,rgba(5,5,6,.45) min(38px,11lvh),transparent min(90px,24lvh)),linear-gradient(transparent calc(100% - var(--end)),rgba(5,5,6,.34) calc(100% - var(--end)*.62),rgba(5,5,6,.8) calc(100% - var(--end)*.24),#050506),var(--corners)}}

.top{position:fixed;inset:0 0 auto;z-index:40;display:flex;align-items:center;gap:clamp(16px,2.2vw,34px);padding:calc(14px + var(--safe-t)) var(--gut) 14px;border-bottom:1px solid transparent;transition:background .3s,border-color .3s}
.top.solid{background:rgba(5,5,6,.96);border-color:var(--line)}
.logo{margin-right:auto;padding:8px 0;font-weight:600;text-decoration:none;white-space:nowrap;transition:letter-spacing .4s var(--ease)}
.top nav{display:flex;gap:clamp(16px,2.2vw,34px)}
.top nav a{padding:9px 0;color:var(--muted);font-size:16px;font-weight:500;text-decoration:none;background:linear-gradient(currentColor,currentColor) 0 calc(100% - 7px)/0 1.5px no-repeat;transition:background-size .35s var(--ease),color .2s}
.top nav a.on{color:#fff;background-size:100% 1.5px}

main{position:relative;isolation:isolate;flex:1;width:100%;max-width:1360px;margin:0 auto;padding:calc(68px + var(--safe-t)) var(--gut) 64px;outline:0}
main::before{content:"";position:absolute;z-index:-1;top:0;bottom:0;left:50%;width:100vw;margin-left:-50vw;background:linear-gradient(transparent,rgba(5,5,6,.5) min(70vh,45%),rgba(5,5,6,.5) max(calc(100% - 50vh),55%),transparent);pointer-events:none}
.dim::before{content:"";position:absolute;z-index:-1;top:0;bottom:0;left:50%;width:100vw;margin-left:-50vw;background:linear-gradient(transparent,transparent min(60px,10%),rgba(5,5,6,.64) min(300px,45%),rgba(5,5,6,.6) max(calc(100% - 40vh),55%),transparent);pointer-events:none}
main.out{opacity:0;transition:opacity .2s}
h1{font:800 clamp(30px,8.6vw,64px)/1.03 var(--display);font-size:clamp(20px,calc(100cqi/var(--w,7)),var(--most,72px));letter-spacing:-.05em;color:#fff;overflow-wrap:anywhere;text-wrap:balance}
.fit{container-type:inline-size;width:100%}
.t3d{perspective:1000px;text-shadow:0 .008em #e8e8e9,0 .016em #d2d2d5,0 .024em #bababe,0 .032em #a1a1a6,0 .04em #88888e,0 .048em #6f6f76,0 .09em .14em rgba(0,0,0,.6)}
.t3d .w{display:inline-block;max-width:100%;transform-style:preserve-3d}
.t3d .c{display:inline-block;will-change:transform}
.lede{color:rgba(240,240,243,.86);font-size:clamp(17px,1.35vw,20px);line-height:1.52;text-shadow:0 1px 12px #050506;text-wrap:pretty;overflow-wrap:anywhere}
.muted{color:var(--muted)}
.pre{white-space:pre-wrap;overflow-wrap:anywhere}

.pill{display:inline-flex;align-items:center;justify-content:center;gap:10px;min-height:48px;padding:0 26px;border:0;border-radius:99px;background:var(--cream);color:var(--ink);font:600 16px/1.2 var(--body);text-decoration:none;white-space:nowrap;cursor:pointer;transition:background .25s,box-shadow .3s,scale .35s var(--ease)}
.pill.alt{background:rgba(10,10,12,.72);color:var(--cream);box-shadow:inset 0 0 0 1.5px var(--line-2)}
.pill svg,.down svg{width:1.1em;height:1.1em;flex:none;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.pill:active{scale:.97}

.hero{position:relative;display:grid;justify-items:center;gap:2px;text-align:center;padding-bottom:22px}
.hero::before{content:"";position:absolute;z-index:-1;inset:26% calc(var(--gut)*-1) -5%;background:linear-gradient(transparent,rgba(5,5,6,.66) 26%,rgba(5,5,6,.66) 80%,transparent);pointer-events:none}
.seat{position:relative;width:min(50vw,24vh,230px);width:min(50vw,24svh,230px);aspect-ratio:1;touch-action:pan-y;-webkit-user-select:none;user-select:none;-webkit-touch-callout:none;cursor:grab}
.held,.held *{cursor:grabbing!important}
.flat canvas{display:none}.flat .seat{height:64px;width:64px;cursor:auto}
.hero .say{display:grid;justify-items:center;width:100%}
.hero h1{--most:84px;line-height:.98}
.hero h1 .l{display:block}
.hero .lede{max-width:46ch;margin-top:12px;font-size:clamp(16px,1.35vw,20px)}
.search{display:flex;width:100%;max-width:560px;margin-top:16px;border-radius:99px;background:rgba(8,8,10,.88);box-shadow:inset 0 0 0 1.5px var(--line-2);transition:box-shadow .25s}
.search:focus-within{box-shadow:inset 0 0 0 1.5px var(--cream)}
.search input{flex:1;height:54px;margin:0;padding:0 6px 0 24px;border:0;background:none;color:inherit;font:500 17px/1.3 var(--body);outline:0;-webkit-appearance:none;appearance:none}
.search input::placeholder{color:var(--muted);opacity:1}
.search input::-webkit-search-decoration{-webkit-appearance:none}
.search input::-webkit-search-cancel-button{-webkit-appearance:none;width:15px;height:15px;margin-left:8px;background:var(--muted);clip-path:polygon(12% 0,50% 38%,88% 0,100% 12%,62% 50%,100% 88%,88% 100%,50% 62%,12% 100%,0 88%,38% 50%,0 12%);cursor:pointer}
.search .pill{min-height:44px;margin:5px;padding:0 22px}
.tabs{display:inline-flex;max-width:100%;gap:2px;margin-top:12px;padding:4px;border-radius:99px;background:rgba(8,8,10,.88);box-shadow:inset 0 0 0 1px var(--line-2)}
.tabs a{padding:9px clamp(10px,3.4vw,18px);border-radius:99px;color:var(--muted);font-size:clamp(13.5px,3.9vw,15.5px);font-weight:600;text-decoration:none;white-space:nowrap;transition:background .3s,color .3s}
.tabs a.on{background:var(--cream);color:var(--ink)}

.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,330px),1fr));gap:20px}
#results{transition:opacity .25s}
#results.busy{opacity:.45}
.card{display:flex;flex-direction:column;overflow:hidden;border:1px solid var(--line);border-radius:14px;background:var(--card);text-decoration:none;transition:border-color .3s,background .3s,translate .5s var(--ease)}
.cover{overflow:hidden;aspect-ratio:16/9;border-bottom:1px solid var(--line);background:#0b0b0d}
.cover img,.cover svg{display:block;width:100%;height:100%;object-fit:cover;filter:grayscale(1);transition:filter .5s,scale .8s var(--ease)}
.card:is(.lit,:focus-visible) .cover img{filter:grayscale(0)}
.card .body{flex:1;display:grid;grid-template-rows:auto 1fr auto auto;gap:8px;padding:18px 20px 20px}
.card h3{font:700 clamp(18px,1.5vw,21px)/1.25 var(--display);letter-spacing:-.035em;overflow-wrap:anywhere}
.card p{display:-webkit-box;overflow:hidden;color:var(--muted);font-size:16px;line-height:1.5;overflow-wrap:anywhere;-webkit-box-orient:vertical;-webkit-line-clamp:3}
.facts{display:flex;flex-wrap:wrap;gap:4px 16px;color:var(--muted);font-size:15px;line-height:1.5}
.card .facts{margin-top:4px;padding-top:12px;border-top:1px solid var(--line)}
.facts>span{overflow-wrap:anywhere}
.facts a,.link{text-decoration:underline;text-decoration-color:var(--line-2);text-underline-offset:4px}
.down{display:inline-flex;align-items:center;gap:6px;font-variant-numeric:tabular-nums}
.badge{display:flex;align-items:baseline;gap:9px;color:var(--muted);font-size:15px;line-height:1.5}
.badge::before{content:"";flex:none;width:8px;height:8px;border-radius:50%;background:var(--c);translate:0 -1px}
.clean{--c:var(--on)}.warn{--c:var(--idle)}.danger{--c:var(--dnd)}.badge.danger{color:var(--dnd)}
.none{padding:52px 20px;border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--muted);font-size:19px;text-align:center}

.back{display:inline-flex;align-items:center;gap:9px;min-height:44px;color:var(--muted);font-weight:500;text-decoration:none;transition:color .2s}
.intro{display:grid;gap:8px 56px}
.intro h1,.who h1,.alone h1{--most:clamp(38px,5vw,72px)}
.intro .say{display:grid;justify-items:start;align-content:center;gap:16px}
.intro .facts{font-size:16px}.intro .badge{margin-top:-10px}
.actions{display:flex;flex-wrap:wrap;gap:12px;width:100%}
.shot,.reel>*{border:1px solid var(--line-2);border-radius:14px;background:#0b0b0d}
.shot{overflow:hidden;box-shadow:0 26px 70px rgba(0,0,0,.6)}
.shot>*{display:block;width:100%;height:auto;max-height:70vh;max-height:70svh;object-fit:contain}
.shot.tall{justify-self:center;width:fit-content;max-width:100%}
.shot.tall>*{width:auto;max-width:100%;height:clamp(230px,56vh,640px);height:clamp(230px,56svh,640px);max-height:none}
.reel{display:flex;gap:14px;margin-inline:calc(var(--gut)*-1);padding:2px var(--gut) 14px;overflow-x:auto;overscroll-behavior-x:contain;scroll-snap-type:x mandatory;scroll-padding-inline:var(--gut);scrollbar-width:thin;scrollbar-color:var(--line-2) transparent}
.reel>*{flex:none;width:auto;height:clamp(230px,52vh,460px);height:clamp(230px,52svh,460px);max-width:86vw;object-fit:contain;scroll-snap-align:start}
.cols{display:grid;gap:20px;margin-top:32px}
.cols>div{display:grid;align-content:start;gap:20px}
.sheet{padding:22px 24px 24px;border:1px solid var(--line);border-radius:14px;background:var(--card);color:rgba(240,240,243,.86)}
h2{margin-bottom:10px;font:700 clamp(19px,1.5vw,22px)/1.25 var(--display);letter-spacing:-.035em;color:var(--cream)}
.sheet h2~h2{margin-top:22px}
.sheet li{position:relative;padding:3px 0 3px 22px;overflow-wrap:anywhere}
.sheet li::before{content:"";position:absolute;left:2px;top:calc(3px + .8em - 3.5px);width:7px;height:7px;border-radius:50%;box-shadow:inset 0 0 0 1.5px var(--line-2)}
.sheet .badge{color:inherit;font-size:inherit}.sheet .badge+ul{margin-top:8px}
.sum{margin-top:14px;color:var(--muted);font:13px/1.5 var(--mono);overflow-wrap:anywhere}
.past+.past{margin-top:12px;padding-top:12px;border-top:1px solid var(--line)}
.who{display:grid;justify-items:start;gap:10px;padding-bottom:30px}

.alone{position:relative;display:grid;justify-items:center;align-content:center;gap:16px;max-width:720px;min-height:62vh;min-height:62svh;margin:0 auto;text-align:center}
.alone::before{content:"";position:absolute;z-index:-1;inset:34% calc(var(--gut)*-1) -46px;background:radial-gradient(closest-side,rgba(5,5,6,.8),rgba(5,5,6,.6) 55%,transparent);pointer-events:none}
.alone .seat{width:min(64vw,36vh,300px);width:min(64vw,36svh,300px)}
.alone .pre{color:var(--muted);font:14px/1.5 var(--mono)}

.foot{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px 40px;width:calc(100% - var(--gut)*2);max-width:calc(1360px - var(--gut)*2);margin:0 auto calc(26px + var(--safe-b));padding:20px 24px;border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--muted);font-size:16px;line-height:1.5}
.foot span{flex:1 1 300px;max-width:76ch}

.rv{opacity:0;translate:0 26px}
.rv.in{opacity:1;translate:none;transition:opacity .6s calc(var(--k,0)*60ms),translate .8s var(--ease) calc(var(--k,0)*60ms)}
.flyer{position:fixed;z-index:30;margin:0;border-radius:14px;object-fit:cover;transform-origin:0 0;pointer-events:none;box-shadow:0 26px 70px rgba(0,0,0,.6)}

@media(hover:hover){
  .logo:hover{letter-spacing:.05em}.top nav a:hover{color:#fff;background-size:100% 1.5px}.tabs a:not(.on):hover,.back:hover{color:#fff}
  .pill:hover{background:#fff;scale:1.05;box-shadow:0 8px 30px rgba(255,255,255,.2)}.pill.alt:hover{background:var(--card-2);box-shadow:inset 0 0 0 1.5px var(--cream)}.search .pill:hover{scale:1}
  .card:hover{border-color:var(--line-2);background:var(--card-2);translate:0 -4px}.card:hover .cover img{filter:grayscale(0);scale:1.03}
  .facts a:hover,.link:hover{text-decoration-color:currentColor}
}
@media(max-width:420px){.actions .pill{flex:1 1 auto;padding:0 20px}}

@media(min-width:900px),(min-aspect-ratio:5/4) and (min-width:560px){
  .hero{grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);align-items:center;gap:0 clamp(20px,4vw,64px);padding-bottom:34px;text-align:left}
  .hero::before{inset:-4% auto -8% calc(var(--gut)*-1);width:66%;background:radial-gradient(closest-side,rgba(5,5,6,.86),rgba(5,5,6,.6) 50%,transparent)}
  .hero .say{justify-items:start}.hero h1{--most:min(132px,17vh);--most:min(132px,17svh)}.hero .lede{max-width:52ch;margin-top:18px}
  .hero .seat{grid-area:1/2;justify-self:center;width:min(100%,46vh,430px);width:min(100%,46svh,430px)}
}
@media(max-width:600px),(max-height:480px){.hero .seat[data-figure=ghost]+.say .lede{display:none}}
@media(max-width:600px){.none{padding-block:34px}}
@media(max-height:480px){.none{padding-block:16px}}
@media(max-height:480px) and (min-aspect-ratio:5/4) and (min-width:560px){.hero .seat{align-self:start;margin-top:2px;width:min(100%,74vh,230px);width:min(100%,76svh,230px)}}
@media(min-width:900px){
  .intro.duo{grid-template-columns:minmax(0,1fr) minmax(0,1.45fr);align-items:center;padding-top:8px}.intro.duo .say{grid-area:1/1}.shot.tall>*{height:min(72vh,680px);height:min(72svh,680px)}
  .cols{grid-template-columns:minmax(0,1.5fr) minmax(0,1fr)}.cols.even{grid-template-columns:repeat(auto-fit,minmax(340px,1fr))}
}
@media(prefers-reduced-motion:reduce){*,::before,::after{animation:none!important;transition:none!important}}
`;

export const PLANET = `<svg class="planet" viewBox="0 0 200 200"><defs><linearGradient id="pl" x1=".1" y1=".05" x2=".85" y2=".95"><stop stop-color="#f1f0f2"/><stop offset=".38" stop-color="#b4b1bb"/><stop offset=".75" stop-color="#45424c"/><stop offset="1" stop-color="#17161b"/></linearGradient><linearGradient id="rg" x1="0" x2="1"><stop stop-color="#e6e1e4"/><stop offset=".55" stop-color="#c3c1ca"/><stop offset="1" stop-color="#c3c1ca" stop-opacity=".15"/></linearGradient><radialGradient id="gl"><stop offset=".3" stop-color="#afabb8" stop-opacity=".34"/><stop offset="1" stop-color="#afabb8" stop-opacity="0"/></radialGradient><clipPath id="pc"><circle cx="100" cy="100" r="46"/></clipPath></defs><circle cx="100" cy="100" r="100" fill="url(#gl)"/><g transform="rotate(-20 100 100)" fill="none"><g class="pr" stroke="url(#rg)"><path d="M6 103a94 26 0 0 1 188 0" stroke-width="1.600" opacity=".4"/><path d="M17 103a83 22.500 0 0 1 166 0" stroke-width="8" opacity=".55"/><path d="M31 103a69 18.500 0 0 1 138 0" stroke-width="3" opacity=".35"/></g><circle cx="100" cy="100" r="46" fill="url(#pl)"/><g clip-path="url(#pc)" stroke="#ffffff" stroke-opacity=".13"><path d="M50 82q50 16 100 0" stroke-width="7"/><path d="M50 66q50 14 100 0" stroke-width="3"/><path d="M50 92q50 17 100 0" stroke-width="2"/><path d="M50 122q50 18 100 0" stroke="#121015" stroke-opacity=".35" stroke-width="10"/><path class="pr" d="M17 96a83 22.500 0 0 0 166 0" stroke="#121015" stroke-opacity=".5" stroke-width="9"/></g><g class="pr" stroke="url(#rg)"><path d="M6 103a94 26 0 0 0 188 0" stroke-width="1.600" opacity=".6"/><path d="M17 103a83 22.500 0 0 0 166 0" stroke-width="8.500"/><path d="M31 103a69 18.500 0 0 0 138 0" stroke-width="3" opacity=".55"/></g></g></svg>`;

export const ICON_SVG = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="bg" x2="0" y2="1"><stop stop-color="#17171b"/><stop offset="1" stop-color="#050506"/></linearGradient><radialGradient id="q" cx=".34" cy=".28" r=".9"><stop stop-color="#fff"/><stop offset=".4" stop-color="#cfcfd6"/><stop offset="1" stop-color="#5c5c65"/></radialGradient><clipPath id="c"><circle cx="32" cy="32" r="16"/></clipPath></defs><rect width="64" height="64" rx="16" fill="url(#bg)"/><circle cx="51.5" cy="11.5" r="2" fill="#fff"/><g fill="none"><path transform="rotate(-20 32 33.5)" d="M4.6 33.5A27.4 9 0 0 1 59.4 33.5" stroke="#85858e" stroke-width="3.78"/><circle cx="32" cy="32" r="16" fill="url(#q)"/><g clip-path="url(#c)"><path transform="rotate(-20 32 33.5)" d="M4.6 33.5A27.4 9 0 0 0 59.4 33.5" stroke="#0a0a0c" stroke-width="8.80"/></g><path transform="rotate(-20 32 33.5)" d="M4.6 33.5A27.4 9 0 0 0 59.4 33.5" stroke="#fff" stroke-width="4.4" stroke-linecap="round"/></g></svg>`;

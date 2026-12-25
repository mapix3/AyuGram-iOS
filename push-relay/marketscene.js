export const SCENE_JS = `const makeScene = () => {
  const root = document.documentElement, cv = document.getElementById("sky"), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const api = { figure() {}, plot() {}, ripple() {}, leave() {} };

  const stage = cv.parentNode, size = () => stage.clientWidth + " " + stage.clientHeight; let told = size();
  addEventListener("resize", () => { told = size(); }); const check = () => { if (size() !== told) dispatchEvent(new Event("resize")); };
  if (window.ResizeObserver) new ResizeObserver(() => requestAnimationFrame(check)).observe(stage); ["load", "pageshow"].forEach(ev => addEventListener(ev, check));
  const how = { alpha: true, antialias: false, premultipliedAlpha: true, powerPreference: "high-performance" }, two = cv.getContext("webgl2", how), gl = two || cv.getContext("webgl", how);
  if (!gl) { root.classList.add("flat"); return api; }
  const small = innerWidth < 860 || matchMedia("(pointer: coarse)").matches;
  const L = 130, FAR = 170, NEAR = .2, FOCAL = 1.65, TAU = Math.PI * 2, f1 = v => (Number.isInteger(v) ? v + "." : v.toFixed(5));
  const ramp = (x, a, b) => { x = Math.max(0, Math.min(1, (x - a) / (b - a))); return x * x * (3 - 2 * x); };
  const svh = () => { const e = document.getElementById("svh"); return e && e.offsetHeight || innerHeight; };

  const HILL = \`float hill(vec2 p){float s=p.x*p.x/1156.;return 6.5*s/(1.+.85*s)+sin(p.x*.09+p.y*.05)*1.1+sin(p.y*.037)*1.7+sin(p.x*.03-p.y*.021)*1.5;}\`;

  const ASIDE = \`vec3 aside(vec3 p,vec2 v,float tall,float far){float most=tall+far,rise=min(max(v.y,0.)*.3,tall*.5),l=length(v)+1e-5;v*=pow(1.+pow(l/most,3.),-.3333);l=min(length(v)/max(tall*1.4,.05),.7);
    return vec3(p.x+v.x,hill(vec2(p.x+v.x,T+p.z+v.y))+tall*sqrt(1.-l*l)+rise,p.z+v.y);}\`;
  const hill = (x, z) => { const s = x * x / 1156; return 6.5 * s / (1 + .85 * s) + Math.sin(x * .09 + z * .05) * 1.1 + Math.sin(z * .037) * 1.7 + Math.sin(x * .03 - z * .021) * 1.5; };
  const Z1 = f1((FAR + NEAR) / (FAR - NEAR)), Z2 = f1(2 * FAR * NEAR / (FAR - NEAR));
  const VIEW = \`uniform vec3 cam;uniform vec2 rot;uniform float asp;
    vec4 see(vec3 p){float c=cos(rot.x),s=sin(rot.x);p=vec3(p.x*c-p.z*s,p.y,p.x*s+p.z*c);c=cos(rot.y);s=sin(rot.y);p=vec3(p.x,p.y*c-p.z*s,p.y*s+p.z*c);
      return vec4(p.x*\${FOCAL}/asp,p.y*\${FOCAL},p.z*\${Z1}-\${Z2},p.z);}\`;

  const side = gl.getExtension("KHR_parallel_shader_compile");
  const start = (vs, fs, out) => {
    const p = gl.createProgram(), all = [];
    [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, (fs[0] === "#" ? "" : "precision mediump float;") + fs]].forEach(([type, src]) => {
      const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(p, s); all.push(s);
    });
    if (out) gl.transformFeedbackVaryings(p, out, gl.INTERLEAVED_ATTRIBS);
    gl.linkProgram(p); return { p, all };
  };
  const finish = ({ p, all }) => {
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) console.warn(gl.getProgramInfoLog(p), ...all.map(s => gl.getShaderInfoLog(s)));
    const at = {}, un = {};
    for (let i = gl.getProgramParameter(p, gl.ACTIVE_ATTRIBUTES); i--;) { const n = gl.getActiveAttrib(p, i).name; at[n] = gl.getAttribLocation(p, n); }
    for (let i = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i--;) { const n = gl.getActiveUniform(p, i).name; un[n.replace("[0]", "")] = gl.getUniformLocation(p, n); }
    return { p, at, un, ok: gl.getProgramParameter(p, gl.LINK_STATUS) };
  };
  const program = (...src) => {
    const s = start(...src); let q = null; const get = () => q || (q = finish(s));
    return { done: () => !!q || !side || !!gl.getProgramParameter(s.p, side.COMPLETION_STATUS_KHR), get p() { return get().p; }, get at() { return get().at; }, get un() { return get().un; }, get ok() { return get().ok; } };
  };

  const ground = program(\`attribute vec2 g;uniform float T;varying float d;\${HILL}\${VIEW}
    void main(){d=g.y;gl_Position=see(vec3(g.x-cam.x,hill(vec2(g.x,T+g.y))-cam.y,g.y));}\`,
    \`varying float d;uniform vec3 haze;void main(){float f=smoothstep(25.,\${L}.,d);gl_FragColor=vec4(mix(vec3(.017,.017,.019)+haze*.08,haze,f),1.);}\`);

  const sheet = ((w, hh) => {
    const pos = new Float32Array(w * hh * 4), vel = new Float32Array(w * hh * 2);
    let px = 0, py = 0, live = false, busy = 0;
    const ease = (dt, x, y, on, asp, size) => {
      if (!on) live = false;
      if (on && !live) { px = x; py = y; live = true; }
      if (!on && busy <= 0) return false;
      busy = on ? 3 : busy - dt;
      const ax = px * asp, ay = py, sx = x * asp - ax, sy = y - ay, len = sx * sx + sy * sy + 1e-6, glow = 1 - Math.exp(-dt * 6), dim = 1 - Math.exp(-dt * 2.2);
      const n = Math.max(1, Math.ceil(dt / .017)), h = dt / n;
      for (let j = 0, i = 0; j < hh; j++) for (let k = 0; k < w; k++, i++) {
        const gx = (k / (w - 1) * 2 - 1) * asp, gy = j / (hh - 1) * 2 - 1;
        let tx = 0, ty = 0, lit = 0;
        if (on) {
          const u = Math.max(0, Math.min(1, ((gx - ax) * sx + (gy - ay) * sy) / len));
          const dx = gx - ax - sx * u, dy = gy - ay - sy * u, l2 = dx * dx + dy * dy;
          if (l2 < 1.2) { const l = Math.sqrt(l2), f = (Math.sqrt(l2 + size * size) - l) * Math.exp(-l2 * 3) / (l + .05) * on; tx = dx * f; ty = dy * f; lit = Math.exp(-l2 * 14) * .5 * on; }
        }
        const p = i * 4, v = i * 2, near = Math.min(1, Math.hypot(tx, ty) * 9), s = 2.6 + 8.4 * near;
        for (let q = 0; q < n; q++) {
          vel[v] += (s * s * (tx - pos[p]) - 2 * s * vel[v]) * h; vel[v + 1] += (s * s * (ty - pos[p + 1]) - 2 * s * vel[v + 1]) * h;
          pos[p] += vel[v] * h; pos[p + 1] += vel[v + 1] * h;
        }
        pos[p + 2] += (lit - pos[p + 2]) * (lit > pos[p + 2] ? glow : dim);
      }
      px = x; py = y;
      return true;
    };
    return { pos, ease, w, h: hh };
  })(52, 30);
  const soft = (two || gl.getExtension("OES_texture_float")) && gl.getParameter(gl.MAX_VERTEX_TEXTURE_IMAGE_UNITS) > 0;
  if (soft) {
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]].forEach(([k, v]) => gl.texParameteri(gl.TEXTURE_2D, k, v));
    gl.texImage2D(gl.TEXTURE_2D, 0, two ? gl.RGBA32F : gl.RGBA, sheet.w, sheet.h, 0, gl.RGBA, gl.FLOAT, sheet.pos);
  }

  const plainPlant = () => [\`attribute vec4 a,w;attribute vec3 c;attribute vec2 e;uniform float T,t,H,grow,dpr,up,orb,spin,share,wake,word,part;uniform vec3 wave,planet;uniform vec4 seat;uniform mat3 pose;
    \${soft ? \`uniform highp sampler2D sheet;
    vec3 bend(vec2 n){vec2 g=clamp(n*.5+.5,0.,1.)*vec2(\${sheet.w - 1}.,\${sheet.h - 1}.),i=floor(g),f=g-i,s=vec2(\${sheet.w}.,\${sheet.h}.);i+=.5;
      return mix(mix(texture2D(sheet,i/s).xyz,texture2D(sheet,(i+vec2(1.,0.))/s).xyz,f.x),mix(texture2D(sheet,(i+vec2(0.,1.))/s).xyz,texture2D(sheet,(i+vec2(1.,1.))/s).xyz,f.x),f.y);}\` : "vec3 bend(vec2 n){return vec3(0.);}"}
    varying vec3 col;varying float kind,seed,fade,lit,soft,shut,dark;varying vec2 off;\${HILL}\${ASIDE}\${VIEW}
    float rnd(float k){return fract(sin(seed*127.1+k*7.31)*43758.5453);}
    void main(){
      col=c;off=vec2(0.);kind=a.w;seed=a.z;lit=0.;soft=0.;shut=0.;dark=part>1.5?1.:0.;
      if(kind>2.5){
        gl_Position=see(vec3(sin(a.x)*cos(a.y),sin(a.y),cos(a.x)*cos(a.y))*150.);
        gl_PointSize=(1.2+seed*seed*seed*3.4)*dpr;fade=.45+.55*sin(t*(.4+seed)+seed*40.);return;}
      float keep=kind>1.5?1.:smoothstep(0.,.09,share*1.09-rnd(3.3)),k0=word>0.&&w.w>0.?smoothstep(0.,1.,word*1.8-rnd(47.3)*.8):0.;keep=max(keep,k0);
      if(kind<1.5&&(keep<=0.||(kind>.5&&orb>.97))||(part>.5?k0<=0.:k0>0.)){gl_Position=vec4(3.);gl_PointSize=1.;return;}
      float d=mod(a.y-T,\${L}.),z=T+d,s=rnd(37.7),fly=0.,m=0.,size;
      vec3 p=vec3(a.x,hill(vec2(a.x,z)),d);
      if(kind>1.5){p.y+=.8+s*6.+sin(t*.5+seed*40.)*.7;p.x+=sin(t*.3+seed*21.)*1.4;size=(.05+.07*s)*(1.+(1.-wake)*1.5);}
      else{
        float wind=sin(t*1.1+z*.22+a.x*.12+seed*2.)*.5+sin(t*2.3+seed*30.)*.2;
        bool flower=kind<.5;
        if(flower){fly=smoothstep(0.,1.,up*2.-rnd(53.1)*1.3);m=smoothstep(0.,1.,orb*1.7-rnd(71.3)*.7);}
        size=(flower?.2+.34*s*s:.5+.5*s)*keep;
        if(flower){shut=(1.-smoothstep(0.,1.,wake*2.4-rnd(61.7)*.6-d/\${L}.*.8))*(1.-fly);size*=1.-shut*.12;}
        p.y+=flower?.25+s*.95:.22;p.x+=wind*(flower?.13:.05);
        float tw=t*.35+seed*40.+fly*2.5;
        p.y+=fly*(1.+rnd(29.7)*5.5+d*.09)+sin(t*.9+seed*30.)*.35*fly;
        p.x+=(cos(tw)*(.6+rnd(17.3)*2.2)+(rnd(91.7)-.5)*3.)*fly;
      }
      vec4 q=see(p-vec3(cam.xy,0.));
      float w1=max(q.w,.5);vec2 n=q.xy/w1;float dep=clamp(q.z/w1,-1.,1.);
      if(q.w<.3)n.y=-3.;
      float px=size*smoothstep(0.,1.,grow*2.-seed-d/\${L}.*.4)*\${FOCAL}*H/w1;
      soft=smoothstep(5.,1.5,d);
      fade=smoothstep(\${L}.,\${f1(L * .55)},d)*smoothstep(.7,2.4,d);
      float away=max(m,k0);
      if(away>0.&&away<.75){float hid=0.;for(int i=1;i<6;i++){float k=float(i)/6.;hid=max(hid,hill(vec2(mix(cam.x,p.x,k),T+d*k))-mix(cam.y,p.y,k));}fade*=1.-smoothstep(-.1,.3,hid)*(1.-smoothstep(.2,.75,away));}
      if(m>0.){
        vec2 o;float ps,of=1.;
        if(rnd(83.9)<.022){
          o=vec2(fract(rnd(11.3)+t*.006*(.4+s)+spin*.02)*2.6-1.3,sin(t*.12+seed*60.)*.12+rnd(19.7)*2.2-1.1);ps=H*(.012+.03*s*s);soft=s*.9;of=.8;
        }else{
          float band=rnd(41.9),ro=planet.z*(1.5+pow(band,1.5)*2.9+step(.62,band)*.28),an=rnd(5.9)*6.2832+(t*.055+spin)*1.9/sqrt(ro/planet.z);
          vec3 r=vec3(cos(an)*ro,(rnd(23.1)-.5)*planet.z*(.1+band*.22),sin(an)*ro);
          float ct=.27,st=.963;r=vec3(r.x,r.y*st+r.z*ct,r.z*st-r.y*ct);
          r.xy=mat2(.94,.342,-.342,.94)*r.xy;
          float per=1./(1.+r.z*.2);
          vec2 fl=r.xy*per;
          of=r.z>0.?smoothstep(planet.z*.93,planet.z*1.03,length(fl)):1.;
          of*=.5+.5*smoothstep(1.2,-.8,r.z/planet.z*.4);
          o=planet.xy+fl/vec2(asp,1.);ps=H*(.0055+.017*s*s)*per*clamp(planet.z*3.4,.6,1.5);soft*=1.-m;
        }
        vec2 g=o-n;n=mix(n,o,m)+vec2(-g.y/asp,g.x*asp)*sin(m*3.1416)*.22;
        px=mix(px,ps,m);fade=mix(fade,of,m);dep=mix(dep,-.6,min(m*6.,1.));
      }
      if(k0>0.){
        vec3 l=pose*w.xyz,f=pose*vec3(e,(w.z>0.?1.:-1.)*sqrt(max(0.,1.-dot(e,e))));vec2 o=seat.xy+l.xy*(1.-l.z*seat.z*.06)*seat.z*vec2(1./asp,1.),g=o-n;
        n=mix(n,o,k0)+vec2(-g.y/asp,g.x*asp)*sin(k0*3.1416)*.2;px=mix(px,H*.5*seat.z*seat.w*w.w,k0);fade=mix(fade,smoothstep(0.,.3,-f.z),k0);dep=mix(dep,-.7,min(k0*6.,1.));soft*=1.-k0;shut*=1.-k0;
        col*=mix(1.,(.5+.62*max(0.,dot(f,vec3(-.5,.65,-.57)))),k0);
      }
      if(kind>1.5){float awake=1.-wake;fade*=mix(step(rnd(3.7),.6),.15+.85*pow(.5+.5*sin(t*(.7+s)+seed*50.),3.),awake);col=mix(col,vec3(1.,.95,.82),awake*.8);}
      vec3 b=bend(n);
      if(kind<1.5){vec2 o=b.xy*(1.+min(px/H*2.5,.6));float on=(1.-fly)*(1.-m)*(1.-k0);vec4 g=vec4(0.);
        if(on>0.)g=see(aside(vec3(p.x,0.,d),o*w1/\${FOCAL}*vec2(1.,.7),max(p.y-hill(vec2(p.x,z)),.05),d*(kind<.5?.1:.03))-vec3(cam.xy,0.));
        n+=o/vec2(asp,1.);if(on>0.){float w2=max(g.w,.5);n=mix(n,g.xy/w2,on);dep=mix(dep,clamp(g.z/w2,-1.,1.),on);}}
      shut*=1.-smoothstep(.03,.26,b.z);
      lit=b.z;
      vec2 v=(n-wave.xy)*vec2(asp,1.);float vl=length(v)+1e-4,ringw=exp(-pow((vl-wave.z*1.5)*7.,2.))*exp(-wave.z*1.7);
      n+=v/vl/vec2(asp,1.)*ringw*.07;lit=min(lit+ringw*1.3,1.5);
      px=min(px*(1.+lit*.35),150.*dpr)*(1.+.55*dark);vec2 in1=clamp(n,-.999,.999);off=(n-in1)*vec2(asp,-1.)*H/max(px,1.);
      gl_Position=abs(off.x)>2.||abs(off.y)>2.?vec4(3.):vec4(in1,dep,1.);
      gl_PointSize=px;
    }\`,
    \`varying vec3 col;varying float kind,seed,fade,lit,soft,shut,dark;varying vec2 off;
    void main(){
      vec2 p=gl_PointCoord*2.-1.-off;float a;vec3 k;if(max(abs(p.x),abs(p.y))>1.)discard;
      if(dark>.5){a=smoothstep(1.,.25,dot(p,p))*fade*.8;gl_FragColor=vec4(vec3(.012,.012,.015)*a,a);return;}
      if(kind>1.5){float g=exp(-dot(p,p)*5.);gl_FragColor=vec4(col*g*fade,0.);return;}
      if(kind>.5){
        p.y=-p.y;float y=p.y*.5+.5,b=0.,lean=(seed-.5)*.9;
        for(int i=0;i<3;i++){float o=float(i)-1.;float x=p.x-o*.16-(o*.42+lean)*y*y;b=max(b,smoothstep(.09*(1.-y)+.035,.0,abs(x))*step(y,.96-abs(o)*.2));}
        a=b*fade;k=col*(.3+y*.8)*(1.+lit*1.6);
      }else{
        float an=mix(seed*6.283-3.1416,(seed-.5)*.8,shut),ca=cos(an),sa=sin(an);
        p.y*=1.+fract(seed*91.)*.55*(1.-shut);p=mat2(ca,-sa,sa,ca)*p;
        float r=length(p),t=atan(p.y,p.x),pet=abs(cos(t*2.5));
        float R=.34+.58*pow(pet,.62),e=.05+soft*.42;
        float bud=length(vec2(p.x*2.7/(1.+p.y*.75),p.y*1.3));
        R=mix(R,.82,shut);a=smoothstep(R,R-e-.05,mix(r,bud,shut));
        k=col*(.74+.32*smoothstep(.1,.8,r))*(.86+.14*pet);
        k=mix(k,vec3(.42,.4,.38),smoothstep(.17,.09,r)*.75*(1.-shut));
        k=mix(k,col*(.8-.55*smoothstep(-.2,.6,p.y))*(.82+.18*cos(p.x*17.)),shut);
        k*=.9+lit*.5;
        float halo=exp(-r*r*3.4)*(.1*(1.-shut*.7)+lit*.4);
        gl_FragColor=vec4((k*a+col*halo*(1.-a))*fade,a*fade);return;
      }
      gl_FragColor=vec4(k*a,a);
    }\`];

  const flora = two && (() => {
    const top = "#version 300 es\\nprecision highp float;precision highp int;precision highp sampler2D;\\n", F = f1(FOCAL);
    const EYE = \`uniform vec3 cam;uniform vec2 rot;uniform float asp;
      vec3 turn(vec3 p,vec2 r){float c=cos(r.x),s=sin(r.x);p=vec3(p.x*c-p.z*s,p.y,p.x*s+p.z*c);c=cos(r.y);s=sin(r.y);return vec3(p.x,p.y*c-p.z*s,p.y*s+p.z*c);}
      vec3 eye(vec3 p){return turn(p,rot);}
      vec3 land(vec3 p){float c=cos(rot.y),s=sin(rot.y);p=vec3(p.x,p.y*c+p.z*s,p.z*c-p.y*s);c=cos(rot.x);s=sin(rot.x);return vec3(p.x*c+p.z*s,p.y,p.z*c-p.x*s);}\`;
    const SPIN = \`vec3 axis(vec4 q){return vec3(2.*(q.x*q.z+q.w*q.y),2.*(q.y*q.z-q.w*q.x),1.-2.*(q.x*q.x+q.y*q.y));}
      vec4 by(vec4 a,vec4 b){return vec4(a.w*b.xyz+b.w*a.xyz+cross(a.xyz,b.xyz),a.w*b.w-dot(a.xyz,b.xyz));}\`;

    const sim = [top + \`layout(location=0) in vec4 a;layout(location=1) in vec4 w;layout(location=2) in vec2 e;
      layout(location=4) in vec4 i0;layout(location=5) in vec4 i1;layout(location=6) in vec4 i2;layout(location=7) in vec4 i3;layout(location=8) in vec4 i4;
      out vec4 o0,o1,o2,o3,o4,o5;
      uniform float T,T0,t,dt,grow,up,orb,spin,share,wake,word,anew,gust,fresh,moved,fall;uniform vec3 wave,planet;uniform vec4 hand,was,seat;uniform vec2 reach;uniform mat3 pose;uniform sampler2D sheet;\${HILL}\${ASIDE}\${EYE}\${SPIN}
      float seed;
      float rnd(float k){return fract(sin(seed*127.1+k*7.31)*43758.5453);}
      vec3 bend(vec2 n){vec2 g=clamp(n*.5+.5,0.,1.)*vec2(\${sheet.w - 1}.,\${sheet.h - 1}.),i=floor(g),k=g-i,s=vec2(\${sheet.w}.,\${sheet.h}.);i+=.5;
        return mix(mix(texture(sheet,i/s).xyz,texture(sheet,(i+vec2(1.,0.))/s).xyz,k.x),mix(texture(sheet,(i+vec2(0.,1.))/s).xyz,texture(sheet,(i+vec2(1.,1.))/s).xyz,k.x),k.y);}
      vec3 far(vec2 o,float z){return vec3(o*vec2(asp,1.)*z/\${F},z);}
      vec3 arc(vec3 p,vec3 q,float k,float b){vec3 g=q-p;return mix(p,q,k)+vec3(-g.y,g.x,0.)*sin(k*3.14159)*b;}
      void main(){
        seed=a.z;float kind=a.w;bool flower=kind<.5,spark=kind>1.5,stray=false;
        float wd=flower&&word>0.&&w.w>0.?smoothstep(0.,1.,word*1.8-rnd(47.3)*.8):0.,keep=spark?1.:max(wd,smoothstep(0.,.09,share*1.09-rnd(3.3)));
        if(!flower&&!spark&&orb>.97)keep=0.;
        float d=mod(a.y-T,\${L}.),z=T+d,s=rnd(37.7),fly=0.,m=0.,shut=0.,lum=1.;
        float open=smoothstep(0.,1.,grow*2.-seed-d/\${L}.*.4),tall=(flower?.25+s*.95:.22)*open,size;
        vec3 p=vec3(a.x,hill(vec2(a.x,z)),d),G=p,sky=eye(vec3(0.,1.,0.)),face=vec3(0.,0.,-1.);
        if(spark){p.y+=.8+s*6.+sin(t*.5+seed*40.)*.7;p.x+=sin(t*.3+seed*21.)*1.4;size=(.05+.07*s)*(1.+(1.-wake)*1.5)*open;}
        else{
          if(flower){fly=smoothstep(0.,1.,up*2.-rnd(53.1)*1.3);m=smoothstep(0.,1.,orb*1.7-rnd(71.3)*.7);}
          size=(flower?.2+.34*s*s:.5+.5*s)*keep*open;
          if(flower){shut=(1.-smoothstep(0.,1.,wake*2.4-rnd(61.7)*.6-d/\${L}.*.8))*(1.-fly);size*=1.-shut*.12;}
          G=p+vec3(0.,tall,0.);float tw=t*.3+seed*40.+fly*2.5;
          p.y+=tall+fly*(1.+rnd(29.7)*5.5+d*.09)+sin(t*.9+seed*30.)*.25*fly;
          p.x+=(cos(tw)*(.4+rnd(17.3)*1.4)+(rnd(91.7)-.5)*3.)*fly;
        }
        vec3 H=eye(p-vec3(cam.xy,0.));
        float fade=smoothstep(\${L}.,\${f1(L * .55)},d)*smoothstep(.7,2.4,d),soft=0.,front=0.,ring=0.;
        if(m>0.){
          vec3 V;float of=1.,ps;
          if(rnd(83.9)<.022){stray=m>.9;V=far(vec2(fract(rnd(11.3)+t*.006*(.4+s)+spin*.02)*2.6-1.3,sin(t*.12+seed*60.)*.12+rnd(19.7)*2.2-1.1),24.);ps=(.012+.03*s*s)*24.;soft=s*.7*m;of=.8;}
          else{
            float band=rnd(41.9),ro=planet.z*(1.5+pow(band,1.5)*2.9+step(.62,band)*.28),an=rnd(5.9)*6.2832+(t*.055+spin)*1.9/sqrt(ro/planet.z);
            vec3 r=vec3(cos(an)*ro,(rnd(23.1)-.5)*planet.z*(.1+band*.22),sin(an)*ro);r=vec3(r.x,r.y*.963+r.z*.27,r.z*.963-r.y*.27);r.xy=mat2(.94,.342,-.342,.94)*r.xy;
            float per=1./(1.+r.z*.2),z1=46./per;V=far(planet.xy+r.xy*per/vec2(asp,1.),z1);ps=(.0055+.017*s*s)*46.*clamp(planet.z*3.4,.6,1.5);ring=1.;
            vec3 g=r/planet.z,sun=vec3(-.53,.62,-.58);float al=dot(g,sun);
            of=.5+.5*smoothstep(1.2,-.8,g.z*.4);lum*=mix(1.,1.2*(al<0.?mix(.22,1.,smoothstep(.86,1.14,length(g-sun*al))):1.),m);
          }
          H=arc(H,V,m,.2);size=mix(size,ps/\${F}*1.16*keep*open,m);fade=mix(fade,of,m);
        }
        if(wd>0.){
          const float D=24.;float R=seat.z*D/\${F};face=pose*vec3(e,(w.z>0.?1.:-1.)*sqrt(max(0.,1.-dot(e,e))));
          vec3 V=far(seat.xy,D)+pose*w.xyz*R+vec3(sin(t*.9+seed*50.),cos(t*.8+seed*70.),0.)*R*.008;
          H=arc(H,V,wd,.2);size=mix(size,R*.5*seat.w*w.w,wd);fade=mix(fade,smoothstep(-.05,.28,-dot(face,normalize(V))),wd);front=min(wd*6.,1.);shut*=1.-wd;ring*=1.-wd;
        }
        if(spark){float awake=1.-wake;fade*=mix(step(rnd(3.7),.6),.15+.85*pow(.5+.5*sin(t*(.7+s)+seed*50.),3.),awake);}
        vec2 at=H.xy*\${F}/max(H.z,.5);vec3 b=bend(at/vec2(asp,1.));
        shut*=1.-smoothstep(.03,.26,b.z);
        vec2 rv=at-wave.xy*vec2(asp,1.);float rl=length(rv)+1e-4,hit=exp(-pow((rl-wave.z*1.5)*7.,2.))*exp(-wave.z*1.7),lit=min(b.z*(1.-wd*.6)+hit*.75,1.4);
        vec3 P=i0.xyz,V=i2.xyz,O=i3.xyz,H0=i4.xyz;float loose=i1.w,att=i3.w;vec4 q=vec4(i1.xyz,sqrt(max(0.,1.-dot(i1.xyz,i1.xyz))));
        if(spark||keep<=0.){o0=vec4(H,keep<=0.?0.:size);o1=vec4(0.,1.,0.,0.);o2=vec4(0.,0.,0.,H.z>.35?fade:0.);o3=vec4(0.);o4=vec4(H,0.);o5=vec4(smoothstep(5.,1.5,H.z),lum,0.,lit);return;}
        float root=(1.-fly)*(1.-m)*(1.-wd);
        vec3 rr=vec3(rnd(15.3),rnd(16.9),rnd(18.1))-.5,view=-normalize(H),rest=normalize(sky*(.5+.4*rnd(14.1))+view*.85+vec3(rr.x*1.2,0.,rr.z*.3));
        rest=normalize(mix(rest,sky+vec3(rr.x*.5,0.,0.),shut));
        vec3 dG=eye(G-vec3(cam.xy,0.))-turn(vec3(G.xy-was.xy,G.z+T-T0),was.zw),dH=H-H0;float leap=dot(dH,dH);bool round=abs(d-mod(a.y-T0,\${L}.))>\${L}.*.5;
        bool put0=anew>.5||H0==vec3(0.)||(round||leap>400.)&&fade<.03&&wd<=0.||stray&&abs(P.x-H.x)*\${F}>38.*asp&&abs(P.x)*\${F}>1.02*asp*P.z&&abs(H.x)*\${F}>1.02*asp*H.z;
        if(put0){
          vec3 n=mix(rest,normalize(face+rr*.5),wd);n=normalize(ring+fly*.7>.5?rr+vec3(0.,0.,-.2):n);float an=seed*6.2832;
          P=H;V=O=vec3(0.);loose=0.;att=root;q=normalize(by(normalize(vec4(n.y,-n.x,0.,1.0001-n.z)),by(vec4(1.,0.,0.,0.),vec4(0.,0.,sin(an),cos(an)))));dH=vec3(0.);}
        else if(!round)P+=dG*root+dH*(1.-moved)*.86*smoothstep(.97,1.,wd)*(1.-smoothstep(0.,.3,loose));
        if(fall>.5&&wd>.3&&rnd(77.9)<.8){loose=1.;V+=rr*2.6;O+=rr*20.;}
        float lz=loose*max(root,wd),free=max((1.-root)*(1.-wd),smoothstep(0.,.5,lz)),calm=smoothstep(0.,1.,fresh*.8-rnd(31.7)*.7);
        float k=mix(mix(mix(flower?mix(8.6,5.6,s):10.5,1.5+rnd(12.9),fly),2.7+1.3*rnd(12.9),m),mix(2.5+1.5*rnd(12.9),8.5,calm),wd),zeta=mix(mix(mix(.3,.45,fly),.55,m),mix(.8,.62,calm),wd);
        k=mix(k,.45,smoothstep(.05,.75,lz));zeta=mix(zeta,max(zeta,.9),root*(1.-att)*(1.-smoothstep(0.,.5,lz)));
        vec3 push=vec3(b.xy*(1.+min(size*1.65/max(H.z,.5)*2.5,.6))*(1.-wd*.25)*H.z/\${F},0.);
        k=mix(k,max(k,9.),smoothstep(0.,.05,length(b.xy))*(1.-lz));
        vec3 goal=H+push,D;if(root>0.)goal=mix(goal,eye(aside(vec3(a.x,0.,d),push.xy*vec2(1.,.7),tall,d*(flower?.1:.03))-vec3(cam.xy,0.)),root);D=goal-P;D/=1.+length(D)/mix(60.,9.,fly*(1.-m)*(1.-wd));
        vec3 A=k*k*D;
        float gust1=.25+.75*smoothstep(-.3,1.,sin(a.x*.1+z*.17-t*1.25+2.*sin(z*.045+t*.21)));
        A+=k*k*root*(1.-lz)*tall*vec3(gust1*.3+.1*sin(t*(2.1+seed)+seed*30.),0.,.12*sin(t*1.7+seed*17.));
        A-=sky*4.4*smoothstep(0.,.5,lz);
        A+=vec3(rv/rl,0.)*hit*4.2*P.z/\${F};
        vec2 dq=P.xy*\${F}/max(P.z,.5)-hand.xy;float sp=length(hand.zw),grab=exp(-dot(dq,dq)/(reach.y*reach.y))*reach.x*smoothstep(1.3,4.,sp);
        if(flower&&grab>.02&&(wd>.5?rnd(77.1)<.1:root<.5||rnd(77.1)<.72&&P.z<26.)){
          vec3 to=vec3(hand.zw,0.)*P.z/\${F}*.6;float v=length(to);
          if(root>.5){to=to/v*min(v*.8,8.5)*(.6+.8*rnd(44.1))+sky*min(v*.6,5.)*(.5+rnd(45.7))+rr*2.;if(grab>.2)loose=1.;}
          else if(wd>.5){to=to/v*min(v*.6,11.)*(.5+.8*rnd(44.1))+rr*4.;if(grab>.3)loose=max(loose,.85);}
          float g=1.-exp(-dt*18.*grab);V=mix(V,to,g);O+=(cross(axis(q),to)*.5+rr*26.)*g;}
        if(flower&&wave.z<.2&&rl<.3&&hit>.4&&loose<.5&&(root>.5&&P.z<26.&&rnd(78.3)<.6||wd>.5&&rnd(78.3)<.3)){loose=1.;V+=vec3(rv/rl*5.5*(.5+rnd(79.9)),0.)+sky*(3.+4.*rnd(80.7));O+=rr*24.;}
        vec3 n=axis(q);float deep=max(1.,P.z/12.);
        vec3 air=(vec3(sin(t*.7+P.y*.35/deep+seed*6.)+.5*sin(t*1.9+seed*50.),.45*sin(t*.9+P.x*.3/deep+seed*9.),.6*cos(t*.6+P.y*.3/deep+seed*13.))*.9*mix(1.,.3,m)-sky*gust)*deep;
        V=(V+A*dt)/(1.+2.*zeta*k*(1.-free*.55)*dt);
        vec3 u=V-air;float un=dot(u,n);V=mix(V,air+n*un*exp(-dt*3.4)+(u-n*un)*exp(-dt*.75),free);
        float most=6.+P.z*4.5,quick=length(V);if(quick>most&&root<.9)V*=mix(1.,most/quick,1.-exp(-dt*16.));
        P+=V*dt;
        if((free>.01&&(wd<.5||lz>.1)&&P.z<80.||root>.5)&&P.z>.3){
          vec3 g=land(P);float low=hill(vec2(g.x+cam.x,T+g.z))-cam.y+mix(.1,min(.1,tall*.4),step(.5,root)*(1.-smoothstep(0.,.5,lz)))-g.y;
          if(low>0.){P+=sky*min(low,dt*22.)*(1.-smoothstep(0.,.35,m));float vn=dot(V,sky);if(vn<0.)V-=sky*vn*1.35;V*=1.-min(1.,dt*7.);O*=1.-min(1.,dt*6.);}}
        if(ring*m>0.&&P.z>1.){
          vec2 c0=planet.xy*vec2(asp,1.);vec3 g=vec3(P.xy*\${F}/P.z-c0,(P.z/46.-1.)*5.)/planet.z;float l0=length(g),r1=1.03*smoothstep(0.,.7,m*ring);
          if(l0<r1){g*=mix(l0,r1,1.-exp(-dt*22.))/max(l0,.02);vec3 P0=P;P.z=46.*(1.+g.z*planet.z*.2);P.xy=(g.xy*planet.z+c0)*P.z/\${F};vec3 o=P-P0;float l=length(o);if(l>1e-5){o/=l;V-=o*min(0.,dot(V,o));}}}
        loose=max(0.,loose-dt/3.4);
        vec3 want=wd>.5?normalize(face+rr*.5):normalize(rest+clamp((P-H)*vec3(1.,1.,.35)/max(tall,.3),-1.6,1.6)*.6*root);
        float ka=mix(root*52.,64.,wd)*(1.-smoothstep(0.,.4,lz));
        O+=cross(n,normalize(view+rr*1.7))*(1.-root)*(1.-wd)*mix(.5,1.5,m)*dt;
        O+=(ka*cross(n,want)+free*(vec3(sin(t*1.1+seed*70.),cos(t*.9+seed*31.),sin(t*.8+seed*83.))*1.7+cross(n,-u)*.35/deep+n*un*.5/deep))*dt;
        O/=1.+(mix(.55,5.2,max(root,wd)*(1.-smoothstep(0.,.4,lz))))*dt;float os=length(O);if(os>16.)O*=16./os;
        q=normalize(q+.5*dt*by(vec4(O,0.),q));if(q.w<0.)q=-q;
        att+=(smoothstep(.75,1.,root)*(1.-smoothstep(.1,.45,lz))*smoothstep(1.3*tall+.5,.6*tall+.2,length(P-goal))-att)*(1.-exp(-dt*9.));
        if(ring>0.){vec2 g=(P.xy*\${F}/max(P.z,.5)-planet.xy*vec2(asp,1.))/planet.z;fade*=mix(1.,max(smoothstep(.93,1.03,length(g)),smoothstep(46.4,45.8,P.z)),ring*m);}
        fade=mix(fade,1.,wd*smoothstep(.1,.4,lz));
        if(!put0)fade=min(fade,i2.w+dt*5.);
        o0=vec4(P,size);o1=vec4(q.xyz,loose);o2=vec4(V,P.z>.35?fade:0.);o3=vec4(O,att);o4=vec4(H,shut);o5=vec4(max(soft,smoothstep(5.,1.5,P.z)*(1.-front)),lum,front,lit);
      }\`, top + "out vec4 c;void main(){c=vec4(0.);}", ["o0", "o1", "o2", "o3", "o4", "o5"]];

    const DEEP = \`float deep(float z,float front){return mix((z*\${Z1}-\${Z2})/z,-.7,front);}\`;

    const plant = [top + \`layout(location=0) in vec4 a;layout(location=9) in vec3 c;layout(location=4) in vec4 i0;layout(location=5) in vec4 i1;layout(location=6) in vec4 i2;layout(location=7) in vec4 i3;layout(location=8) in vec4 i4;layout(location=10) in vec4 i5;
      uniform float H,dpr,asp,wake,part;uniform vec3 sun;flat out vec3 U,W,N,col,ray;flat out vec4 g1,g2,off;\${DEEP}
      void main(){
        vec3 P=i0.xyz;float kind=a.w,front=i5.z;gl_Position=vec4(3.);gl_PointSize=1.;
        U=W=N=ray=col=vec3(0.);g1=g2=off=vec4(0.);
        if(i0.w<=0.||i2.w<=0.||P.z<.35||(part>.5?front<=0.:front>0.))return;
        float bent=0.;
        if(kind>.5&&kind<1.5){vec3 d=P-i4.xyz;float most=i0.w*.8,l=length(d);bent=clamp(d.x/i0.w,-.8,.8);P=i4.xyz+d*max(0.,1.-most/max(l,1e-4));}
        vec2 n=P.xy*\${F}/P.z/vec2(asp,1.);float px=min(i0.w*\${F}*H/P.z*(1.+i5.w*.35),150.*dpr);
        if(part>1.5)px*=1.55;
        vec2 in1=clamp(n,-.999,.999);off=vec4((n-in1)*vec2(asp,-1.)*H/max(px,1.),bent,0.);if(abs(off.x)>2.||abs(off.y)>2.)return;
        gl_Position=vec4(in1,deep(kind<.5?max(P.z*.88-i0.w*1.2,.25):P.z,front),1.);gl_PointSize=px;
        col=c;if(kind>1.5)col=mix(c,vec3(1.,.95,.82),(1.-wake)*.8);col*=i5.y;
        g1=vec4(i2.w,i5.x,i4.w,i5.w);g2=vec4(part>1.5?3.:kind,a.z,px,front);if(part>1.5)g1.x*=front;
        if(kind<.5){
          vec4 q=vec4(i1.xyz,sqrt(max(0.,1.-dot(i1.xyz,i1.xyz))));vec3 f=normalize(P),r=normalize(vec3(f.z,0.,-f.x)),h=cross(f,r);mat3 m=mat3(r,h,f);
          U=vec3(1.-2.*(q.y*q.y+q.z*q.z),2.*(q.x*q.y+q.w*q.z),2.*(q.x*q.z-q.w*q.y))*m;W=vec3(2.*(q.x*q.y-q.w*q.z),1.-2.*(q.x*q.x+q.z*q.z),2.*(q.y*q.z+q.w*q.x))*m;N=cross(U,W);ray=sun*m;}
      }\`, top + \`flat in vec3 U,W,N,col,ray;flat in vec4 g1,g2,off;out vec4 frag;
      vec4 petal(vec3 q,float c,float re,float k,float e){
        float r=length(q.xy);if(r>1.1)return vec4(0.);
        float th=atan(q.y,q.x)*k,cs=cos(th),pet=abs(cs),R=re*(.37+.63*pow(pet,.62)),x=r/R;if(r>R+.3)return vec4(0.);
        vec2 rd=q.xy/max(r,1e-3);float fold=sin(th)*sign(cs)*.62*smoothstep(.1,.55,x),slope=2.*c*r*(1.-1.35*smoothstep(.5,1.,x)*(1.-g1.z));
        vec3 n=normalize(vec3(vec2(-rd.y,rd.x)*fold-rd*slope,1.));n=U*n.x+W*n.y+N*n.z;
        float back=step(0.,n.z),edge=abs(n.z);n*=1.-2.*back;
        float d=dot(n,ray),light=.40+.78*max(d,0.)+.42*max(-d,0.);
        light=mix(light,.32+.88*smoothstep(-.3,1.,dot(N,ray)),g2.w*.6);
        light*=mix(mix(.62,1.,smoothstep(.05,.62,r)),.72+.1*x,back)*(.88+.12*pet);
        vec3 h=normalize(ray+vec3(0.,0.,-1.));light+=pow(max(dot(n,h),0.),22.)*.22*(1.-back);
        vec3 C=col*light;C=mix(C,vec3(.40,.38,.355)*(.7+.6*max(d,0.)),smoothstep(.17,.10,r)*.8*(1.-back)*(1.-g1.z));
        C=mix(C,vec3(.24,.26,.24),smoothstep(.2,.08,r)*back);
        edge=max(.34,edge);return vec4(C,1.)*smoothstep(R+e/edge,R-(e+.03+g1.y*.42)/edge,r);
      }
      void main(){
        vec2 p=(gl_PointCoord*2.-1.-off.xy)*vec2(1.,-1.);float rs=dot(p,p);if(max(abs(p.x),abs(p.y))>1.||g2.x<.5&&rs>1.06)discard;float fade=g1.x,lit=g1.w,seed=g2.y;
        if(g2.x>2.5){float a=smoothstep(1.,.25,rs)*fade*.8;frag=vec4(vec3(.012,.012,.015)*a,a);return;}
        if(g2.x>1.5){frag=vec4(col*exp(-rs*5.)*fade,0.);return;}
        if(g2.x>.5){
          float y=p.y*.5+.5,b=0.,lean=(seed-.5)*.9+off.z*2.;if(abs(off.z)>.01)y/=1.-min(.5,off.z*off.z*.9);
          for(int i=0;i<3;i++){float o=float(i)-1.,x=p.x-o*.16-(o*.42+lean)*y*y;b=max(b,smoothstep(.09*(1.-y)+.035,0.,abs(x))*step(y,.96-abs(o)*.2));}
          float a=b*fade*smoothstep(0.,.34,y);frag=vec4(col*(.3+y*.8)*(1.+lit*1.6)*a,a);return;}
        float shut=g1.z,c=mix(.34+.5*fract(seed*91.),2.9,shut),re=1.02/(1.+.28*c),k=2.5,e=min(1.5/g2.z,.3);
        vec3 o=vec3(dot(vec3(p,0.),U),dot(vec3(p,0.),W),dot(vec3(p,0.),N)+c*re*re*.42),v=vec3(U.z,W.z,N.z);
        float A=c*dot(v.xy,v.xy),B=2.*c*dot(o.xy,v.xy)-v.z,C=c*dot(o.xy,o.xy)-o.z,D=B*B-4.*A*C;vec4 s=vec4(0.);
        if(D>0.){float Q=-.5*(B+(B<0.?-1.:1.)*sqrt(D)),t1=C/Q,t2=Q/max(A,1e-5);s=petal(o+v*min(t1,t2),c,re,k,e);if(s.a<.98)s+=petal(o+v*max(t1,t2),c,re,k,e)*(1.-s.a);}
        s.rgb*=.92+lit*.5;
        float halo=exp(-rs*3.4)*(.1*(1.-shut*.7)*(1.-g2.w)+lit*.2);
        frag=vec4((s.rgb+col*halo*(1.-s.a))*fade,s.a*fade);
      }\`];

    const stem = [top + \`layout(location=0) in vec4 a;layout(location=4) in vec4 i0;layout(location=5) in vec4 i1;layout(location=6) in vec4 i2;layout(location=7) in vec4 i3;layout(location=8) in vec4 i4;layout(location=10) in vec4 i5;
      uniform float T,t,grow,H,dpr;\${HILL}\${EYE}\${SPIN}\${DEEP}flat out vec4 g;out vec2 q;
      float rnd(float k){return fract(sin(a.z*127.1+k*7.31)*43758.5453);}
      void main(){
        gl_Position=vec4(3.);g=vec4(0.);q=vec2(0.);if(a.w>.4||i0.w<=0.||i5.z>0.)return;
        float d=mod(a.y-T,\${L}.),s=rnd(37.7),open=smoothstep(0.,1.,grow*2.-a.z-d/\${L}.*.4),tall=(.25+s*.95)*open,u=float(gl_VertexID>>1)/5.,side=float(gl_VertexID&1)*2.-1.;
        if(d<.6||d>34.||tall<.02)return;
        vec3 sky=eye(vec3(0.,1.,0.)),root=eye(vec3(a.x-cam.x,hill(vec2(a.x,T+d))-cam.y,d)),free=root+sky*tall*.94+vec3(sin(t*1.3+a.z*30.)*.05*tall,0.,0.);
        float c=.34+.5*fract(a.z*91.),re=1.02/(1.+.28*c);vec4 r=vec4(i1.xyz,sqrt(max(0.,1.-dot(i1.xyz,i1.xyz))));
        vec3 tip=mix(free,i0.xyz-axis(r)*c*re*re*.42*i0.w,i3.w)-root;float rise=dot(tip,sky);tip-=sky*rise;tip=root+sky*min(rise,tall*1.25)+tip*min(1.,3./max(length(tip),.01));vec3 mid=root+sky*max(tall*.62,dot(tip-root,sky)*.5),A=mix(root,mid,u),B=mix(mid,tip,u),P=mix(A,B,u),dir=B-A;
        float thin=smoothstep(3.4*tall+1.2,1.7*tall+.6,length(tip-root));if(min(root.z,min(mid.z,tip.z))<.35||thin<=0.)return;
        vec2 n=P.xy*\${F}/P.z,to=normalize(dir.xy*P.z-P.xy*dir.z+vec2(0.,1e-5));float wide=.024*(1.-.35*u)*\${F}/P.z,least=1.5/H,w=max(wide,least);
        n+=vec2(-to.y,to.x)*side*(w+1./H);gl_Position=vec4(n/vec2(asp,1.),deep(P.z,0.),1.);
        q=vec2(side*(1.+1./(H*w)),u);g=vec4(thin*smoothstep(34.,20.,d)*smoothstep(.7,2.4,d)*min(1.,wide/least+.25),H*w,i5.y*(1.+i5.w*.8),fract(a.z*61.));
      }\`, top + \`flat in vec4 g;in vec2 q;out vec4 c;void main(){float a=clamp((1.-abs(q.x))*g.y*.8+.5,0.,1.)*g.x;c=vec4(mix(vec3(.10,.108,.10),vec3(.30,.32,.30),q.y)*(.62-.38*q.x)*(.75+.5*g.w)*g.z*a,a);}\`];

    const stars = [top + \`layout(location=0) in vec4 a;layout(location=9) in vec3 c;uniform float t,dpr;\${EYE}flat out vec4 k;
      void main(){vec3 p=eye(vec3(sin(a.x)*cos(a.y),sin(a.y),cos(a.x)*cos(a.y))*150.);gl_Position=vec4(p.x*\${F}/asp,p.y*\${F},.99*p.z,p.z);gl_PointSize=(1.2+a.z*a.z*a.z*3.4)*dpr;k=vec4(c*(.45+.55*sin(t*(.4+a.z)+a.z*40.)),0.);}\`,
      top + \`flat in vec4 k;out vec4 c;void main(){vec2 p=gl_PointCoord*2.-1.;c=k*exp(-dot(p,p)*5.);}\`];
    return { sim, plant, stem, stars, SIZE: 96 };
  })();

  const plants = () => flora ? flora.sim : plainPlant();
  let sim = program(...plants());

  const gx = 90, gz = 70, grid = [], idx = [];
  for (let j = 0; j <= gz; j++) for (let i = 0; i <= gx; i++) grid.push((i / gx - .5) * 300, Math.pow(j / gz, 1.6) * (L + 25));
  for (let j = 0; j < gz; j++) for (let i = 0; i < gx; i++) { const k = j * (gx + 1) + i; idx.push(k, k + 1, k + gx + 1, k + 1, k + gx + 2, k + gx + 1); }

  const dice = s => () => (s = s * 16807 % 2147483647) / 2147483647, toss = dice(20261224);
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
  const petals = ["#ffffff", "#ffffff", "#f3f3f4", "#e4e4e7", "#c9c9cf", "#dcdaea", "#f0e4e6", "#dbe3ea"].map(rgb);
  const blades = ["#3b3d40", "#4a4b4f", "#33353b", "#424845"].map(rgb), glow = ["#ffffff", "#dcdce4"].map(rgb);
  const bell = () => (toss() + toss() + toss() - 1.5) / 1.5, CAST = small ? 760 : 1500;
  const list = [], put = (n, kind, spread, pal) => { for (let i = 0; i < n; i++) list.push([i % 4 ? bell() * spread : (toss() * 2 - 1) * 105, toss() * L, toss(), kind, ...pal[toss() * pal.length | 0]]); };
  put(small ? 6500 : 15000, 0, 62, petals); put(small ? 4000 : 8000, 1, 66, blades); put(small ? 200 : 430, 2, 30, glow);
  const cast = list.slice(0, CAST); list.sort((p, q) => q[1] - p[1]);
  const nStars = small ? 600 : 1500; for (let i = 0; i < nStars; i++) list.push([(toss() - .5) * 3, .02 + toss() * 1.3, toss(), 3, ...petals[i % petals.length]]);
  const count = list.length - nStars, depth = Float32Array.from(list.slice(0, count), p => p[1]), rank = new Map(list.map((p, i) => [p, i])), slots = cast.map(p => rank.get(p));
  const buffer = (type, data, use = gl.STATIC_DRAW) => { const b = gl.createBuffer(); gl.bindBuffer(type, b); gl.bufferData(type, data, use); return b; };
  const bGrid = buffer(gl.ARRAY_BUFFER, new Float32Array(grid)), bIdx = buffer(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(idx)), bPlants = buffer(gl.ARRAY_BUFFER, new Float32Array(list.flat()));
  const places = new Float32Array(list.length * 6), bPlaces = buffer(gl.ARRAY_BUFFER, places, gl.DYNAMIC_DRAW), bCast = gl.createBuffer();

  const disc = (x, y, cx, cy, r) => Math.hypot(x - cx, y - cy) - r, meld = (a, b, k) => { const q = Math.max(0, 1 - Math.abs(a - b) / k); return Math.min(a, b) - q * q * k / 4; };
  const slab = (x, y, cx, cy, w, h, r) => { const a = Math.abs(x - cx) - w + r, b = Math.abs(y - cy) - h + r; return Math.hypot(Math.max(a, 0), Math.max(b, 0)) + Math.min(Math.max(a, b), 0) - r; };
  const FIGURES = {
    piece: { edge: .17, deep: .2, lap: .045, roll: -.16, out: (x, y) => Math.max(meld(meld(slab(x, y, -.17, -.17, .72, .72, .13), disc(x, y, -.17, .72, .25), .1), disc(x, y, .72, -.17, .25), .1), -disc(x, y, -.71, -.17, .25), -disc(x, y, -.17, -.71, .25)) },
    lens: { edge: .15, deep: .15, lap: .036, roll: 0, out: (x, y) => { const k = Math.max(0, Math.min(1, ((x - .2) - (y + .2)) / 1.16)), h = Math.hypot(x - .2 - k * .58, y + .2 + k * .58) - .16; return meld(Math.abs(Math.hypot(x + .2, y - .2) - .56) - .13, h, .1); } },
    ghost: { edge: .3, deep: .5, lap: .07, roll: 0, high: (x, y) => .62 * Math.sqrt(Math.max(0, .648 - x * x - Math.max(0, y - .195) ** 2)) + .02, out: (x, y) => { const a = Math.abs(x); return Math.min(Math.hypot(x, y - .195) - .805, slab(x, y, 0, -.2685, .805, .4635, 0), Math.hypot(Math.min(a, Math.abs(a - .537)), y + .732) - .268); } }
  };
  const sprout = function* (f) {
    const R = dice(77), spots = [], half = CAST >> 1, { edge, deep, out } = f; let gap = 0, tries = 0;
    const high = f.high || ((x, y) => { const u = 1 - Math.max(0, Math.min(1, -out(x, y) / edge)); return deep * Math.sqrt(1 - u * u); });
    const at = (x, y) => {
      if (out(x, y) > -.006) return null; let gx = (high(x - .01, y) - high(x + .01, y)) / .02, gy = (high(x, y - .01) - high(x, y + .01)) / .02; const s = Math.min(1, 4 / Math.max(1e-6, Math.hypot(gx, gy))); gx *= s; gy *= s; const l = Math.hypot(1, gx, gy);
      return [x, y, high(x, y) - f.lap, gx / l, gy / l, l];
    };
    let area = 0; for (let i = 0; i < 4000; i++) { const p = at(R() * 2 - 1, R() * 2 - 1); if (p) area += p[5] / 1000; }
    for (const face of [-1, 1]) {
      let g = Math.sqrt(.74 * area / half), miss = 0, n = 0; const cell = g, cells = new Map(), key = (x, y, z) => (x + 60) * 14400 + (y + 60) * 120 + z + 60;
      while (n < half) {
        if (++tries % 200 === 0) yield;
        const p = at(R() * 2 - 1, R() * 2 - 1); if (!p || R() * 4.2 > p[5]) continue;
        const c = p.slice(0, 3).map(v => Math.floor(v / cell)); let free = true;
        for (let i = -1; i < 2 && free; i++) for (let j = -1; j < 2 && free; j++) for (let k = -1; k < 2 && free; k++) for (const q of cells.get(key(c[0] + i, c[1] + j, c[2] + k)) || []) if ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2 < g * g) { free = false; break; }
        if (!free) { if (++miss > 260) { g *= .965; miss = 0; } continue; }
        const id = key(...c); if (cells.has(id)) cells.get(id).push(p); else cells.set(id, [p]);
        n++; miss = 0; spots.push([p[0], p[1], p[2] * face, (.86 + .28 * R()), p[3], p[4]]);
      }
      gap = Math.max(gap, g);
    }
    f.gap = gap; f.spots = spots;
  };
  const lay = () => { if (two) gl.bindVertexArray(null); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, bCast); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(slots), gl.DYNAMIC_DRAW); };
  let shown = null;
  const take = f => {
    const R = dice(5), free = slots.slice(), order = f.spots.map(p => [R(), p]).sort((p, q) => p[0] - q[0]);
    order.forEach(([, p]) => {
      let best = 0, b = 1e9; for (let i = shown ? 28 : 1; i--;) { const k = R() * free.length | 0, o = free[k] * 6, l = (places[o] - p[0]) ** 2 + (places[o + 1] - p[1]) ** 2 + (places[o + 2] - p[2]) ** 2 * .3; if (l < b) { b = l; best = k; } }
      next.set(p, free[best] * 6); free[best] = free[free.length - 1]; free.pop();
    });
    places.set(next); gl.bindBuffer(gl.ARRAY_BUFFER, bPlaces); gl.bufferSubData(gl.ARRAY_BUFFER, 0, places); shown = f; fresh = 0; moved = 1;
    slots.sort((a, b) => places[b * 6 + 2] - places[a * 6 + 2]); lay();
  }, next = new Float32Array(places.length);

  const gaze = (() => {
    const { high, lap } = FIGURES.ghost, v = [], n = 40, dot = (side, r, a) => {
      const x = side * .262 + Math.cos(a) * r * .128, y = .085 + Math.sin(a) * r * .172, gx = (high(x - .01, y) - high(x + .01, y)) / .02, gy = (high(x, y - .01) - high(x, y + .01)) / .02;
      v.push(x, y, lap - high(x, y) - .055, r, gx, gy);
    };
    for (const side of [-1, 1]) for (const [a, b] of [[0, .5], [.5, 1]]) for (let i = 0; i < n; i++) { const p = i / n * TAU, q = (i + 1) / n * TAU; dot(side, a, p); dot(side, b, p); dot(side, b, q); dot(side, a, p); dot(side, b, q); dot(side, a, q); }
    return { n: v.length / 6, b: buffer(gl.ARRAY_BUFFER, new Float32Array(v)), lid: 0, ...program(\`attribute vec4 v;attribute vec2 g;uniform mat3 pose;uniform vec4 seat;uniform float asp,open;varying vec2 k;
      void main(){vec3 l=pose*vec3(v.x,.085+(v.y-.085)*open,v.z),f=normalize(pose*vec3(g,-1.));float R=seat.z*24./\${FOCAL};vec3 V=vec3(seat.xy*vec2(asp,1.)*24./\${FOCAL},24.)+l*R;
        k=vec2(v.w,smoothstep(.02,.3,-dot(f,normalize(V))));gl_Position=vec4(V.x*\${FOCAL}/asp,V.y*\${FOCAL},0.,V.z);}\`,
      \`precision mediump float;varying vec2 k;uniform float soft;void main(){float a=smoothstep(1.,1.-soft,k.x)*k.y;gl_FragColor=vec4(vec3(.014,.014,.018)*a,a);}\`) };
  })();

  const makeBed = () => {
    const [show, stalk, night] = [flora.plant, flora.stem, flora.stars].map(p => program(...p)), SIZE = flora.SIZE, sun = [-.5, .65, -.57].map(v => v / Math.hypot(.5, .65, .57));
    let now = 0, anew = true, was = null, tried = 0, proof = null, waited = 0; const glance = gl.createBuffer();
    const read = (buf, stride, base, div, ...parts) => { gl.bindBuffer(gl.ARRAY_BUFFER, buf); parts.forEach(([at, n, off]) => { gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, n, gl.FLOAT, false, stride, base + off); gl.vertexAttribDivisor(at, div); }); };
    const vao = fill => { const v = gl.createVertexArray(); gl.bindVertexArray(v); fill(); gl.bindVertexArray(null); return v; };
    const FIVE = [[4, 4, 0], [5, 4, 16], [6, 4, 32], [7, 4, 48], [8, 4, 64]], stem = vao(() => { [0, 4, 5, 6, 7, 8, 10].forEach(at => { gl.enableVertexAttribArray(at); gl.vertexAttribDivisor(at, 1); }); });
    const state = [0, 1].map(() => {
      const buf = buffer(gl.ARRAY_BUFFER, new Float32Array(count * SIZE / 4), gl.DYNAMIC_COPY), out = gl.createTransformFeedback();
      gl.bindTransformFeedback(gl.TRANSFORM_FEEDBACK, out); gl.bindBufferBase(gl.TRANSFORM_FEEDBACK_BUFFER, 0, buf); gl.bindTransformFeedback(gl.TRANSFORM_FEEDBACK, null);
      return { buf, out, step: vao(() => { read(bPlants, 28, 0, 0, [0, 4, 0]); read(bPlaces, 24, 0, 0, [1, 4, 0], [2, 2, 16]); read(buf, SIZE, 0, 0, ...FIVE); }),
        show: vao(() => { read(bPlants, 28, 0, 0, [0, 4, 0], [9, 3, 16]); read(buf, SIZE, 0, 0, ...FIVE, [10, 4, 80]); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, bCast); }) };
    });
    const sky = vao(() => read(bPlants, 28, count * 28, 0, [0, 4, 0], [9, 3, 16])); gl.bindBuffer(gl.ARRAY_BUFFER, null);
    return {
      needs: [show, stalk, night],

      step(un, dt, at) {
        gl.uniform1f(un.dt, dt); gl.uniform1f(un.anew, anew || still ? 1 : 0); gl.uniform1f(un.gust, hand.gust); gl.uniform4f(un.hand, hand.x, hand.y, hand.vx, hand.vy); gl.uniform2f(un.reach, hand.on, small ? .19 : .21); was = was || [...at, T]; gl.uniform4f(un.was, was[0], was[1], was[2], was[3]); gl.uniform1f(un.T0, was[4]); was = [...at, T]; anew = false;
        gl.uniform1f(un.fresh, fresh); gl.uniform1f(un.moved, moved); gl.uniform1f(un.fall, fall); moved = fall = 0;
        const to = 1 - now; gl.bindBuffer(gl.ARRAY_BUFFER, null); gl.bindVertexArray(state[now].step); gl.enable(gl.RASTERIZER_DISCARD); gl.bindTransformFeedback(gl.TRANSFORM_FEEDBACK, state[to].out);
        gl.beginTransformFeedback(gl.POINTS); gl.drawArrays(gl.POINTS, 0, count); gl.endTransformFeedback();
        gl.bindTransformFeedback(gl.TRANSFORM_FEEDBACK, null); gl.disable(gl.RASTERIZER_DISCARD); gl.bindVertexArray(null); now = to;
      },

      sane() {
        if (tried > 3) return true;
        if (!tried && ![show, stalk, night].every(q => q.ok)) return false;
        const n = Math.min(count, 300), k = SIZE / 4;
        if (!proof) {
          gl.bindBuffer(gl.COPY_READ_BUFFER, state[now].buf); gl.bindBuffer(gl.COPY_WRITE_BUFFER, glance); gl.bufferData(gl.COPY_WRITE_BUFFER, n * SIZE, gl.STREAM_READ);
          gl.copyBufferSubData(gl.COPY_READ_BUFFER, gl.COPY_WRITE_BUFFER, 0, 0, n * SIZE); gl.bindBuffer(gl.COPY_READ_BUFFER, null); gl.bindBuffer(gl.COPY_WRITE_BUFFER, null);
          proof = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); gl.flush(); waited = 0; if (!still) return true;
        }
        if (!still && ++waited < 90 && gl.getSyncParameter(proof, gl.SYNC_STATUS) !== gl.SIGNALED) return true;
        gl.deleteSync(proof); proof = null; tried++;
        const all = new Float32Array(n * k); gl.bindBuffer(gl.COPY_READ_BUFFER, glance); gl.getBufferSubData(gl.COPY_READ_BUFFER, 0, all); gl.bindBuffer(gl.COPY_READ_BUFFER, null);
        let there = 0, astray = 0;
        for (let i = 0; i < n; i++) {
          const s = all.subarray(i * k, i * k + k), off = Math.hypot(s[0] - s[16], s[1] - s[17], s[2] - s[18]);
          if (!s.every(Number.isFinite) || Math.hypot(s[4], s[5], s[6]) > 1.01) return false;
          if (off > 60) astray++;
          if (Math.abs(s[18]) > .01 && Math.abs(s[18]) < 400) there++;
        }
        return there > n * .9 && astray < n * .2;
      },
      stars(shared, t) { gl.useProgram(night.p); shared(night.un); gl.uniform1f(night.un.t, t); gl.uniform1f(night.un.dpr, dpr); gl.bindVertexArray(sky); gl.drawArrays(gl.POINTS, 0, nStars); gl.bindVertexArray(null); },
      use(part) { gl.useProgram(show.p); const { un } = show; gl.uniform1f(un.H, cv.height); gl.uniform1f(un.dpr, dpr); gl.uniform1f(un.asp, asp); gl.uniform1f(un.wake, wake); gl.uniform1f(un.part, part); gl.uniform3f(un.sun, ...sun); gl.bindVertexArray(state[now].show); },
      cast() { for (const part of [2, 1]) { this.use(part); gl.drawElements(gl.POINTS, slots.length, gl.UNSIGNED_SHORT, 0); } gl.bindVertexArray(null); },
      stems(shared, t, open) { gl.useProgram(stalk.p); shared(stalk.un); gl.uniform1f(stalk.un.t, t); gl.uniform1f(stalk.un.grow, open); gl.uniform1f(stalk.un.H, cv.height); },
      stem(from, n) { gl.useProgram(stalk.p); gl.bindVertexArray(stem); read(bPlants, 28, from * 28, 1, [0, 4, 0]); read(state[now].buf, SIZE, from * SIZE, 1, ...FIVE, [10, 4, 80]); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 12, n); },
      again() { gl.useProgram(show.p); gl.bindVertexArray(state[now].show); }
    };
  };
  let bed = flora ? makeBed() : null;
  const hand = { x: 0, y: 0, vx: 0, vy: 0, on: 0, gust: 0, at: scrollY };

  let dpr = 1, asp = 1, quality = 1, share = 1, crop = 1, SVH = svh(), lost = false;
  let T = 20, speed = 1.4, push = 0, lastY = scrollY, mx = 0, my = 0, want = 0, fresh0 = true, px = 0, py = 0, up = 0, orb = 0, lx = 0, ly = 0, wave = [0, 0, 9], wake = still ? 1 : 0, spin = 0, lastSpin = 0, view = { cx: 0, cy: 0, rot: [0, 0] };
  let word = 0, fresh = 9, moved = 0, fall = 0;

  const ball = document.querySelector(".planet"), rings = ball.querySelectorAll(".pr"); let home = null, seat = null, lift = 0, look = "", ringLook = "";
  const skyline = nx => {
    const { cx, cy, rot } = view, C = Math.cos(rot[0]), S = Math.sin(rot[0]), c = Math.cos(rot[1]), q = Math.sin(rot[1]); let top = -9;
    for (let z = 7; z < 150; z *= 1.18) { const X = nx * asp / FOCAL * z, h = hill(cx + X * C + z * S, T + z * C - X * S) - cy; top = Math.max(top, (h * c - z * q) * FOCAL / (h * q + z * c)); }
    return top;
  };
  const clearSky = () => {
    const V = cv.clientHeight, at = x => skyline(x / innerWidth * 2 - 1), top = Math.max(at(home.x - home.r * 1.8), at(home.x), at(home.x + home.r * 1.8));
    return Math.max(Math.min(0, 74 + home.r - home.y), Math.min(0, (1 - top) / 2 * V - home.r * 1.45 - home.y));
  };

  let aimed = null, chair = null, box = null, growing = null; const spun = { yaw: 0, v: 0, pitch: 0, on: 0 }; let grab = null;
  const measure = () => {
    if (!chair || !chair.isConnected) { box = null; return; }
    const b = chair.getBoundingClientRect(); box = b.width ? { x: b.left + b.width / 2, y: b.top + scrollY + b.height / 2, r: Math.min(b.width, b.height) / 2 } : null;
  };
  const poseOf = (f, t) => {
    const a = -(spun.yaw + (Math.sin(t * .5) * .3 + lx * .3) * (1 - spun.on)), p = Math.sin(t * .37) * .07 + (ly * .16) * (1 - spun.on) + spun.pitch, r = f.roll + Math.sin(t * .31) * .035;
    const ca = Math.cos(a), sa = Math.sin(a), cp = Math.cos(p), sp = Math.sin(p), cr = Math.cos(r), sr = Math.sin(r);
    return [cr * ca, sr * cp + cr * sa * sp, sr * sp - cr * sa * cp, -sr * ca, cr * cp - sr * sa * sp, cr * sp + sr * sa * cp, sa, -ca * sp, ca * cp];
  };
  const touches = (X, Y) => {
    if (!shown || !box || word < .6) return false; const u = (X - box.x) / box.r, v = (box.y - scrollY - Y) / box.r, c = Math.cos(shown.roll), s = Math.sin(shown.roll);
    return shown.out(u * c + v * s, v * c - u * s) < .1 || Math.abs(spun.yaw) > .3 && Math.hypot(u, v) < .8;
  };
  const turn = dt => {
    if (grab) spun.yaw += (grab.yaw - spun.yaw) * (1 - Math.exp(-dt * 26));
    else if (spun.yaw || spun.v) {
      const off = spun.yaw - Math.round(spun.yaw / TAU) * TAU, calm = 1 / (1 + spun.v * spun.v * .2);
      spun.v -= (off * 13 * calm + spun.v * (.75 + 4.6 * calm)) * dt; spun.yaw += spun.v * dt;
      if (Math.abs(off) < .003 && Math.abs(spun.v) < .02) spun.yaw = spun.v = 0;
    }
    spun.pitch += ((grab ? grab.pitch : 0) - spun.pitch) * (1 - Math.exp(-dt * 7));
    const free = grab && grab.far > 3 || spun.yaw || spun.v ? 1 : 0; spun.on += (free - spun.on) * (1 - Math.exp(-dt * (free ? 9 : 4))); if (!free && spun.on < .002) spun.on = 0;
  };
  if (!still) {
    addEventListener("pointerdown", e => {
      if (grab || e.button || !e.target.closest || !e.target.closest(".seat") || !touches(e.clientX, e.clientY)) return;
      grab = { id: e.pointerId, x: e.clientX, x0: e.clientX, y0: e.clientY, far: 0, yaw: spun.yaw, pitch: 0, mouse: e.pointerType === "mouse", way: [] }; spun.v = 0; root.classList.add("held");
    }, { passive: true });
    addEventListener("pointermove", e => {
      if (!grab || e.pointerId !== grab.id) return; const R = Math.max(40, box ? box.r * .8 : 100);
      grab.far = Math.max(grab.far, Math.hypot(e.clientX - grab.x0, e.clientY - grab.y0)); if (grab.far > 3) grab.yaw += (e.clientX - grab.x) / R * 1.15; grab.x = e.clientX; grab.way.push([e.timeStamp, grab.yaw]); while (e.timeStamp - grab.way[0][0] > 90) grab.way.shift();
      if (grab.mouse) grab.pitch = Math.max(-.42, Math.min(.42, (grab.y0 - e.clientY) / R * .4));
    }, { passive: true });
    const drop = e => {
      if (!grab || e && e.pointerId !== grab.id) return; if (e && e.type === "pointerup" && grab.far < 5) wave = [...ndc(e), 0]; const { far, way } = grab, a = way[0], b = way[way.length - 1]; grab = null; root.classList.remove("held");
      spun.v = far >= 8 && e && a && b[0] - a[0] > 8 && e.timeStamp - b[0] < 70 ? Math.max(-17, Math.min(17, (b[1] - a[1]) / (b[0] - a[0]) * 1000)) : 0;
    };
    ["pointerup", "pointercancel"].forEach(ev => addEventListener(ev, drop, { passive: true })); addEventListener("blur", () => drop());
    addEventListener("mousedown", e => { if (grab) e.preventDefault(); });
  }

  const resize = () => {
    SVH = svh(); const area = cv.clientWidth * cv.clientHeight, budget = small ? 1.1e6 : 2e6;
    dpr = Math.min(devicePixelRatio || 1, 1.5, Math.sqrt(budget / area)) * quality;

    ball.style.cssText = ""; const b = ball.getBoundingClientRect(), big = Math.max(b.width, Math.min(innerWidth * .17, cv.clientHeight * .19) / .23);
    home = { x: b.left + b.width / 2, y: b.top + b.height / 2, r: b.width * .23, big: big * .23 }; seat = seat && !still ? seat : { ...home };
    ball.style.cssText = \`width:\${big}px;right:auto;left:\${home.x - big / 2}px;top:\${home.y - big / 2}px;will-change:transform\`; look = "";
    const w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr); if (cv.width !== w) cv.width = w; if (cv.height !== h) cv.height = h; asp = cv.width / cv.height;
    gl.viewport(0, 0, cv.width, cv.height); high = cv.clientHeight || innerHeight; measure(); plot(); if (still) draw(9, 1);
  };
  let high = cv.clientHeight || innerHeight;
  const ndc = e => [e.clientX / innerWidth * 2 - 1, 1 - e.clientY / high * 2];
  addEventListener("pointermove", e => { if (e.pointerType !== "touch") { [mx, my] = ndc(e); want = 1; } }, { passive: true });
  ["touchstart", "touchmove"].forEach(ev => addEventListener(ev, e => { [mx, my] = ndc(e.touches[0]); want = 1; }, { passive: true }));
  ["touchend", "touchcancel"].forEach(ev => addEventListener(ev, () => { want = 0; }, { passive: true }));
  root.addEventListener("pointerleave", () => { want = 0; });
  addEventListener("pointerdown", e => { if (!grab) wave = [...ndc(e), 0]; }, { passive: true });

  let plan = { up: 0, orb: 0, way: 0 }, away = false;
  const plot = () => {
    const y = scrollY, end = Math.max(0, root.scrollHeight - innerHeight), long = ramp(end, SVH * 1.5, SVH * 2.3), back = 1 - ramp(y, end - SVH * .95, end - SVH * .12);
    plan = { up: ramp(y, SVH * .12, SVH) * back * long, orb: ramp(y, SVH * .8, SVH * 1.8) * back * long, way: Math.max(0, Math.min(1, (y - SVH) / Math.max(1, end - SVH * 2))) };
    if (box) { const low = box.y - box.r * .35 - y - 60; away = low < (away ? 26 : 0); }
  };
  let asked = 0;
  addEventListener("scroll", () => {
    push = Math.min(push + Math.abs(scrollY - lastY) * .03, 12); lastY = scrollY; plot();
    if (still && !asked && box && scrollY < box.y + box.r * 2) asked = requestAnimationFrame(() => { asked = 0; draw(9, 1); });
  }, { passive: true });

  function draw(t, grown, dt = 0) {
    const cx = Math.sin(T * .011) * 5, turned = Math.cos(T * .011) * .055, cy = Math.max(hill(cx, T), hill(cx, T + 4)) + 2.5 + (1 - grown) * 5;
    const rot = [turned + lx * .06, -.1 + ly * .035 - (1 - grown) * .1 + orb * .74]; view = { cx, cy, rot };
    const W = innerWidth, V = cv.clientHeight, k = orb, ox = W * (.64 - .3 * Math.sin(plan.way * Math.PI)), oy = V * (.5 + .05 * Math.cos(plan.way * 9)), or = Math.min(W * .17, V * .19);
    const hy = seat.y + lift, bx = seat.x + (ox - seat.x) * k, by = hy + (oy - hy) * k - Math.sin(k * Math.PI) * V * .05, br = seat.r + (or - seat.r) * k;
    const to = \`translate(\${(bx - home.x).toFixed(1)}px,\${(by - home.y).toFixed(1)}px) scale(\${(br / home.big).toFixed(4)})\`, ro = (1 - Math.min(1, k * 1.6)).toFixed(1);
    if (to !== look) ball.style.transform = look = to;
    if (ro !== ringLook) { ringLook = ro; rings.forEach(e => { e.style.opacity = ro; }); }
    const shared = u => { gl.uniform3f(u.cam, cx, cy, 0); gl.uniform2f(u.rot, rot[0], rot[1]); gl.uniform1f(u.asp, asp); gl.uniform1f(u.T, T); };
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    if (still) { if (growing) { while (!growing.next().done); growing = null; } if (aimed && box && shown !== aimed) take(aimed); word = gaze.lid = aimed && box ? 1 : 0; }

    const setPlants = (part = 0) => {
      const { p, at, un } = sim; gl.useProgram(p); shared(un);
      gl.uniform1f(un.t, t); gl.uniform1f(un.H, cv.height); gl.uniform1f(un.dpr, dpr); gl.uniform1f(un.grow, grown); gl.uniform1f(un.up, up); gl.uniform1f(un.orb, orb); gl.uniform1f(un.spin, spin); gl.uniform1f(un.part, part);
      gl.uniform3f(un.planet, bx / W * 2 - 1, 1 - by / V * 2, br / V * 2); gl.uniform1f(un.share, share); if (soft) gl.uniform1i(un.sheet, 0); gl.uniform3f(un.wave, wave[0], wave[1], wave[2]); gl.uniform1f(un.wake, wake);
      gl.uniform1f(un.word, shown && box ? word : 0); if (shown && box) { gl.uniform4f(un.seat, box.x / W * 2 - 1, 1 - (box.y - scrollY) / V * 2, box.r / V * 2, shown.gap * 2.5); gl.uniformMatrix3fv(un.pose, false, poseOf(shown, t)); }
      if (bed) return;
      gl.bindBuffer(gl.ARRAY_BUFFER, bPlaces); [[at.w, 4, 0], [at.e, 2, 16]].forEach(([i, n, off]) => { if (i != null) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, 24, off); } });
      gl.bindBuffer(gl.ARRAY_BUFFER, bPlants); gl.enableVertexAttribArray(at.a); gl.enableVertexAttribArray(at.c); gl.vertexAttribPointer(at.a, 4, gl.FLOAT, false, 28, 0); gl.vertexAttribPointer(at.c, 3, gl.FLOAT, false, 28, 16);
    };
    if (bed) {
      setPlants(); bed.step(sim.un, dt, [cx, cy, ...rot]);
      if (!sim.ok || !bed.sane()) { bed = null; sim = program(...plainPlant()); return draw(t, grown, dt); }
    }
    const usePlants = part => bed ? bed.use(part || 0) : setPlants(part);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.disable(gl.DEPTH_TEST);
    if (bed) bed.stars(shared, t); else { usePlants(); gl.drawArrays(gl.POINTS, count, nStars); }

    gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.useProgram(ground.p); shared(ground.un); gl.uniform3f(ground.un.haze, .15, .147, .162);
    gl.bindBuffer(gl.ARRAY_BUFFER, bGrid); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, bIdx); gl.enableVertexAttribArray(ground.at.g); gl.vertexAttribPointer(ground.at.g, 2, gl.FLOAT, false, 0, 0); gl.drawElements(gl.TRIANGLES, idx.length, gl.UNSIGNED_SHORT, 0);

    gl.depthMask(false);
    const m = (T % L + L) % L, seek = y => { let lo = 0, hi = count; while (lo < hi) { const mid = lo + hi >> 1; if (depth[mid] >= y) lo = mid + 1; else hi = mid; } return lo; };
    const lo = seek(m), past = d => { const y = m + d; return y < L ? count - lo + seek(y) : seek(y - L) - lo; };
    const row = (from, to, go) => { const cut = count - lo; if (from < cut && to > from) go(lo + from, Math.min(to, cut) - from); if (to > cut) go(Math.max(from, cut) - cut, to - Math.max(from, cut)); };
    const heads = (at, n) => { if (n > 0) gl.drawArrays(gl.POINTS, at, n); }, stems = (at, n) => { if (n > 0) bed.stem(at, n); };
    const near = bed && up < .985 && orb < .7 ? [34, 27, 22, 18, 15, 12.5, 10.5, 8.8, 7.4, 6.2, 5.2, 4.3, 3.5, 2.7, 1.9] : [];
    if (near.length) bed.stems(shared, t, grown); usePlants(); let from = 0, d0 = L;
    for (const d of [...near, 0]) {
      const to = d > 0 ? past(d) : count;
      if (near.length && d0 <= 34) { row(from, to, stems); bed.again(); }
      row(from, to, heads); from = to; d0 = d;
    }
    if (bed) gl.bindVertexArray(null);
    if (word > 0 && shown) {
      gl.disable(gl.DEPTH_TEST);
      if (bed) bed.cast(); else { gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, bCast); for (const part of [2, 1]) { setPlants(part); gl.drawElements(gl.POINTS, slots.length, gl.UNSIGNED_SHORT, 0); } }
      if (shown === FIGURES.ghost && box && gaze.lid > .02) {
        const { p, un, at } = gaze, beat = t % 5.3, open = gaze.lid * (still || beat > .2 ? 1 : Math.max(.04, Math.abs(beat - .1) * 10)); gl.useProgram(p);
        gl.uniform1f(un.asp, asp); gl.uniform1f(un.open, open); gl.uniform1f(un.soft, Math.min(.5, 18 / (box.r * dpr))); gl.uniform4f(un.seat, box.x / W * 2 - 1, 1 - (box.y - scrollY) / V * 2, box.r / V * 2, 0); gl.uniformMatrix3fv(un.pose, false, poseOf(shown, t));
        gl.bindBuffer(gl.ARRAY_BUFFER, gaze.b); gl.enableVertexAttribArray(at.v); gl.vertexAttribPointer(at.v, 4, gl.FLOAT, false, 24, 0); gl.enableVertexAttribArray(at.g); gl.vertexAttribPointer(at.g, 2, gl.FLOAT, false, 24, 16); gl.drawArrays(gl.TRIANGLES, 0, gaze.n);
      }
      gl.enable(gl.DEPTH_TEST);
    }
    gl.depthMask(true);
  }

  api.plot = () => { measure(); plot(); if (still) draw(9, 1); };
  api.figure = (name, el) => { aimed = FIGURES[name] || null; chair = el || null; measure(); plot(); growing = aimed && !aimed.spots ? sprout(aimed) : null; if (still) draw(9, 1); };
  let veil = null, dark = false;

  api.leave = off => { dark = false; if (off) push = 9; const old = veil; veil = cv.animate([{ opacity: off ? 1 : 0 }, { opacity: off ? 0 : 1 }], { duration: off ? 520 : 900, delay: off ? 100 : 0, easing: "ease-in-out", fill: off ? "both" : "backwards" }); if (old) old.cancel(); const mine = veil; if (off) mine.onfinish = () => { if (veil === mine) dark = true; }; };
  api.ripple = (X, Y) => { wave = [X / innerWidth * 2 - 1, 1 - Y / high * 2, 0]; };
  cv.addEventListener("webglcontextlost", () => { lost = true; cv.style.display = "none"; root.classList.add("flat"); });
  addEventListener("resize", resize); addEventListener("load", api.plot); resize();
  if (still) return api;

  up = plan.up; orb = plan.orb; spin = lastSpin = scrollY / SVH * .22;
  let last = performance.now(), first = last, opened = last, slow = 0, seen = 0, level = 0, before = 0, settled = false, ready = false;
  const needs = [ground, sim, gaze, ...(bed ? bed.needs : [])];
  const loop = now => {
    if (lost) return;
    requestAnimationFrame(loop); if (dark) { last = now; return; }
    if (!ready) { if (side && now - opened < 4000 && !needs.every(q => q.done())) return; ready = true; last = first = now - 16; }

    const gap = now - last;
    if (gap < 200 && ++seen > 40) { slow += gap; if (seen === 110) {
      const avg = slow / 70; seen = slow = 0;
      if (avg > 20 && level < 4 && !settled) { if (level > 1 && avg > before * .93) { settled = true; level = 0; } else { before = avg; level++; } quality = [1, .8, .65, .55, .55][level]; crop = [1, 1, .85, .7, .5][level]; resize(); }
    } }
    const dt = Math.max(.001, Math.min((now - last) / 1000, .06)); last = now;
    share += Math.max(-dt * .05, Math.min(dt * .05, crop - share)); push *= Math.pow(.05, dt); wake = Math.min(1, wake + dt * .3);
    lift += (clearSky() - lift) * (1 - Math.exp(-dt * 1.1)); for (const k of ["x", "y", "r"]) seat[k] += (home[k] - seat[k]) * (1 - Math.exp(-dt * 2.2));

    if (growing) { const till = performance.now() + 3; let step; do step = growing.next(); while (!step.done && performance.now() < till); if (step.done) growing = null; }
    const stand = aimed && box && !away && now - first > 900; if (stand && shown !== aimed && aimed.spots && !growing && (bed || word < .01)) take(aimed);
    const goal = stand && shown === aimed ? 1 : stand && shown && word > .01 && bed ? 1 : 0;
    if (!goal && dropped !== goal && word > .5) fall = 1; dropped = goal;
    word += Math.max(-dt * .8, Math.min(dt * .55, goal - word)); fresh += dt; turn(dt);
    gaze.lid += ((word > .97 && goal && fresh > 2.6 ? 1 : 0) - gaze.lid) * (1 - Math.exp(-dt * (goal ? 7 : 14)));

    const sp = scrollY / SVH * .22, by = sp - lastSpin; lastSpin = sp; if (Math.abs(by) < .3) spin += by;
    const ease = 1 - Math.pow(.015, dt); up += (plan.up - up) * ease; orb += (plan.orb - orb) * ease;

    const time = (now - first) / 1000, air = !want && small && up < .3, aim = 1 - Math.exp(-dt * 16);
    if (want && fresh0) { px = mx; py = my; fresh0 = false; } if (!want) fresh0 = true;
    if (want) { px += (mx - px) * aim; py += (my - py) * aim; }
    if (bed) {
      const X = px * asp, Y = py, k = 1 - Math.exp(-dt * 30), was = hand.on > 0 && want, over = (scrollY - hand.at) / SVH / Math.max(dt, .004); hand.at = scrollY;
      hand.vx += ((was ? (X - hand.x) / dt : 0) - hand.vx) * k; hand.vy += ((was ? (Y - hand.y) / dt : 0) - hand.vy) * k; hand.x = X; hand.y = Y; hand.on = want && !(grab && grab.far > 3) ? 1 : 0;
      hand.gust += (Math.max(-4, Math.min(4, over || 0)) * .9 - hand.gust) * (1 - Math.exp(-dt * 7));
    }
    if (soft && sheet.ease(dt, air ? Math.sin(time * .55) * .75 : px, air ? -.42 + Math.sin(time * .37) * .22 : py, air ? .6 : want * (grab && grab.far > 3 ? 0 : 1), asp, small ? .2 : .27)) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, sheet.w, sheet.h, gl.RGBA, gl.FLOAT, sheet.pos);
    speed += ((1.4 + push) * (1 - up * .8) - speed) * (1 - Math.pow(.1, dt)); T += speed * dt;
    const k = 1 - Math.pow(.08, dt); lx += ((want ? mx : 0) - lx) * k; ly += ((want ? my : 0) - ly) * k; wave[2] += dt;
    const g = Math.min((now - first) / 2600, 1); draw(time, 1 - Math.pow(1 - g, 3), dt);
  };
  let dropped = 0;
  requestAnimationFrame(loop);
  return api;
};
`;

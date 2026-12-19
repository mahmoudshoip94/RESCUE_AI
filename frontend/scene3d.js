// Local WebGL renderer. World coordinates use X for columns, Z for rows, Y for height.
(() => {
  const canvas = document.querySelector("#scene3d");
  const flat = document.querySelector("#grid2d");
  const three = document.querySelector("#view3d");
  const two = document.querySelector("#view2d");
  const reset = document.querySelector("#cameraReset");
  const hint = document.querySelector("#cameraHint");
  const labels = document.querySelector("#sceneLabels");
  let gl, program, buffer, uniforms, attributes;
  let mode = "3d", mission, previous = [], started = 0, frame = 0;
  const initial = { yaw: Math.PI / 4, elevation: 0.72, zoom: 1 };
  let camera = { ...initial }, drag = null, vertices = [];
  const clamp = (n, lo, hi) => Math.max(lo, Math.min(hi, n));
  const sub = (a, b) => a.map((v, i) => v - b[i]);
  const cross = (a, b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
  const norm = a => { const d = Math.hypot(...a) || 1; return a.map(v => v / d); };
  const palette = new Map();
  function color(hex) {
    if (!palette.has(hex)) {
      const n = parseInt(hex.slice(1), 16);
      palette.set(hex, [(n >> 16 & 255)/255, (n >> 8 & 255)/255, (n & 255)/255]);
    }
    return palette.get(hex);
  }
  function vertex(p, n, c) { vertices.push(...p, ...n, ...color(c)); }
  function tri(a, b, c, tint, normal) {
    const n = normal || norm(cross(sub(b, a), sub(c, a)));
    vertex(a, n, tint); vertex(b, n, tint); vertex(c, n, tint);
  }
  function quad(a,b,c,d,tint,n) { tri(a,b,c,tint,n); tri(a,c,d,tint,n); }
  function box(x,y,z,w,h,d,tint) {
    const a=x-w/2, b=x+w/2, l=z-d/2, r=z+d/2, t=y+h;
    quad([a,t,l],[b,t,l],[b,t,r],[a,t,r],tint,[0,1,0]);
    quad([a,y,r],[b,y,r],[b,t,r],[a,t,r],tint,[0,0,1]);
    quad([b,y,l],[a,y,l],[a,t,l],[b,t,l],tint,[0,0,-1]);
    quad([a,y,l],[a,y,r],[a,t,r],[a,t,l],tint,[-1,0,0]);
    quad([b,y,r],[b,y,l],[b,t,l],[b,t,r],tint,[1,0,0]);
  }
  function cone(x,y,z,bottom,top,h,tint,segments=12) {
    for (let i=0;i<segments;i++) {
      const a=i*2*Math.PI/segments, b=(i+1)*2*Math.PI/segments;
      const p=[x+bottom*Math.cos(a),y,z+bottom*Math.sin(a)];
      const q=[x+bottom*Math.cos(b),y,z+bottom*Math.sin(b)];
      const r=[x+top*Math.cos(b),y+h,z+top*Math.sin(b)];
      const s=[x+top*Math.cos(a),y+h,z+top*Math.sin(a)];
      const n=norm([Math.cos((a+b)/2),(bottom-top)/Math.max(h,.001),Math.sin((a+b)/2)]);
      quad(p,q,r,s,tint,n);
      tri([x,y+h,z],s,r,tint,[0,1,0]);
    }
  }
  function disk(x,y,z,r,tint) { cone(x,y,z,r,r,0,tint,20); }
  function sphere(x,y,z,r,tint) {
    const point = (a,b) => [x+r*Math.cos(a)*Math.cos(b),y+r*Math.sin(a),z+r*Math.cos(a)*Math.sin(b)];
    for (let j=0;j<6;j++) for (let i=0;i<12;i++) {
      const a=-Math.PI/2+j*Math.PI/6, b=a+Math.PI/6, u=i*Math.PI/6, v=u+Math.PI/6;
      const n=norm([Math.cos((a+b)/2)*Math.cos((u+v)/2),Math.sin((a+b)/2),Math.cos((a+b)/2)*Math.sin((u+v)/2)]);
      quad(point(a,u),point(a,v),point(b,v),point(b,u),tint,n);
    }
  }
  function shader(type, source) {
    const sh=gl.createShader(type); gl.shaderSource(sh,source); gl.compileShader(sh);
    if (!gl.getShaderParameter(sh,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(sh));
    return sh;
  }
  function init() {
    gl=canvas.getContext("webgl", { antialias:true, alpha:true });
    if (!gl) throw Error("WebGL unavailable");
    const vs=shader(gl.VERTEX_SHADER, `
      attribute vec3 pos; attribute vec3 normal; attribute vec3 tint;
      uniform vec3 center; uniform vec3 right; uniform vec3 up; uniform vec3 eye;
      uniform vec2 extent; uniform float depth;
      varying vec3 shade;
      void main() {
        vec3 p=pos-center;
        gl_Position=vec4(dot(p,right)/extent.x,dot(p,up)/extent.y,-dot(p,eye)/depth,1.0);
        float light=0.48+0.52*max(dot(normalize(normal),normalize(vec3(-0.5,1.0,0.7))),0.0);
        shade=tint*light;
      }`);
    const fs=shader(gl.FRAGMENT_SHADER, `
      precision mediump float; varying vec3 shade;
      void main() { gl_FragColor=vec4(shade,1.0); }`);
    program=gl.createProgram(); gl.attachShader(program,vs); gl.attachShader(program,fs); gl.linkProgram(program);
    if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error("Shader linking failed");
    gl.deleteShader(vs); gl.deleteShader(fs);
    buffer=gl.createBuffer();
    uniforms=Object.fromEntries(["center","right","up","eye","extent","depth"].map(k=>[k,gl.getUniformLocation(program,k)]));
    attributes=["pos","normal","tint"].map(k=>gl.getAttribLocation(program,k));
    gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL);
  }
  function robot(x,z,i,heading) {
    const tint=i ? "#b096ff" : "#59bcff";
    disk(x,.045,z,.39,"#101923");
    cone(x,.06,z,.30,.30,.11,"#26394a");
    box(x,.15,z,.53,.25,.50,tint);
    box(x,.40,z,.39,.18,.34,"#26394a");
    box(x,.57,z,.38,.05,.34,tint);
    // Visor points along the most recent movement.
    const dx=Math.sin(heading)*.19, dz=Math.cos(heading)*.19;
    box(x+dx,.44,z+dz,.22,.085,.07,tint);
    cone(x-.13,.61,z,.025,.025,.12,"#71869c",8);
    sphere(x-.13,.75,z,.05,tint);
    for (const sign of [-1,1]) box(x+sign*.29,.10,z,.10,.22,.45,"#314457");
  }
  function botPosition(bot,i,t) {
    const pos=bot.position, from=previous[i] || pos;
    const k=clamp((t-started)/105,0,1);
    return [from[0]+(pos[0]-from[0])*k, from[1]+(pos[1]-from[1])*k];
  }
  function build(t) {
    vertices=[];
    const [rows,cols]=mission.dimensions;
    const xof=c=>c-(cols-1)/2, zof=r=>r-(rows-1)/2;
    box(0,-.38,0,cols+.24,.32,rows+.24,"#34465b");
    for(let r=0;r<rows;r++) for(let c=0;c<cols;c++)
      box(xof(c),-.055,zof(r),.975,.055,.975,(r+c)%2 ? "#263545" : "#29394a");
    for (const [r,c] of mission.walls) {
      const x=xof(c),z=zof(r);
      box(x,.008,z,.94,.07,.94,"#172333");
      box(x,.08,z,.85,.66,.85,"#64788e");
      box(x,.74,z,.88,.055,.88,"#8294a8");
      box(x,.797,z,.56,.012,.10,"#47596d");
    }
    for (const [r,c] of mission.hazards) {
      const x=xof(c),z=zof(r);
      box(x,.008,z,.90,.035,.90,"#915024");
      cone(x,.05,z,.30,.04,.40,"#ffae48");
      cone(x,.20,z,.20,.16,.055,"#ffe3a0");
    }
    for(const v of mission.victims) {
      const [r,c]=v.position,x=xof(c),z=zof(r);
      const tint=v.status==="Expired" ? "#88909a" : "#4edca7";
      disk(x,.035,z,.37,"#204c42");
      if(v.rescued) { cone(x,.04,z,.22,.22,.05,tint); continue; }
      cone(x,.05,z,.17,.12,.25,tint);
      sphere(x,.40,z,.115,tint);
    }
    const bots=mission.robots || [mission];
    bots.forEach((bot,i)=>{
      const path=bot.path || [];
      for(const [r,c] of path.slice(-18,-1)) disk(xof(c),.025,zof(r),.07,i ? "#b096ff" : "#59bcff");
      const [r,c]=botPosition(bot,i,t), pos=bot.position, from=previous[i] || pos;
      const dr=pos[0]-from[0], dc=pos[1]-from[1];
      robot(xof(c),zof(r),i,Math.atan2(dc,dr));
    });
  }
  function render(t) {
    frame=0;
    if(mode!=="3d" || !mission || !gl || gl.isContextLost()) return;
    const w=canvas.clientWidth, h=canvas.clientHeight;
    if(!w || !h) return;
    const dpr=Math.min(window.devicePixelRatio || 1,2);
    if(canvas.width!==Math.round(w*dpr) || canvas.height!==Math.round(h*dpr)) {
      canvas.width=Math.round(w*dpr); canvas.height=Math.round(h*dpr);
    }
    gl.viewport(0,0,canvas.width,canvas.height);
    gl.clearColor(0,0,0,0); gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.useProgram(program);
    const sy=Math.sin(camera.yaw), cy=Math.cos(camera.yaw);
    const se=Math.sin(camera.elevation), ce=Math.cos(camera.elevation);
    const n=Math.max(...mission.dimensions);
    const half=n*.78/camera.zoom;
    const aspect=w/h;
    const hy=half*Math.max(1,1/aspect), hx=hy*aspect;
    gl.uniform3f(uniforms.center,0,.15,0);
    gl.uniform3f(uniforms.right,cy,0,-sy);
    gl.uniform3f(uniforms.up,-sy*se,ce,-cy*se);
    gl.uniform3f(uniforms.eye,sy*ce,se,cy*ce);
    gl.uniform2f(uniforms.extent,hx,hy); gl.uniform1f(uniforms.depth,n*4);
    build(t);
    const [rows,cols]=mission.dimensions;
    const markers=[];
    const addLabel=(name,r,c,y,kind)=>{
      const x=c-(cols-1)/2, z=r-(rows-1)/2, py=y-.15;
      const sx=(x*cy-z*sy)/hx;
      const up=(-x*sy*se+py*ce-z*cy*se)/hy;
      if(Math.abs(sx)>1 || Math.abs(up)>1) return;
      const el=document.createElement("span");
      el.className=kind; el.textContent=name;
      el.style.left=(sx+1)*50+"%"; el.style.top=(1-up)*50+"%";
      markers.push(el);
    };
    for(const v of mission.victims) {
      if(!v.rescued) addLabel("V"+v.id,...v.position,.64,"victim-label");
    }
    (mission.robots || [mission]).forEach((bot,i)=>{
      addLabel("R"+(i+1),...botPosition(bot,i,t),.88,i ? "robot-label second" : "robot-label");
    });
    labels.replaceChildren(...markers);
    gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(vertices),gl.DYNAMIC_DRAW);
    attributes.forEach((a,i)=>{ gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a,3,gl.FLOAT,false,36,i*12); });
    gl.drawArrays(gl.TRIANGLES,0,vertices.length/9);
    if(t-started<110) schedule();
  }
  function schedule() { if(!frame) frame=requestAnimationFrame(render); }
  function setMode(value) {
    mode=value;
    canvas.hidden=value!=="3d"; flat.hidden=value!=="2d"; labels.hidden=value!=="3d";
    three.setAttribute("aria-pressed",String(value==="3d"));
    two.setAttribute("aria-pressed",String(value==="2d"));
    reset.disabled=value!=="3d"; hint.hidden=value!=="3d";
    if(value==="3d") schedule();
    else if(mission) drawGrid(mission);
  }
  try { init(); } catch(e) { three.disabled=true; three.title="WebGL unavailable"; setMode("2d"); }
  canvas.addEventListener("webglcontextlost",e=>{ e.preventDefault(); three.disabled=true; setMode("2d"); });
  canvas.addEventListener("webglcontextrestored",()=>{
    try { init(); three.disabled=false; setMode("3d"); } catch(e) { setMode("2d"); }
  });
  three.onclick=()=>setMode("3d"); two.onclick=()=>setMode("2d");
  reset.onclick=()=>{ camera={...initial}; schedule(); };
  canvas.addEventListener("pointerdown",e=>{
    drag=[e.clientX,e.clientY]; canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove",e=>{
    if(!drag) return;
    camera.yaw-=(e.clientX-drag[0])*.009;
    camera.elevation=clamp(camera.elevation+(e.clientY-drag[1])*.008,.25,1.48);
    drag=[e.clientX,e.clientY]; schedule();
  });
  for(const event of ["pointerup","pointercancel","lostpointercapture"])
    canvas.addEventListener(event,()=>{drag=null;});
  canvas.addEventListener("wheel",e=>{
    e.preventDefault(); camera.zoom=clamp(camera.zoom*Math.exp(-e.deltaY*.001),.65,2.2); schedule();
  },{passive:false});
  canvas.addEventListener("keydown",e=>{
    const keys=["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","+","-","Home"];
    if(!keys.includes(e.key)) return;
    e.preventDefault();
    if(e.key==="ArrowLeft") camera.yaw-=.15;
    if(e.key==="ArrowRight") camera.yaw+=.15;
    if(e.key==="ArrowUp") camera.elevation=clamp(camera.elevation+.1,.25,1.48);
    if(e.key==="ArrowDown") camera.elevation=clamp(camera.elevation-.1,.25,1.48);
    if(e.key==="+") camera.zoom=clamp(camera.zoom*1.1,.65,2.2);
    if(e.key==="-") camera.zoom=clamp(camera.zoom/1.1,.65,2.2);
    if(e.key==="Home") camera={...initial};
    schedule();
  });
  window.updateScene=m=>{
    const old=mission?.robots || (mission ? [mission] : []);
    previous=old.map(b=>b.position.slice());
    mission=m; started=performance.now(); schedule();
  };
  window.resizeScene=()=>{ if(mode==="3d") schedule(); };
})();

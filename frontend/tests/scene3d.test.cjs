const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(require("node:path").join(__dirname,"../scene3d.js"),"utf8");

function scene(available=true) {
  const draws=[], uniforms={}, queue=new Map();
  let next=0, now=1000, data;
  const gl = {
    VERTEX_SHADER:1, FRAGMENT_SHADER:2, COMPILE_STATUS:3, LINK_STATUS:4,
    DEPTH_TEST:5, LEQUAL:6, COLOR_BUFFER_BIT:8, DEPTH_BUFFER_BIT:16,
    ARRAY_BUFFER:7, DYNAMIC_DRAW:9, FLOAT:10, TRIANGLES:11,
    createShader:()=>({}), shaderSource(){}, compileShader(){}, getShaderParameter:()=>true,
    createProgram:()=>({}), attachShader(){}, linkProgram(){}, getProgramParameter:()=>true,
    deleteShader(){}, createBuffer:()=>({}), getUniformLocation:(_,k)=>k,
    getAttribLocation:(_,k)=>["pos","normal","tint"].indexOf(k), enable(){}, depthFunc(){},
    isContextLost:()=>false, viewport(){}, clearColor(){}, clear(){}, useProgram(){},
    uniform3f:(k,...v)=>uniforms[k]=v, uniform2f:(k,...v)=>uniforms[k]=v,
    uniform1f:(k,v)=>uniforms[k]=v, bindBuffer(){},
    bufferData:(_,v)=>{data=v;}, enableVertexAttribArray(){}, vertexAttribPointer(){},
    drawArrays:(_,start,count)=>draws.push({start,count,data})
  };
  class Element {
    constructor(){this.events={};this.style={};this.attrs={};this.hidden=false;this.clientWidth=600;this.clientHeight=450;}
    addEventListener(k,f){this.events[k]=f;}
    setAttribute(k,v){this.attrs[k]=v;}
    setPointerCapture(){}
    replaceChildren(...children){this.children=children;}
    fire(k,e={}){this.events[k]?.(e);}
    click(){this.onclick?.();}
    getContext(){return available ? gl : null;}
  }
  const els=Object.fromEntries(["scene3d","grid2d","view3d","view2d","cameraReset","cameraHint","sceneLabels"].map(k=>[k,new Element()]));
  const document={querySelector:s=>els[s.slice(1)],createElement:()=>new Element()};
  const window={devicePixelRatio:1};
  let flatDraws=0;
  vm.runInNewContext(source,{document,window,performance:{now:()=>now},
    requestAnimationFrame:f=>{queue.set(++next,f);return next;},
    drawGrid:()=>flatDraws++});
  function flush(ms=16) {
    now+=ms;
    const callbacks=[...queue.values()]; queue.clear(); callbacks.forEach(f=>f(now));
  }
  return {els,window,draws,uniforms,flush,flatDraws:()=>flatDraws};
}
function mission() {
  return {dimensions:[5,5],walls:[[1,1]],hazards:[[2,2]],dynamic_entities:{wall:[1,1]},
    victims:[{id:1,position:[3,3],status:"Waiting",rescued:false}],
    robots:[{position:[0,0],path:[[0,0]]},{position:[4,4],path:[[4,4]]}]};
}
test("renders finite geometry and labels, animates new positions",()=>{
  const s=scene(), m=mission();
  s.window.updateScene(m); s.flush();
  const draw=s.draws.at(-1);
  assert.ok(draw.count>1000 && draw.count*9===draw.data.length);
  assert.ok(draw.data.every(Number.isFinite));
  assert.equal(s.els.sceneLabels.children.length,3);
  const next=structuredClone(m); next.robots[0].position=[0,1]; next.robots[0].path.push([0,1]);
  s.window.updateScene(next); s.flush(50); const mid=s.draws.at(-1).data;
  s.flush(100); const end=s.draws.at(-1).data;
  assert.notDeepEqual(mid,end);
  assert.deepEqual(m.robots[0].position,[0,0]);
});
test("camera controls, view switching and context loss",()=>{
  const s=scene(), e=s.els; s.window.updateScene(mission()); s.flush();
  const right=s.uniforms.right.slice();
  e.scene3d.fire("keydown",{key:"ArrowRight",preventDefault(){}}); s.flush();
  assert.notDeepEqual(s.uniforms.right,right);
  e.cameraReset.click(); s.flush(); assert.deepEqual(s.uniforms.right,right);
  e.scene3d.fire("wheel",{deltaY:-200,preventDefault(){}}); s.flush();
  e.view2d.click(); assert.equal(e.scene3d.hidden,true); assert.equal(e.grid2d.hidden,false);
  assert.ok(s.flatDraws()>0);
  e.view3d.click(); s.flush(); assert.equal(e.scene3d.hidden,false);
  e.scene3d.fire("webglcontextlost",{preventDefault(){}});
  assert.equal(e.view3d.disabled,true); assert.equal(e.grid2d.hidden,false);
});
test("falls back when WebGL is unavailable",()=>{
  const s=scene(false);
  assert.equal(s.els.view3d.disabled,true);
  assert.equal(s.els.grid2d.hidden,false);
  s.window.updateScene(mission()); s.els.view2d.click();
  assert.ok(s.flatDraws()>0);
});

import { translate } from "./locale.js";
// Orthographic view of a smooth union of two moving liquid volumes.
// Solve for the visible depth directly, then use its gradient for the studio reflections.
const fragment = `
precision highp float;
uniform vec2 size;
uniform float time;
uniform vec2 cursor;
float sq(float x) {return x*x;}
float merge(float a,float b,float k) {
  return max(a,b)+.25*sq(max(k-abs(a-b),0.))/k;
}
float depth2(vec2 p) {
  float t=time*.68;
  float gap=.105*sin(t);
  vec2 a=p-vec2(-.238-gap*.47,-.238-.055*sin(t+.6));
  vec2 b=p-vec2(.387+gap*.72,.382+.078*sin(t));
  a+=.027*sin(a.yx*5.+t)+.009*sin(a.xy*10.-t*2.);
  b+=.015*sin(b.yx*7.-t);
  float h=merge(.32-dot(a,a),.132-dot(b,b),.188);
  for(int i=0;i<7;i++){
    float f=float(i);
    vec2 q=p-vec2(.08+.57*cos(f*2.47),.025+.55*sin(f*2.47))
      -.038*vec2(cos(t+f),sin(t*1.4+f));
    h=max(h,sq(.008+.014*abs(sin(3.85*f+2.)))-dot(q,q));
  }
  return h;
}
float panel(vec3 ray, vec3 dir, float w,float h,float roll){
  vec3 z=normalize(dir),x=normalize(cross(z,vec3(0,1,0)));
  vec3 y=cross(x,z);
  vec2 uv=vec2(dot(x,ray),dot(y,ray))/max(.001,dot(z,ray));
  uv=mat2(cos(roll),sin(roll),-sin(roll),cos(roll))*uv;
  vec2 d=abs(uv)/vec2(w,h);
  return 1.-smoothstep(.79,1.05,pow(pow(d.x,4.)+pow(d.y,4.),.25));
}
vec3 studio(vec3 r){
  vec3 cool=vec3(.78,.87,1.);
  vec3 warm=vec3(1.,.91,.80);
  float soft=pow(max(0.,dot(r,normalize(vec3(-.6,.95,.3)))),9.);
  vec3 c=.28*soft*cool;
  c+=panel(r,vec3(-.85,1.,.23),.14,.81,-.62)*1.45;
  c+=panel(r,vec3(-1.,.58,-.4),.055,.72,-.4)*cool;
  c+=panel(r,vec3(.96,.42,-.48),.065,.67,.4)*warm*1.3;
  c+=panel(r,vec3(.73,.65,-.78),.03,.65,.35)*1.6;
  c+=panel(r,vec3(.48,-.9,-.88),1.2,.095,.48)*cool*1.2;
  c+=panel(r,vec3(-.3,-.92,-.82),.36,.035,-.5)*warm;
  return c;
}
void main(){
  vec2 p=(2.*gl_FragCoord.xy-size)/min(size.x,size.y);
  float h=depth2(p);
  if(h<=0.) {gl_FragColor=vec4(0); return;}
  vec2 e=vec2(.001,0.);
  vec2 slope=vec2(depth2(p-e)-depth2(p+e),depth2(p-e.yx)-depth2(p+e.yx))/.004;
  vec3 n=normalize(vec3(slope,sqrt(h)));
  vec3 view=normalize(vec3(cursor*.12,-1.));
  vec3 r=reflect(view,n);
  float grazing=1.-n.z;
  vec3 ripple = .085*sin(19.*n.yzx+6.*n.xyz+time*.7)+.03*sin(39.*n.zxy-time);
  r=normalize(r+ripple*smoothstep(.22,.9,grazing));
  vec3 c=studio(r)*(.78+grazing);
  // Secondary reflections seen through the curved back wall.
  vec3 inner=refract(view,n,.75);
  vec3 back=normalize(vec3(n.xy+2.35*inner.xy*n.z,-n.z));
  vec3 through=reflect(inner,back);
  c+=vec3(.74,.87,1.)*.20*exp(-1400.*sq(n.z-.215-.035*r.x));
  c+=studio(through)*(.06+pow(grazing,2.)*2.1);
  c+=studio(vec3(-r.xy,r.z))*.76*smoothstep(.45,.8,grazing);
  c+=vec3(.36,.4,.45)*pow(grazing,5.)+.013+.024*sq(n.x-n.y);
  gl_FragColor=vec4(pow(c,vec3(.82)),1.);
}`;

function createRenderer(canvas) {
  const gl = canvas.getContext('webgl', {alpha:true, antialias:false, depth:false});
  if (!gl) return;
  const program = gl.createProgram();
  for (const [type,source] of [
    [gl.VERTEX_SHADER, 'attribute vec2 p; void main(){gl_Position=vec4(p,0.,1.); }'],
    [gl.FRAGMENT_SHADER, fragment]
  ]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader,source);
    gl.compileShader(shader);
    gl.attachShader(program,shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) return;
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);
  const pos = gl.getAttribLocation(program,'p');
  gl.enableVertexAttribArray(pos);
  gl.vertexAttribPointer(pos,2,gl.FLOAT,false,0,0);
  const size = gl.getUniformLocation(program,'size');
  const time = gl.getUniformLocation(program,'time');
  const cursor = gl.getUniformLocation(program,'cursor');
  return elapsed => {
    gl.viewport(0,0,canvas.width,canvas.height);
    gl.uniform2f(size,canvas.width,canvas.height);
    gl.uniform1f(time,elapsed);
    gl.uniform2f(cursor,light.x,light.y);
    gl.drawArrays(gl.TRIANGLES,0,3);
  };
}

const canvas = document.querySelector('.liquid canvas');
const toggle = document.querySelector('.liquid button');
const motion = matchMedia('(prefers-reduced-motion: reduce)');
const light = {x:0, y:0};
const target = {x:0, y:0};
let render, frame, last, elapsed = 0, visible = false, paused = motion.matches;
function tick(now) {
  if (now-last >= 30) {
    elapsed += Math.min(now-last,80)/1000;
    light.x += (target.x-light.x)*.13;
    light.y += (target.y-light.y)*.13;
    last = now;
    render(elapsed);
  }
  frame = requestAnimationFrame(tick);
}
function update() {
  cancelAnimationFrame(frame);
  toggle.classList.toggle('paused',paused);
  toggle.setAttribute('aria-label',paused ? translate("Включить анимацию") : translate("Приостановить анимацию"));
  if (!visible || paused || document.hidden) return;
  last = performance.now();
  frame = requestAnimationFrame(tick);
}
function resize() {
  const scale = Math.min(devicePixelRatio, 1.6, 1152/Math.max(canvas.clientWidth,canvas.clientHeight));
  canvas.width = Math.round(canvas.clientWidth*scale);
  canvas.height = Math.round(canvas.clientHeight*scale);
  render(elapsed);
}
function init() {
  render = createRenderer(canvas);
  if (!render) { canvas.hidden = true; return; }
  canvas.parentElement.style.backgroundImage='none';
  toggle.hidden = false;
  const hero = canvas.closest('.workbench');
  hero.addEventListener('pointermove',event=>{
    if (paused || event.pointerType !== 'mouse') return;
    const box = hero.getBoundingClientRect();
    target.x = 2*(event.clientX-box.left)/box.width-1;
    target.y = 1-2*(event.clientY-box.top)/box.height;
  });
  hero.addEventListener('pointerleave',()=>{target.x=target.y=0;});
  resize();
  new ResizeObserver(resize).observe(canvas);
  new IntersectionObserver(([entry])=>{visible=entry.isIntersecting; update();}).observe(canvas);
  document.addEventListener('visibilitychange',update);
  toggle.addEventListener('click',()=>{paused=!paused; update();});
  motion.addEventListener('change',()=>{paused=motion.matches; update();});
  canvas.addEventListener('webglcontextlost',e=>{
    e.preventDefault();
    cancelAnimationFrame(frame);
    canvas.style.visibility='hidden';
    canvas.parentElement.style.backgroundImage='';
    toggle.hidden=true;
  });
  canvas.addEventListener('webglcontextrestored',()=>{
    render=createRenderer(canvas);
    if (!render) return;
    canvas.style.visibility='visible';
    canvas.parentElement.style.backgroundImage='none';
    toggle.hidden=false;
    resize();
    update();
  });
}
init();

const data = JSON.parse(document.getElementById("story-data").textContent);
const story = document.querySelector(".story");
const stage = story.querySelector(".story-stage");
const chapters = [...story.querySelectorAll(".chapters section")];
const links = [...stage.querySelectorAll("nav a")];
const svg = stage.querySelector("svg");
const energy = svg.querySelector("#energy");
const convergence = svg.querySelector("#convergence");
const curve = energy.querySelector(".curve");
const trial = energy.querySelector(".trial");
const motion = matchMedia("(prefers-reduced-motion: reduce)");
const hero = document.querySelector(".workbench");
const volume = hero.querySelector(".liquid-volume");
const lang = document.documentElement.lang;
const decimal = digits => new Intl.NumberFormat(lang, {minimumFractionDigits:digits, maximumFractionDigits:digits});
const coeff = decimal(4);
const error = decimal(2);
const clamp = x => Math.min(1, Math.max(0,x));
const X = x => 65 + 552*x;
const Y = (y,max=1200) => 322 - 272*y/max;
const model = (a,b,x) => data.rt*x*(1-x)*((1-x)*a+x*b);
const line = points => points.map(([x,y],i) => (i ? "L" : "M")+x.toFixed(2)+" "+y.toFixed(2)).join("");
const gridX = Array.from({length:121}, (_,i) => i/120);
const fit = (a,b,max) => line(gridX.map(x => [X(x), Y(model(a,b,x),max)]));

function draw(parent,tag,attributes,label="") {
  const el = document.createElementNS(svg.namespaceURI,tag);
  for (const [key,value] of Object.entries(attributes)) el.setAttribute(key,value);
  el.textContent = label;
  parent.append(el);
  return el;
}
function axes(group,title,xTitle,yStep,xTicks) {
  const grid = group.querySelector(".axes");
  grid.replaceChildren();
  draw(grid,"text",{x:65,y:22},title);
  draw(grid,"text",{x:617,y:375,"text-anchor":"end"},xTitle);
  for (let i=0;i<=4;i++) {
    const y = Y(300*i);
    draw(grid,"line",{x1:65,x2:617,y1:y,y2:y});
    draw(grid,"text",{x:52,y:y+5,"text-anchor":"end"},i*yStep);
  }
  for (const [x,label] of xTicks) {
    draw(grid,"line",{x1:x,x2:x,y1:50,y2:322});
    draw(grid,"text",{x,y:347,"text-anchor":"middle"},label);
  }
}
const dots = data.points.map(([x,y])=>draw(energy.querySelector(".observations"),"circle",{cx:X(x),cy:Y(y),r:5.5}));
const samples = [...story.querySelectorAll("[data-x1]")];
samples.forEach((cell,i)=>cell.textContent=coeff.format(1-data.points[i][0]));

const sliders = [...story.querySelectorAll(".story-lab input")];
let frame, current = -1, ceiling;
function refresh() {
  const [a,b] = sliders.map(s=>{
    const value = s.valueAsNumber;
    s.previousElementSibling.value = coeff.format(value);
    return value;
  });
  const max = current===2 && gridX.some(x=>model(a,b,x)>1200) ? 1800 : 1200;
  if (ceiling!==max) {
    ceiling=max;
    axes(energy,svg.dataset.energy,"x₂",max/4,[0,.2,.4,.6,.8,1].map(x=>[X(x),x.toLocaleString(lang)]));
    curve.setAttribute("d",fit(data.a12,data.a21,max));
    dots.forEach((dot,i)=>dot.setAttribute("cy",Y(data.points[i][1],max)));
  }
  trial.setAttribute("d",fit(a,b,max));
  const rmse = Math.hypot(...data.points.map(([x,y])=>model(a,b,x)-y))/Math.sqrt(data.points.length);
  document.getElementById("story-rmse").value = error.format(rmse);
}
sliders.forEach(s=>s.addEventListener("input",refresh));
story.querySelector(".story-lab button").onclick = ()=>{
  sliders[0].value=data.a12;
  sliders[1].value=data.a21;
  refresh();
};

// Keep iteration zero and use logarithmic spacing for subsequent samples.
const iterX = n => X(Math.log10(n+1)/4.35);
axes(convergence,svg.dataset.error,svg.dataset.steps,110,[0,1,10,100,1000,10000].map(n=>[iterX(n),n]));
const methods = [...story.querySelectorAll("[data-method]")];
const paths = methods.map((button,i)=>{
  const key = button.dataset.method;
  const history = data.methods[key];
  button.lastElementChild.textContent=history.at(-1)[0].toLocaleString(lang);
  button.style.setProperty("--method","var(--m-"+key+")");
  const path = draw(convergence,"path",{d:line(history.map(([n,y])=>[iterX(n),Y(y,440)])),pathLength:1});
  path.style.color="var(--m-"+key+")";
  button.onclick=()=>{
    const selected = button.getAttribute("aria-pressed")!=="true";
    methods.forEach((item,j)=>{
      item.setAttribute("aria-pressed",String(selected && i===j));
      paths[j].style.opacity=selected && i!==j ? .12 : 1;
    });
    if (selected) convergence.append(path);
    const result=document.getElementById("method-result");
    document.getElementById("method-hint").hidden=selected;
    result.hidden=!selected;
    result.querySelector("output").value=decimal(6).format(history.at(-1)[1]);
  };
  return path;
});

const reduced = ()=>motion.matches || hero.querySelector("button").classList.contains("paused");
function activate(index) {
  if (index===current) return;
  current=index;
  story.dataset.step=index;
  links.forEach((link,i)=>i===index ? link.setAttribute("aria-current","step") : link.removeAttribute("aria-current"));
  energy.toggleAttribute("hidden",index===3);
  convergence.toggleAttribute("hidden",index!==3);
  svg.setAttribute("aria-label",index===3 ? svg.dataset.error+" / "+svg.dataset.steps : svg.dataset.energy+" / x₂");
  trial.toggleAttribute("hidden",index!==2);
  curve.toggleAttribute("hidden",index===0);
  refresh();
  if (!reduced()) {
    const lines = index===1 ? [curve] : index===3 ? paths : [];
    lines.forEach((path,i)=>path.animate(
      [{strokeDasharray:"0 1"},{strokeDasharray:"1 1"}],
      {duration:750,delay:i*70,easing:"ease-out",fill:"backwards"}
    ));
    if (index===2) trial.animate([{opacity:0},{opacity:1}],{duration:350});
  }
}
function progress() {
  frame=0;
  const top = parseFloat(getComputedStyle(stage).top);
  const compact = stage.offsetHeight < innerHeight-top-2;
  const start = top + (compact ? stage.offsetHeight : 0);
  const height = innerHeight-start;
  const positions = chapters.map(el=>el.getBoundingClientRect().top);
  const index = Math.max(0,positions.findLastIndex(y=>y<=start+height*.5));
  const animated = !reduced();
  activate(index);

  const entrance = animated && !compact ? clamp((1+(top-positions[0])/hero.offsetHeight)*1.4) : 1;
  if (!compact && entrance>0 && entrance<1) {
    const box=volume.parentElement.getBoundingClientRect();
    const point=dots[0].getBoundingClientRect();
    const x=point.left+point.width/2-box.left-box.width/2;
    const y=point.top+point.height/2-box.top-box.height/2;
    const t=entrance*entrance*(3-2*entrance);
    // Arc through the gutter between the chapter and the plot, clear of the links.
    const arc=Math.sin(Math.PI*t)**2;
    const bend=box.width*.39*arc;
    const scale=Math.max(.016,(1-t)**2*(1-.25*arc));
    volume.style.transform="translate("+(x*t-bend)+"px,"+y*t+"px) scale("+scale+")";
    volume.style.opacity=clamp((1-entrance)*8);
  } else {
    volume.style.transform="";
    volume.style.opacity=animated && !compact && entrance>=1 ? 0 : 1;
  }
  const phase=animated && !compact ? clamp((start-positions[0])/height+.48) : 1;
  if (phase!==lastPhase) {
    lastPhase=phase;
    const matrix=svg.getScreenCTM().inverse();
    const origins=samples.map(cell=>{
      const row=cell.parentElement.getBoundingClientRect();
      return new DOMPoint(row.right+10,row.top+row.height/2).matrixTransform(matrix);
    });
    dots.forEach((dot,i)=>{
      const t=i===0 ? clamp((entrance-.88)*9) : clamp((phase-i*.018)*6);
      const origin=origins[i%origins.length];
      const dx=(origin.x-X(data.points[i][0]))*(1-t);
      const dy=(origin.y-Y(data.points[i][1]))*(1-t);
      dot.style.opacity=t;
      if (i!==0) dot.setAttribute("transform","translate("+dx+" "+dy+")");
      if (samples[i]) samples[i].parentElement.style.opacity=clamp(t+.15);
    });
  }
}
function schedule() {
  if (!frame) frame=requestAnimationFrame(progress);
}
let lastPhase;
stage.hidden=false;
window.addEventListener("scroll",schedule,{passive:true});
window.addEventListener("resize",schedule);
motion.addEventListener("change",schedule);
hero.querySelector("button").addEventListener("click",schedule);
new ResizeObserver(schedule).observe(story);
progress();

import { translate } from "./locale.js";
const bar = document.querySelector('.topbar');
const menu = bar.querySelector('.nav-toggle');
const profile = bar.querySelector('.profile');
const search = bar.querySelector('.search-open');
const palette = document.querySelector('#palette');
const input = palette.querySelector('input');
const matches = palette.querySelector('#matches');
const status = palette.querySelector('[role=status]');
const icons = palette.querySelector('template').content.children;
const artwork = ['curve','library','mixture','data','history','formula','plus','profile','pressure','sun'];

function expand(open) {
  bar.classList.toggle('nav-expanded',open);
  menu.setAttribute('aria-expanded',String(open));
}
function dismiss() {
  expand(false);
  if (profile) profile.open = false;
}
menu.hidden = search.hidden = false;
menu.onclick = () => {
  const open = !bar.classList.contains('nav-expanded');
  dismiss();
  expand(open);
  if (open) bar.querySelector('.nav a').focus();
};
profile?.addEventListener('toggle',()=>{ if (profile.open) expand(false); });
for (const event of ['click','focusin']) {
  document.addEventListener(event,e=>{
    if (!bar.contains(e.target)) dismiss();
    else if (!profile?.contains(e.target) && profile) profile.open = false;
  });
}
matchMedia('(max-width:1023px)').addEventListener('change',dismiss);
if (/Mac|iPhone|iPad/.test(navigator.platform)) search.querySelector('kbd').textContent = '⌘ K';
document.addEventListener('keydown',e=>{
  if ((e.ctrlKey || e.metaKey) && e.code==='KeyK' && !e.altKey) {
    e.preventDefault();
    if (!palette.open) search.click();
    else input.focus();
  }
  if (e.key==='Escape' && !palette.open) {
    if (profile?.open) profile.querySelector('summary').focus();
    if (bar.classList.contains('nav-expanded')) menu.focus();
    dismiss();
  }
});

let items = [], filtered = [], active = -1, request;
// Keep paths only in this tab. Resolve labels against the current user's index.
function recentPaths() {
  try { return JSON.parse(sessionStorage.getItem('recentPaths') || '[]'); }
  catch { return []; }
}
function remember() {
  const url = new URL(location.href);
  const params = new URLSearchParams();
  for (const key of ['section','system','substance','new']) {
    if (url.searchParams.has(key)) params.set(key,url.searchParams.get(key));
  }
  const path = url.pathname + (params.size ? '?' + params : '');
  try {
    const paths = recentPaths().filter(entry => entry !== path);
    sessionStorage.setItem('recentPaths',JSON.stringify([path,...paths].slice(0,12)));
  } catch { /* Storage may be disabled. */ }
}
remember();

function normalize(text) {
  return text.toLowerCase().replaceAll('ё','е').replaceAll(',','.');
}
function select(i, scroll=true) {
  if (!filtered.length) return;
  matches.querySelector('[aria-selected=true]')?.setAttribute('aria-selected','false');
  active = (i+filtered.length)%filtered.length;
  const option = document.getElementById('match-'+active);
  option.setAttribute('aria-selected','true');
  input.setAttribute('aria-activedescendant',option.id);
  if (scroll) option.scrollIntoView({block:'nearest'});
}
function render() {
  const terms = normalize(input.value).split(/[+\s]+/).filter(Boolean);
  filtered = items.filter(item=>terms.every(word=>item.key.includes(word)));
  if (!terms.length) {
    const recent = recentPaths().slice(1).map(path => items.find(item => item.url === path))
      .filter(Boolean).slice(0,3);
    filtered = [...recent.map(item => ({...item,group:translate("Недавно открытые")})),
      ...filtered.filter(item => !recent.includes(item))];
  }
  matches.replaceChildren();
  matches.scrollTop = 0;
  input.removeAttribute('aria-activedescendant');
  let group;
  filtered.forEach((item,i)=>{
    if (item.group!==group) {
      group = item.group;
      const label = document.createElement('h3');
      label.textContent = group;
      matches.append(label);
    }
    const row = document.createElement('div');
    row.id = 'match-'+i;
    row.setAttribute('role','option');
    row.setAttribute('aria-selected','false');
    row.append(icons[artwork.indexOf(item.icon)].cloneNode(true),document.createTextNode(item.title));
    row.onpointermove = e=>{ if (e.pointerType==='mouse' && active!==i) select(i,false); };
    row.onclick = ()=>activate(item);
    matches.append(row);
  });
  status.textContent = filtered.length ? `${translate("Найдено ·")} `+filtered.length : translate("Ничего не найдено");
  if (!filtered.length) matches.textContent = translate("Попробуйте другое название или часть слова.");
  select(0,false);
}
function activate(item) {
  if (!item) return;
  palette.close();
  if (item.url) location.assign(item.url);
  else bar.querySelector('[data-theme-toggle]').click();
}
search.onclick = async()=>{
  dismiss();
  input.value = '';
  palette.showModal();
  input.focus();
  status.textContent = translate("Загрузка…");
  request = new AbortController();
  try {
    const response = await fetch(palette.dataset.index,{signal:request.signal});
    if (!response.ok) throw new Error();
    const data = await response.json();
    items = [...data.items,{group:translate("Действия"),icon:'sun',title:translate("Сменить тему"),keywords:translate("светлая тёмная")}];
    for (const item of items) item.key = normalize(item.title+' '+item.keywords);
    render();
  } catch (error) {
    if (error.name!=='AbortError') status.textContent = translate("Не удалось загрузить поиск");
  }
};
input.addEventListener('input',()=>{ if (items.length) render(); });
input.addEventListener('keydown',e=>{
  if (e.isComposing) return;
  if (e.key==='Enter') activate(filtered[active]);
  if (['ArrowDown','ArrowUp'].includes(e.key)) {
    e.preventDefault();
    select(active+(e.key==='ArrowDown'?1:-1));
  }
});
palette.querySelector('button').onclick = ()=>palette.close();
palette.addEventListener('click',e=>{ if (e.target===palette) palette.close(); });
palette.addEventListener('close',()=>{
  request?.abort();
  matches.replaceChildren();
  items = filtered = [];
  input.removeAttribute('aria-activedescendant');
});
window.addEventListener('pagehide',()=>{ palette.close(); dismiss(); });

const $ = selector => document.querySelector(selector);
const menu = $('#burger');
function toggleMenu(show) {
  menu.setAttribute('aria-expanded', String(show));
  $('#nav').classList.toggle('open', show);
}
menu.onclick = () => toggleMenu(menu.getAttribute('aria-expanded') !== 'true');
document.addEventListener('click', e => {
  if (!menu.contains(e.target)) toggleMenu(false);
});
document.querySelectorAll('a[aria-haspopup="dialog"]').forEach(link => {
  const dialog = document.getElementById(link.getAttribute('aria-controls'));
  if (!dialog?.showModal) return;
  const movie = dialog.querySelector('video');
  link.onclick = e => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    dialog.showModal();
    if (movie) {
      movie.currentTime = 0;
      movie.play().catch(() => {});
    }
  };
  dialog.querySelector('.close').onclick = () => dialog.close();
  dialog.onclick = e => {
    if (e.target !== dialog) return;
    const b = dialog.getBoundingClientRect();
    if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) dialog.close();
  };
  if (movie) dialog.onclose = () => movie.pause();
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && menu.getAttribute('aria-expanded') === 'true') {
    toggleMenu(false);
    menu.focus();
  }
});
const client = $('#client');
function guide() {
  document.querySelectorAll('.guide').forEach((el,i) => el.hidden = i !== client.selectedIndex);
  document.querySelectorAll('.lang a').forEach(a => {
    const target = new URL(a.href);
    target.searchParams.set('client',client.value);
    a.href = target;
  });
}
const choice = new URLSearchParams(location.search).get('client');
if (/^[0-4]$/.test(choice)) client.value = choice;
client.onchange = guide;
document.querySelectorAll('[data-pick]').forEach(a => {
  a.onclick = () => {
    client.value = a.dataset.pick;
    guide();
  };
});
document.querySelectorAll('.lang a').forEach(a => {
  a.onclick = () => { a.hash = location.hash; };
});
guide();

const motion = $('.motion');
const art = $('.visual img');
const animatedURL = art.src;
const stillURL = new URL('stack-still.svg',animatedURL).href;
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let paused = false;
function updateMotion(){
  motion.hidden = reduced.matches;
  const src = paused || reduced.matches ? stillURL : animatedURL;
  if (art.src !== src) art.src = src;
  motion.setAttribute('aria-label', paused ? motion.dataset.play : motion.dataset.pause);
  motion.querySelector('path').setAttribute('d', paused ? 'M6 3L21 12L6 21Z' : 'M6 4h4v16H6zm8 0h4v16h-4z');
}
motion.addEventListener('click',()=>{paused = !paused;updateMotion()});
reduced.addEventListener('change',updateMotion);
updateMotion();

const modeButtons = document.querySelectorAll('[data-mode]');
modeButtons.forEach(button => button.addEventListener('click',()=>{
  const mode = button.dataset.mode;
  $('.lab').dataset.view = mode;
  modeButtons.forEach(el=>el.setAttribute('aria-pressed',String(el === button)));
  document.querySelectorAll('[data-result]').forEach(el=>el.hidden = el.dataset.result !== mode);
}));

function showDisconnectHelp(){
  if(location.hash==='#disconnect') $('#disconnect').open=true;
}
window.addEventListener('hashchange',showDisconnectHelp);
$('.trust a[href="#disconnect"]').addEventListener('click',()=>{ $('#disconnect').open=true; });
showDisconnectHelp();

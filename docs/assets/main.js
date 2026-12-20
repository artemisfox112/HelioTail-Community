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
const dialog = $('dialog');
const movie = $('video');
document.querySelectorAll('[data-video]').forEach(button => {
  button.onclick = () => {
    dialog.showModal();
    movie.currentTime = 0;
    movie.play().catch(() => {});
  };
});
$('#close').onclick = () => dialog.close();
dialog.onclick = e => {
  if (e.target === dialog) {
    const b = dialog.getBoundingClientRect();
    if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) dialog.close();
  }
};
dialog.oncancel = dialog.onclose = () => movie.pause();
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

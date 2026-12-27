const form=document.querySelector('.filters');
const profile=document.querySelector('#profile');
const query=document.querySelector('#query');
const groups=Array.from(document.querySelectorAll('tbody'));
const initial=new URLSearchParams(location.search);
if(Array.from(profile.options).some(option=>option.value===initial.get('profile'))) profile.value=initial.get('profile');
if(initial.has('q')) query.value=initial.get('q');
function normalize(text){
  return text.toLowerCase().replace(/ё/g,'е').replace(/[\s_\u2010-\u2015\u2212-]+/g,' ').trim();
}
function filterTools(){
  const terms=normalize(query.value).split(' ');
  let count=0;
  for(const group of groups){
    const previous=count;
    for(const row of group.querySelectorAll('[data-profiles]')){
      const allowed=profile.value==='all'||row.dataset.profiles.split(' ').includes(profile.value);
      const text=normalize(row.cells[0].textContent+' '+row.cells[1].textContent);
      row.hidden=!allowed||!terms.every(term=>text.includes(term));
      if(!row.hidden) count++;
    }
    group.hidden=previous===count;
  }
  form.querySelector('output b').textContent=count;
  document.querySelector('#empty').hidden=count>0;
  document.querySelector('table').hidden=count===0;
  if(location.protocol.startsWith('http')){
    const url=new URL(location.href);
    if(profile.value==='all') url.searchParams.delete('profile');
    else url.searchParams.set('profile',profile.value);
    if(url.href!==location.href) history.replaceState(null,'',url);
  }
  for(const link of document.querySelectorAll('.lang a')){
    link.search=profile.value==='all'?'':'?profile='+profile.value;
  }
}
form.hidden=false;
form.addEventListener('submit',event=>event.preventDefault());
form.addEventListener('input',filterTools);
form.addEventListener('reset',()=>requestAnimationFrame(filterTools));
window.addEventListener('pageshow',filterTools);
filterTools();

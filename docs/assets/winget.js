(() => {
  const box = document.querySelector('.wg[data-state="indexed"]');
  if (!box) return;
  const code = box.querySelector('code');
  const message = box.querySelector('.wg-msg');
  const ru = document.documentElement.lang.startsWith('ru');
  let timer;
  box.querySelector('button').addEventListener('click', async () => {
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(code.textContent);
      message.textContent = ru ? 'Команда скопирована' : 'Command copied';
      timer = setTimeout(() => { message.textContent = ''; }, 2500);
    } catch {
      const selection = window.getSelection();
      selection.selectAllChildren(code);
      message.textContent = ru ? 'Скопируйте выделенную команду вручную' : 'Copy the selected command manually';
      timer = setTimeout(() => { message.textContent = ''; }, 4500);
    }
  });
})();

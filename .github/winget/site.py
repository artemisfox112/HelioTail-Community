from pathlib import Path
import sys
root=Path(__file__).resolve().parent
repo=Path.cwd()
cmd='winget install --id ArtemisFox.HelioTail --exact --source winget'
for ru in [False,True]:
    question=['How do I install HelioTail with WinGet?','Как установить HelioTail через WinGet?'][ru]
    body=['Run this command in Windows Terminal. WinGet may offer an earlier beta while Microsoft reviews an update.', 'Выполните команду в Терминале Windows. Пока Microsoft проверяет обновление, в WinGet может быть доступна предыдущая бета-версия.'][ru]
    for web in [True,False]:
        rel=(['docs/index.html','docs/ru/index.html'] if web else ['README.md','README.ru.md'])[ru]
        p=repo/rel
        s=p.read_text('utf8')
        if cmd in s:continue
        if web:
            title=['Available via WinGet','Доступно в WinGet'][ru]
            copy=['Copy command','Скопировать команду'][ru]
            assert s.count('data-state="accepted"')==1
            s=s.replace('data-state="accepted"', 'data-state="indexed"')
            start=s.index('<span>',s.index('data-state="indexed"'))
            end=s.index('</span>',start)
            s=s[:start]+f'<span><strong>{title}</strong>'+s[end:]
            pos=s.index('</div>',start)
            line=f'''<div class="wg-line"><code>{cmd}</code><button type="button" aria-label="{copy}" title="{copy}"><svg width="19" height="19" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><rect x="7" y="7" width="10" height="11" rx="2"/><path d="M4 13H3a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v1"/></svg></button></div>
<span role="status" class="wg-msg"></span>
'''
            s=s[:pos]+line+s[pos:]
            pos=s.index('<details>',s.index('id="faq"'))
            block=f'<details id="winget"><summary>{question}</summary><p>{body}</p><p><code style="display:block;white-space:pre-wrap;overflow-wrap:anywhere;user-select:all">{cmd}</code></p></details>\n'
        else:
            pos=s.index('1. ',s.index(['## Install on Windows x64','## Установка на Windows x64'][ru]))
            block=f'**WinGet** · {body}\n\n```powershell\n{cmd}\n```\n\n'+['**Manual MSI installation**','**Установка вручную через MSI**'][ru]+'\n\n'
        dest=repo/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes((s[:pos]+block+s[pos:]).encode())

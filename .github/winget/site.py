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
            pos=s.index('<details>',s.index('id="faq"'))
            block=f'<details id="winget"><summary>{question}</summary><p>{body}</p><p><code style="display:block;white-space:pre-wrap;overflow-wrap:anywhere;user-select:all">{cmd}</code></p></details>\n'
        else:
            pos=s.index('1. ',s.index(['## Install on Windows x64','## Установка на Windows x64'][ru]))
            block=f'**WinGet** · {body}\n\n```powershell\n{cmd}\n```\n\n'+['**Manual MSI installation**','**Установка вручную через MSI**'][ru]+'\n\n'
        dest=repo/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes((s[:pos]+block+s[pos:]).encode())

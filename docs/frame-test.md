# Image processing example · Community 1.0.0-beta.2

[English website](https://artemisfox112.github.io/LocalCommander-Community/#capture-title) · [Пример на русском](https://artemisfox112.github.io/LocalCommander-Community/ru/#capture-title)

This microbenchmark uses [the release engine](https://github.com/artemisfox112/LocalCommander-Community/blob/v1.0.0-beta.2/engine/desktop_tools.py) with a synthetic frame. It never records the desktop. It measures image preparation and encoding only. The last case also includes comparing the two frames and cropping. It excludes screen capture, network transfer, MCP serialization and model processing.

В примере меняется цвет одной кнопки. Измеряется только подготовка изображения, включая сравнение и обрезку для третьего режима. Захват экрана, передача, сериализация MCP и ответ модели не входят в результат. При прокрутке или смене окна область изменений может занять весь экран. Сравнение требует предыдущего кадра той же области. Это не сравнение с другими продуктами.

| Mode | Output | Image bytes | Median, ms |
| --- | --- | ---: | ---: |
| Native | 1920 × 1080 | 180035 | 18.76 |
| Compact | 1120 × 630 | 54775 | 30.53 |
| Changes only, compact | 304 × 88 | 5794 | 3.98 |

Windows x64, CPython 3.13.15, Pillow 13.0.0. Two warm-ups followed by 31 measured runs per mode on one PC. The site uses decimal kB and illustrates the relative image sizes. Timing varies by machine, system load and frame content.

Run this example from the repository root with the project dependencies installed. No client or permissions are needed.

```python
import sys
from pathlib import Path
root = Path.cwd()
from PIL import Image,ImageDraw
import time,statistics
sys.path.insert(0,str(root/'engine'))
import desktop_tools as dt
before=Image.new("RGB",(1920,1080),"#d5d8ed")
before.paste(Image.open("docs/setup.png").convert("RGB"),(530,201))
after=before.copy()
rect=(1084,812,1348,860)
button=before.crop(rect)
after.paste(button.convert("L").convert("RGB"),rect)
import PIL
print(PIL.__version__,sys.version)

box=dt.diff_box(before,after)
print(box,dt.diff_box(after,after))
for mode in ['native','compact','changes_only']:
 vals=[]
 for _ in range(33):
  t=time.perf_counter()
  im=after.crop(dt.diff_box(before,after)) if mode=='changes_only' else after
  data,p,mime=dt.adaptive_encode(im,'compact' if mode=='changes_only' else mode)
  vals.append((time.perf_counter()-t)*1000)
 print(mode,len(data),p.size,round(statistics.median(vals[2:]),2))
```

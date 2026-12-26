# Bundled software

The [MIT license](LICENSE) covers original LocalCommander Community code. Each dependency retains its own terms. The source checkout contains no Windows runtime binaries.

| Component | Origin | Notices in the installed application |
| --- | --- | --- |
| CPython 3.13.15 x64 and its Windows dependencies | [Python](https://www.python.org/downloads/release/python-31315/) | LICENSE.txt, including third-party notices |
| Tcl/Tk | Python Windows build | tcl/tk8.6/license.terms and Python notices |
| Pillow 13.0.0 | [Pillow](https://pypi.org/project/pillow/13.0.0/) | notices/pillow/LICENSE |
| pypdf 7.4.0 | [pypdf](https://pypi.org/project/pypdf/7.4.0/) | notices/pypdf/LICENSE |
| OpenAI tunnel client runtime 0.0.23 | [Upstream release](https://github.com/openai/tunnel-client/releases/tag/v0.0.23) | tunnel/LICENSE, NOTICE, dependency list and SPDX inventory |

Windows binaries include native dependencies such as the Microsoft Visual C++ runtime from the CPython installation. The Microsoft runtime is provided as part of the unmodified CPython runtime binaries. WiX 3.14.1 is a build tool. The JavaScript MCP SDK is used for testing. Third-party names identify compatible products and imply no endorsement.

## Microsoft runtime in the Python Windows distribution

Read the Microsoft Distributable Code section in the installed LICENSE.txt and the applicable [Microsoft redistribution terms](https://learn.microsoft.com/visualstudio/releases/2022/redistribution). Preserve notices and use the unmodified runtime on Microsoft platforms only. Do not imply Microsoft endorsement or include these components in malicious, deceptive or unlawful software. Require downstream distributors and external users to agree to terms protecting that code at least as strongly as Microsoft requires. This applies to the Microsoft components only. Organizations deploying silently must arrange this review before installation.

## OpenAI tunnel runtime

The runtime is packaged without modification. Keep its Apache 2.0 LICENSE, NOTICE, SPDX inventory and dependency report together. The [supplemental notices](SUPPLEMENTAL-NOTICES.txt) include the license files referenced by all 69 entries for windows/amd64, upstream notices and the Go runtime license.

## Distribution notes

The Windows packages include THIRD-PARTY-NOTICES.txt. Keep it with the original component licenses. It is also available on the release page before installation. Package names and compatibility references do not imply endorsement. The MIT license in LICENSE applies to the LocalCommander contributions. It does not relicense bundled software, third-party notices, names or marks.

The Python runtime is repackaged with a private import path and a compressed selection of the standard library. Development tools, tests and demos are omitted. The CPython binaries remain unmodified. Keep the Python notices and the copyright of the Python Software Foundation. See the [CPython license](https://docs.python.org/3.13/license.html).

Pillow includes software distributed under separate terms. This software is based in part on the work of the Independent JPEG Group. Portions of this software are copyright © 1996-2026 The FreeType Project (www.freetype.org). All rights reserved. This distribution uses the FreeType Project License option. The wheel retains the original dual-license text. See the supplemental notices for additional codecs, the Tcl/Tk licenses and other Python runtime notices.

The Windows installer uses unmodified UI resources from WiX 3.14.1. The accompanying Microsoft Reciprocal License is included in the supplemental notices. Source for those resources is available in the [upstream WiX release](https://github.com/wixtoolset/wix3/tree/wix3141rtm). Build tools and test clients are not installed with LocalCommander.

The Agent Teams preview includes unmodified pytest, colorama, iniconfig, packaging, pluggy and Pygments wheels in a separate test bundle. Versions and SHA-256 digests are recorded in engine/test-wheels.lock. Their licenses accompany the archives and are included in THIRD-PARTY-NOTICES.txt. The optional pytest-asyncio and pytest-mock wheels are pinned in engine/test-plugins.lock and retain their original licenses. The JavaScript bundle includes Jest, Vitest, Vite, TypeScript, React, React DOM, their type declarations, @playwright/test, playwright, playwright-core and dependencies from packaging/test-js/package-lock.json. The extracted JavaScript runtime and native modules are accompanied by TEST-JS-NOTICES.txt inside test-js.zip. Node.js itself comes from the owner's separate installation.

## Для пользователей Windows

Перед установкой откройте файл THIRD-PARTY-NOTICES.txt на странице выпуска. Сохраняйте его вместе с исходными лицензиями при передаче программы. Лицензия MIT распространяется на код LocalCommander. Сторонние компоненты сохраняют собственные условия.

Для компонентов Microsoft соблюдайте ограничения из LICENSE.txt. Сохраняйте уведомления об авторстве, используйте эти компоненты только на платформах Microsoft и не включайте их во вредоносные, обманные или незаконные программы. Не создавайте впечатление, что Microsoft одобряет продукт. Распространители должны обеспечить принятие соответствующих условий своими пользователями и последующими распространителями, в том числе при установке без диалоговых окон.

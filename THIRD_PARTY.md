# Bundled software

The [MIT license](LICENSE) covers original LocalCommander Community code. Each dependency retains its own terms. The source checkout contains no Windows runtime binaries.

| Component | Origin | Notices in the installed application |
| --- | --- | --- |
| CPython 3.13.15 x64 and its Windows dependencies | [Python](https://www.python.org/downloads/release/python-31315/) | LICENSE.txt, including third-party notices |
| Tcl/Tk | Python Windows build | tcl/tk8.6/license.terms and Python notices |
| Pillow 13.0.0 | [Pillow](https://pypi.org/project/pillow/13.0.0/) | notices/pillow/LICENSE |
| pypdf 7.4.0 | [pypdf](https://pypi.org/project/pypdf/7.4.0/) | notices/pypdf/LICENSE |
| OpenAI tunnel client runtime 0.0.23 | [Upstream release](https://github.com/openai/tunnel-client/releases/tag/v0.0.23) | tunnel/LICENSE, NOTICE, dependency list and SPDX inventory |

Windows binaries include native dependencies such as the Microsoft Visual C++ runtime from the CPython installation. Verify redistribution rights and notices against the exact release files before distributing binaries. WiX 3.14.1 is a build tool. The JavaScript MCP SDK is used for testing. Third-party names identify compatible products and imply no endorsement.

## Microsoft runtime in the Python Windows distribution

Read the Microsoft Distributable Code section in the installed LICENSE.txt and the applicable [Microsoft redistribution terms](https://learn.microsoft.com/visualstudio/releases/2022/redistribution). Preserve notices and use the unmodified runtime on Microsoft platforms only. Do not imply Microsoft endorsement or include these components in malicious, deceptive or unlawful software. Require downstream distributors and external users to agree to terms protecting that code at least as strongly as Microsoft requires. This applies to the Microsoft components only. Organizations deploying silently must arrange this review before installation.

## OpenAI tunnel runtime

The runtime is packaged without modification. Keep its Apache 2.0 LICENSE, NOTICE, SPDX inventory and dependency report together. Verify any additional attribution requirements for BSD and MIT dependencies before redistributing binaries.

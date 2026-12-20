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

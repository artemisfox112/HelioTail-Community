# Verification on Windows x64

Run from the extracted source tree using Windows Python 3.13 with Tk, Pillow and pypdf. Use a temporary directory outside the application. Do not use any real credentials.

For the Agent Teams runner tests, install Node.js 24 x64 outside the checkout. The Playwright checks require a system installation of Microsoft Edge. They use local fixtures. JSON scenarios use offline browser contexts. Trusted Playwright Test files run with Windows user permissions and can access the network. No browser download is needed. The default executable is %ProgramFiles%\\nodejs\\node.exe. For other installations set HELIOTAIL_NODE to the absolute path of a trusted node.exe. For a source checkout, stage the pinned wheels and JavaScript modules once using the first three commands. Extracted preview packages already include the archives. There, run only the last command.

```powershell
py -3.13 -I -B -m pip download --only-binary=:all: --require-hashes -r engine/test-wheels.lock -r engine/test-plugins.lock --dest .venv/test-wheels
npm.cmd ci --prefix packaging/test-js --ignore-scripts --no-bin-links --no-audit --no-fund
py -3.13 -I -B -X utf8 packaging/stage_test_js.py packaging/test-js
py -3.13 -I -B -X utf8 -m unittest discover -s tests -v
```

For the independent client check install the JavaScript MCP SDK in a disposable tooling folder. Set NODE_PATH for this process to that folder's node_modules and LC_PYTHON to the full path of a Python 3.13 executable with the dependencies. From the repository run `node tests/sdk.cjs`. Tested with @modelcontextprotocol/sdk 1.31.0. No external API key is required. The SDK test negotiates capabilities, reads Unicode text, checks scope rejection and lists each profile. It does not grant live desktop access.

## Setup checks

Run `py -3.13 -I -B -X utf8 tests/ui_smoke.py`. The hidden setup window uses temporary client paths and a mocked clipboard. Unit tests cover stale writes, duplicate keys, shared files, replacement, undo and server startup. For manual checks use disposable Windows profiles. Check language switching, long paths, keyboard focus, 100–150% scaling, restart and removal in each app. Never commit personal settings or clipboard contents.

## Before distribution

- Test on a clean Windows device with a non-administrator account. Use a path with spaces and non-ASCII characters. Verify startup, both languages, read-only scope, consent expiry, refusal, cancellation, subprocess shutdown and uninstallation.
- Verify desktop sharing on disposable screens. Try a harmless text field, scrolling and tab changes. Check the local stop control, manual takeover, mixed monitor scaling and stale frames. No real accounts.
- Test each advertised client separately. Check image display, streams, tool discovery, user confirmation, disconnect and reconnection. Record the client version. A successful SDK exchange alone does not establish client compatibility.

## Windows scaling and process controls

- Start the wizard and a standalone client at 100%, 125%, 150% and 200% in English and Russian. Check the approval dialog, active sharing bar, wizard header, management tabs and journal. Verify that Stop sharing remains reachable. Repeat on displays with different scaling and record the actual DPI for each window.
- Run two disposable jobs. Check the displayed project and duration, cancel the confirmation once, then stop only the selected session. Start another job after opening Stop all. Confirm and verify that the newer job survives. End this test job separately.

## React and Playwright Test example

Copy examples/agent-teams-npm into a fresh disposable project. Inspect its
manifests and tests first. In that copy, install the locked dependencies with
`npm.cmd ci --ignore-scripts --no-bin-links --no-audit --no-fund`. This step
needs npm registry access or a populated cache. HelioTail never installs them.

Open the copy in Agent Teams, select Budget.tsx and remaining.ts as sources
and budget.spec.ts under Tests. Choose JavaScript → Playwright and enable npm
packages. Review the host execution warning. Ask the team to change the low
balance label color while keeping all thresholds and classes. Expect two
TypeScript checks and three tests each in desktop and mobile Edge. Confirm
all eight checks pass before applying. The tests cover the low and empty
states, disabled spending, reset and horizontal overflow. To reproduce a
negative case in a fresh copy, change the expected balance after reset in the
test and confirm the failing draft cannot be applied without a passing run.

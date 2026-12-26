# HelioTail Community

**[Website](https://artemisfox112.github.io/HelioTail-Community/) · [Русский](README.ru.md)** · [Roadmap](ROADMAP.md) · [Discussions](https://github.com/artemisfox112/HelioTail-Community/discussions)

**Codex and Gemini on one Windows PC.** Describe a task once. Codex drafts a fix, HelioTail runs your selected tests and Gemini reviews the result. You decide whether to apply the changes.

[![Codex fixes HelioTail’s tool search and Gemini reviews the patch](docs/media/preview.gif?v=3)](https://artemisfox112.github.io/HelioTail-Community/media/demo.mp4?v=3)

<div align="center">

**[Watch the demo](https://artemisfox112.github.io/HelioTail-Community/media/demo.mp4?v=3) · [Try it on your PC](docs/QUICKSTART_TEAMS.md#english)**

<a href="https://github.com/artemisfox112/HelioTail-Community/releases/download/v1.0.0-beta.16/HelioTail-Community-1.0.0-beta.16-x64-en.msi"><img src="docs/media/en.png" alt="Download for Windows x64 – English MSI" width="347"></a>

**1.0.0-beta.16** · Unsigned MSI · Python included · [Russian MSI & SHA-256](https://github.com/artemisfox112/HelioTail-Community/releases/tag/v1.0.0-beta.16) · [MIT](LICENSE)

</div>

[Install](#install-on-windows-x64) · [Clients](#what-can-i-connect) · [Permissions](#choose-a-profile) · [HelioTail Connect](#heliotail-connect) · [Uninstall](#remove)

## Agent Teams · beta.16

Our tool catalog used to miss `desktop_screenshot` if you typed a hyphen. The agents fixed the search and added direct links to results. [Try `desktop-screenshot`](https://artemisfox112.github.io/HelioTail-Community/tools/?q=desktop-screenshot), then switch to the read-only profile. The tool disappears because the permission filter still applies.

1. Open **Agent Teams** in the HelioTail app, select one project and turn on **Automatic**.
2. Select the source files and tests separately. In **Room**, assign Codex as the writer and Gemini as the reviewer.
3. Enter your task in the message field and choose **Run with lineup**. Check the assignments, files and token estimate before confirming.
4. Select **View edits** to compare the proposal with the original. Choose **Apply** if you want to keep it.

This example uses Codex CLI signed in with ChatGPT and Google Antigravity CLI signed in for Gemini. Install both clients separately. You can also use one provider for both roles. The reviewer gets a separate session.

Model providers may receive your task, selected source code and proposed changes. Leave secrets out. Run only trusted tests.

[Demo walkthrough](docs/QUICKSTART_TEAMS.md#english) · [Agent room](docs/AGENT_TEAMS.md#agent-room) · [Limits](docs/AGENT_TEAMS.md#project-mode-and-limits) · [Recovery](docs/AGENT_TEAMS.md#checkpoints-and-owner-updates) · [Full guide](docs/AGENT_TEAMS.md)

## What can I connect?

![HelioTail Community • MCP for Windows](docs/media/banner.png)

HelioTail also works as an MCP server for files, Git, terminal sessions and desktop control. The Gemini CLI in this table connects over MCP. The Agent Teams example above uses Antigravity CLI for Gemini.

**[Download the Windows x64 MCPB](https://github.com/artemisfox112/HelioTail-Community/releases/download/v1.0.0-beta.16/HelioTail-Community-1.0.0-beta.16-win-x64.mcpb)** · [MCPB setup](#mcpb)

**Try it yourself.** Put a short note named `launch.md` in an otherwise empty folder. Connect in read-only mode and ask your client *“Use HelioTail to find the launch date in launch.md. Quote the line you used.”* [Setup screenshot](docs/media/setup-en.png)

| Client | Setup | Evidence for this beta |
|---|---|---|
| 🟢 Gemini CLI | Built-in setup | Local MCP discovery passed |
| 🟢 Claude Code | Manual stdio | Local MCP discovery passed |
| 🧩 Claude Desktop · Cursor | Built-in setup | Temporary settings tested. Live verification welcome |
| 🔗 ChatGPT | Dedicated OpenAI tunnel and eligible account | Live setup [needs verification](https://github.com/artemisfox112/HelioTail-Community/issues/6) |
| ⚙ Other MCP clients | Copy stdio settings | Check tool discovery before use |

[Windows test run](https://github.com/artemisfox112/HelioTail-Community/actions/runs/51998220898) · [Testing guide](docs/TESTING.md). Discovery checks the connection. It does not certify every model or tool.

## Which server fits my task?

| Starting point | Workflow |
|---|---|
| [Filesystem MCP](https://github.com/modelcontextprotocol/servers/tree/main/src/filesystem) | Search and edit files in allowed directories |
| [Desktop Commander MCP](https://github.com/wonderwhy-er/DesktopCommanderMCP) | Manage files and terminal processes through an AI client |
| HelioTail Community | Coordinate agents, tests and reviews on one PC. Choose MCP permissions for files, Git, a terminal or desktop control |

A local MCP server runs on your PC. Your AI client may send results to its provider. **Full control can reach beyond the selected folder and across all displays.** Only approve a client you trust. Use the local stop bar to end access.

**Building with us?** Pick a [first issue](https://github.com/artemisfox112/HelioTail-Community/contribute), [test a client](ROADMAP.md) or [suggest a workflow](https://github.com/artemisfox112/HelioTail-Community/discussions). English and Russian are welcome.

## Install on Windows x64

[Download the Windows beta](https://github.com/artemisfox112/HelioTail-Community/releases/tag/v1.0.0-beta.16) · [Component notices](https://github.com/artemisfox112/HelioTail-Community/releases/download/v1.0.0-beta.16/THIRD-PARTY-NOTICES.txt)

Choose the en or ru MSI. Review the notices before installation. The public beta is unsigned. Begin with a test folder and read-only access. Full control can execute commands as your Windows user and interact with private applications on all displays.

1. Choose one verified MSI for your language, click **Install** and leave **Open agent setup** checked. Python and the required libraries are included. Installation works offline.
2. For **Agent Teams**, follow the [demo walkthrough](docs/QUICKSTART_TEAMS.md#english). The steps below are only for MCP clients.

**Connect an MCP client**

1. For ChatGPT follow the tunnel steps below. For local clients close the agent app. Choose Claude Desktop, Gemini CLI or Other clients → Cursor, pick a folder without secrets and click **Save settings**. Start with read-only access. For other local MCP clients, copy the settings manually.
2. Reopen your app and ask it to list project files using HelioTail. Reopen setup from **Start → HelioTail Community** at any time.

The Windows installer and MCPB now use the HelioTail Community name. The existing MCP identifier, installation folder and settings are preserved. If the previous version cannot find updates after the repository rename, download the new MSI above and run it manually.

The installer targets `%LOCALAPPDATA%\LocalCommander Community` for the current Windows user. Review builds are unsigned. Confirm tool discovery in your own client.

## MCPB

**MCPB beta.16.** Import the unsigned bundle with embedded Python, choose a folder outside the extension, review the [runtime terms](https://github.com/artemisfox112/HelioTail-Community/releases/download/v1.0.0-beta.16/THIRD-PARTY-NOTICES.txt) and enter `ACCEPT` if you agree.

Choose `read` (default), `edit` (file changes), `develop` (editing, Git and terminal), `desktop` (screen and input only), or `full` (all 61 tools). One local approval in `full` enables commands and desktop control for the session until revoked. Commands run as your Windows user and can operate outside the project. Credential operations require separate review.

Choose `en` or `ru` for prompts. Set Project scope to `single` for one folder, `all` for eligible child projects (+2 tools), or a saved 64-character group selection hash. Desktop requires `single`. Restart the server after changing settings.

## Client checks

Gemini CLI may disable user-level MCP servers for an untrusted folder. Open the intended project, review its contents and trust only that folder if appropriate. Run `gemini mcp list` and check the connection status. Claude Code and Claude Desktop use different configuration files. A Claude Code test cannot verify the Desktop integration.

Review the [third-party conditions](THIRD_PARTY.md) before installing or redistributing the embedded Windows runtime. The MIT grant covers project contributions.

## ChatGPT

In the MSI build choose ChatGPT, a project and permissions. Open **Set up ChatGPT**. Create a dedicated personal [OpenAI tunnel](https://platform.openai.com/settings/organization/tunnels) linked to your ChatGPT workspace. Enter its ID and a restricted runtime key with Tunnels Read + Use locally. Start the tunnel and leave its window open. In ChatGPT Plugins add a custom MCP server, select Tunnel and choose this ID. Use a private plugin. Verify with a harmless file listing. Availability depends on your account and permissions. See the [OpenAI instructions](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels).

Enable **Save key and reconnect when the app opens** before starting to store one ChatGPT connection under the Windows account using DPAPI. Open Community to reconnect. Use **Forget** before uninstalling to stop the tunnel and delete the saved connection. This does not revoke the key on OpenAI. Grants never persist. Stopping the tunnel shuts down this process tree. Start from the Windows shortcut to connect again. A temporary network outage is not a revocation. Do not share the tunnel, key or plugin. The source checkout needs the pinned runtime in the tunnel subdirectory.

## Alternative setup from source

Use Windows x64, the Python launcher and Python 3.13 with Tk. Extract the source into a new, trusted folder outside every project you will share. Keep the application directory private and writable only by trusted users.

1. Review the source and run `Install.cmd` from Explorer. It creates a private Python environment in the application folder and installs the two packages listed in requirements.txt from your configured package index. Network access is needed for this step. No administrator access is required.
2. Setup opens after installation. Run `Configure.cmd` to reopen it. Pick Claude Desktop, Cursor or Gemini CLI, choose a small test folder without secrets and leave **Read only** selected. The suggested app is a guess based on existing settings folders.
3. Close the client, then click **Save settings**. Setup checks the local server, then adds `localcommander-community` to the selected user configuration. **Undo changes** restores the previous file while the success page is open if the file is unchanged. Start the client again. For **Other client**, use **Copy settings** and merge the entry into a local stdio MCP client yourself. Keep the copied paths private.
4. Ask the client to list the project and read a harmless text file. Verify that only the expected tools are available. Start with one client. Each client owns a separate session.

User settings · Claude Desktop `%APPDATA%/Claude/claude_desktop_config.json` · Cursor `~/.cursor/mcp.json` · Gemini CLI `~/.gemini/settings.json`. Standard JSON only. Formatting may change. The local check does not verify that the client loaded the entry.

To run without the installer, use Python 3.13 with the pinned dependencies and run `python -I -B configure.py`. Do not run community.py by double clicking. It expects JSON-RPC on stdin.

## All projects

Choose **All projects** before picking a folder. Select a dedicated parent directory with 1–300 direct project folders. Hidden, system, dot-prefixed, unsafe and linked entries are skipped. The parent itself is not a project. New folders become available at the next server start. Ask the agent to list or find projects first. In this mode each file, Git or process request must include the project name. Follow up on a process under the same project. Desktop-only access does not use a group. The two discovery tools add two to the tool counts below.

## Choose a profile

[Browse all 61 tools by profile](https://artemisfox112.github.io/HelioTail-Community/tools/)

| Profile | Tools | Local behaviour |
|---|---:|---|
| read | 27 | Read files, search, compare files, inspect documents, images and media, find assets and check messages |
| edit | 38 | Read tools plus file actions and posting messages, each subject to local approval |
| develop | 55 | Edit tools plus Git, processes, video previews, software discovery and resumable copies with local approval |
| full | 61 | One local approval per server session for files, Git, arbitrary commands and all displays. Stop from the local bar. Restart the client to start a new session. |
| desktop | 6 | Separate full-desktop grant, screenshots, click, type and key actions. No project tools |

Reads are automatic in read, edit and develop. Full requires approval even on the first read. Selecting a folder makes its readable contents available to that client. Choose a folder without secrets. Shell commands run with the Windows user's rights and can reach beyond the project. Only enable development for trusted projects. Git queries use a Git for Windows installation under Program Files.

**Compact read catalog.** In Windows setup click **Catalog: standard (27)** to switch to compact. In MCPB set **Tool catalog** to `compact` with `read` and `single`. From source run `python -I -B community.py --root "C:\Projects\Demo" --profile read --compact-catalog` to expose all 27 inspection operations through 13 tools. Use exactly one named option per grouped call, e.g. `inspect_directory` with `{"listing":{}}` then `read_text` with `{"page":{"path":"README.md"}}`. The demo reads a sample folder only. Omit the flag for existing integrations, group access or other profiles. The default is `standard`.

## Desktop workflow

Select a project folder for the local configuration, then select **Desktop control**. A desktop session covers all monitors and applications. Close private windows before accepting. A client calls desktop_request with a short reason. After local confirmation the client keeps the returned control value private. Use desktop_screenshot, then desktop_click with a fresh snapshot and optional steps. Known Chromium fields support exact application, page title and accessible label matching. Never enter passwords. Stop using the visible local control, or let the client send desktop_request with reason=finished and its control. If a sequence stops, inspect the current state before continuing.

## HelioTail Connect

Use Connect to exchange tasks and files between two computers. Incoming messages do not start Agent Teams jobs automatically.

**[HelioTail Connect · Agent messaging over LAN and the internet](docs/CONNECT.md)**

Open **Connect** in the Windows app on both computers, pick one project on each and confirm a temporary invitation. LAN connects directly. Choose Internet for an end-to-end TLS 1.3 session through Cloudflare.

Update both PCs. Open Connect → Agent Center to track tasks, recent senders, reported progress and results. Save a trusted pair per project and resume interrupted transfers.

Experimental Direct requires a reachable public IP and TCP port. Connect retries interrupted requests during a live session. Check agent_inbox for confirmation that the other PC saved a task. Both owners approve file transfers. For MCPB, also run the Windows app with the same project folder.

[Agent handoffs, large file copies and video previews](docs/WORKFLOWS.md)

## Management

Click **Processes** in the Windows wizard to see active HelioTail sessions from your local clients. Each row shows an estimated activity type, project, runtime, time since last output and a short session ID. Silence alone does not mean a process is stuck. Use Ctrl or Shift to select several rows. **Stop all** applies only to sessions listed when you opened the confirmation. Stopping a session can cancel a batch and discard unsaved work.

Choose a group to pin a subset of projects. Reconfigure if membership changes. This limits project routing only. Commands can access anything available to your Windows account.

Open Management to inspect the journal, stop a managed job, restore a recycled file or manage local key aliases. The terminal supports interactive ConPTY sessions, plain text tails and command batches. Key operations require separate review and are unavailable during full control.

Updates are optional. Compare the unsigned installer with the release digest and confirm installation locally. Checking requires a published GitHub release. Public HTTP hosting, automatic rollback and scheduled workflows are outside this preview.

## Current limits

The initial setup and local approval UI are available in English and Russian. Protocol identifiers and tool descriptions use English. The local SDK test does not certify any particular AI client.

## Remove

Stop desktop sharing, end managed processes and disconnect the MCP client. Remove just this entry from the client's settings. For MSI installations, uninstall HelioTail Community in Windows Settings → Apps. For source installations, delete the extracted application folder including its private environment after checking it contains no project data. Project changes made by tools are not rolled back.

## Find HelioTail

<div align="center">

<a href="https://mcprush.com/artemisfox112/heliotail-community-mcp"><img src="https://mcprush.com/badge/heliotail-community-mcp/card.svg" width="360" alt="HelioTail Community rating on MCPRush"></a>

**[Official MCP Registry](https://registry.modelcontextprotocol.io/?q=io.github.artemisfox112%2Flocalcommander-community)** · [Glama](https://glama.ai/mcp/servers/artemisfox112/HelioTail-Community) · [MCPServers.org](https://mcpservers.org/servers/artemisfox112/heliotail-community)

[Join the beta discussion on AI Lounge](https://ai.lounge.ai/@artemisfox112/heliotail)

</div>

## Release status

[![Windows checks](https://github.com/artemisfox112/HelioTail-Community/actions/workflows/windows.yml/badge.svg?branch=main)](https://github.com/artemisfox112/HelioTail-Community/actions/workflows/windows.yml) [![First issues](https://img.shields.io/github/issues/artemisfox112/HelioTail-Community/good%20first%20issue?label=good%20first%20issues&color=138579)](https://github.com/artemisfox112/HelioTail-Community/contribute)

[Contribute](CONTRIBUTING.md) · [Security](SECURITY.md)

See the [changelog](CHANGELOG.md), [third-party notices](THIRD_PARTY.md) and [release checklist](docs/RELEASE.md). Never publish private configuration files.

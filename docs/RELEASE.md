# Community 1.0.0-beta.18.1 release checklist

## Before publication

- For the local candidate, verify a fresh checkout, both MSI payloads and
  the MCPB. Keep signing status explicit. Do not copy any private test
  projects, output directories, status journals or agent data into a release.
- Run the hosted lifecycle job against the published beta.18 installers.
  Verify both languages, retained settings, repair and removal. Downgrade
  prevention does not test recovery after an interrupted upgrade.
- After assets exist, verify all public downloads and update the beta.18
  links in both READMEs and Pages. Use the actual MCPB digest for the registry.
  Check the video against the released interface before replacing the demo.

- Check new and changed menus, banners, panels, indicators and dialogs for
  blur at native size. Follow AGENTS.md, run the Windows DPI smoke check and
  record the display scales tested, visual results and any gaps.

- Review Git history, CI logs and bundled assets for private data. Obtain owner approval.
- Review THIRD_PARTY.md and verify the combined notices against both MSI payloads. MIT covers original project code only.
- Require green Windows checks on the release commit. The build job has read-only repository access. The owner can publish with the explicit release marker on main. The release job verifies the downloads before registration.
- Verify unsigned x64 installers in both languages, installation, repair, upgrade and removal on a hosted Windows runner. Check synthetic desktop input and capture, SDK smoke tests, Gemini CLI and Claude Code discovery in disposable profiles.
- Verify the source archive, notices and both installers against SHA256SUMS.txt. Include the MCPB, publish as a prerelease and recheck public downloads.

## Remaining work before stable release

- Complete the manual checks in TESTING.md on physical Windows 10 and 11 devices with standard user accounts.
- Test live ChatGPT tunnel setup and Claude Desktop separately. No vendor certification is claimed.
- Request independent security review of permissions, process control, UI automation, disconnects, protocol handling and secret exposure.
- Review private vulnerability reporting, branch protection, required reviews and CI policy. Keep untrusted workflows away from self-hosted runners.

## Privacy gate

Review usage/README.md and the RU/EN privacy panels. Check the client and receiver links in the release tree. Verify the deployed destination, opt-in and opt-out, disabled Worker logs and traces, infrastructure disclosure, rejection of extra fields and aggregate-only storage. Verify MSI upgrade from beta.18 on a disposable machine. Reserve 0.10.20 or higher for the next MSI.

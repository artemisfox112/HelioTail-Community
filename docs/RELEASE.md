# Community 1.0.0-beta.15 release checklist

## Before publication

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

# Release checklist

Target version 1.0.0-alpha.6. The maintainer publishes a prerelease after reviewing the open items.

- [x] New source tree with explicit engine selection and no inherited repository history.
- [x] Local stdio server with separate permission profiles and local review.
- [x] English and Russian setup, review prompts and README files.
- [x] Setup wizard with three local settings adapters and manual copy. Tested with temporary settings only.
- [x] Windows unit checks and independent SDK smoke test.
- [ ] Verify rights to inherited code and redistribution of native libraries. MIT covers the original project contributions.
- [ ] Complete independent review of permissions, process control, UI automation, disconnects, protocol handling and secret exposure.
- [x] Pin Windows wheel hashes and GitHub action commits. Use read-only workflow permissions.
- [ ] Run the workflow on a clean hosted runner. Confirm wheel hashes and archive provenance.
- [ ] Test installation and removal on fresh Windows systems. Verify desktop recovery and the full manual checklist in TESTING.md.
- [ ] Confirm actual client support. No claim of Claude, Gemini, ChatGPT or other vendor certification.
- [ ] Prepare clean screenshots and a short demonstration. Select a repository name and check branding.
- [ ] Configure private security reports, branch protection, required reviews and CI. Disable untrusted self-hosted runners.
- [ ] Rebuild and scan the exact public artifact, review the entire Git history, record checksums and obtain owner approval before publishing.

The MSI bundles the unmodified OpenAI tunnel runtime and notices. No private tunnel, registration or key is included. Check the runtime version, notices and permissions before release.

## Offline MSI

- [ ] On clean Windows, test per-user install, launch, repair, upgrade and removal for both languages. Test first connection with real clients in disposable profiles.
- [ ] Review redistribution notices for Python, Tcl/Tk, Microsoft runtime, Pillow, pypdf and bundled components. Verify final hashes and label both MSI files as unsigned.

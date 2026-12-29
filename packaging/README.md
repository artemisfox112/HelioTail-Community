# Windows x64 offline packages

The two MSIs are alternatives for the same per-user application. They share the product identity for this build. Install one language only. Setup itself can switch languages. MSI 0.10.18 represents Community 1.0.0-beta.18. Increment the MSI version and change the product GUID for the next major upgrade. Keep the upgrade GUID stable. Never ship two different builds under one product identity.

The update checker accepts numeric beta patches such as 1.0.0-beta.18.1. Assign each published package a strictly increasing three-part MSI version. If a patch uses 0.10.19, reserve 0.10.20 or higher for beta.19. Update the version mapping and previous installer pins in the release checks for that cycle.

Use a trusted stock Windows x64 CPython 3.13.15 with Tk, Python Launcher and the exact wheels listed in packaging/windows.lock. Use a clean build machine. Keep the temporary directory and outputs outside the repository. Obtain wix314-binaries.zip from the WiX 3.14.1 release. The script checks its pinned SHA-256 before extraction and verifies package files against their installed RECORD metadata. Independently validate the Python distribution and wheels before release.

Download tunnel-client-runtime-v0.0.23-windows-amd64.zip from the official openai/tunnel-client v0.0.23 release alongside the WiX ZIP. The builder checks its pinned hash.

From the repository in cmd.exe with TEMP set to a dedicated scratch directory and TMP set to the same location, run

    py -3.13 -I -B -m pip install --only-binary=:all: --require-hashes -r packaging/windows.lock
    py -3.13 -I -B -m pip download --only-binary=:all: --require-hashes -r engine/test-wheels.lock -r engine/test-plugins.lock --dest .venv/test-wheels
    npm.cmd ci --prefix packaging/test-js --ignore-scripts --no-bin-links --no-audit --no-fund
    py -3.13 -I -B -X utf8 packaging/stage_test_js.py packaging/test-js
    py -3.13 -I -B -X utf8 packaging\build.py "%TEMP%\output" "%TEMP%\wix314-binaries.zip"
    py -3.13 -I -B -X utf8 packaging\verify.py "%TEMP%\output"
    py -3.13 -I -B -X utf8 packaging\mcpb.py "%TEMP%\output"

The output folder must be new. The verifier checks the Windows Installer database, first-run control bounds, upgrade identity, payload paths, file hashes and license notices. It extracts embedded cabinets with expand.exe without installing or activating the product. Copy the entire tests directory to each extracted tree. Run the tests from docs/TESTING.md using the extracted python.exe and set LC_PYTHON to the same absolute executable for SDK tests. Verify the windows visually at native size as described in AGENTS.md.

The Windows workflow tests both published beta.17 installers against the candidate. On a disposable GitHub-hosted runner it verifies each prior SHA-256 before installation, saves a synthetic compact connection with beta.17, checks upgraded files and saved settings, verifies the downgrade was rejected for the expected reason, rechecks the settings, removes the upgrade, performs a clean installation, repairs a missing file and checks startup and uninstallation. Keep this exercise off working devices. Running the workflow manually checks packages without publishing.

Release assets are the two MSIs, MCPB, source archive, THIRD-PARTY-NOTICES.txt and SHA256SUMS.txt. Keep extracted test trees, tools, CAB files and work directories private. The registry template omits the MCPB hash until the published download has been verified. Keep server.json on the last verified public release during preparation. After publication, update it using the verified MCPB digest.

The builder skips automatic ICE validation. Run separate MSI validation, test the full installer lifecycle on disposable clean Windows machines and complete docs/RELEASE.md before distribution. The installer does not remove client settings. Disconnect clients and remove the server entry before uninstalling.

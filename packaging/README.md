# Windows x64 offline packages

The two MSIs are alternatives for the same per-user application. They share the product identity for this build. Install one language only. Setup itself can switch languages. MSI 0.10.15 represents Community 1.0.0-beta.15. Increment the MSI version and change the product GUID for the next major upgrade. Keep the upgrade GUID stable. Never ship two different builds under one product identity.

Use a trusted stock Windows x64 CPython 3.13.15 with Tk, Python Launcher and the exact wheels listed in requirements.txt. Use a clean build machine. Keep the temporary directory and outputs outside the repository. Obtain wix314-binaries.zip from the WiX 3.14.1 release. The script checks its pinned SHA-256 before extraction and verifies package files against their installed RECORD metadata. Independently validate the Python distribution and wheels before release.

Download tunnel-client-runtime-v0.0.23-windows-amd64.zip from the official openai/tunnel-client v0.0.23 release alongside the WiX ZIP. The builder checks its pinned hash.

From the repository in a Windows shell with TEMP set to a dedicated scratch directory and TMP set to the same location, run

    py -3.13 -I -B -m pip download --only-binary=:all: --require-hashes -r engine/test-wheels.lock -r engine/test-plugins.lock --dest .venv/test-wheels
    npm.cmd ci --prefix packaging/test-js --ignore-scripts --no-bin-links --no-audit --no-fund
    py -3.13 -I -B -X utf8 packaging/stage_test_js.py packaging/test-js
    py -3.13 -I -B -X utf8 packaging\build.py "%TEMP%\output" "%TEMP%\wix314-binaries.zip"
    py -3.13 -I -B -X utf8 packaging\verify.py "%TEMP%\output"
    py -3.13 -I -B -X utf8 packaging\mcpb.py "%TEMP%\output"

The output folder must be new. The verifier checks the Windows Installer database, extracts embedded cabinets with expand.exe and checks paths and file hashes. It does not install or activate the product. Copy the tests directory to each extracted test tree. Run the tests from docs/TESTING.md using the extracted python.exe and set LC_PYTHON to the same absolute executable for SDK tests. Do not ship test trees, tools, CAB files or work directories. Only the two MSIs and release checksums are deliverables.

The builder skips automatic ICE validation. Run separate MSI validation, test the full installer lifecycle on disposable clean Windows machines and complete docs/RELEASE.md before distribution. The installer does not remove client settings. Disconnect clients and remove the server entry before uninstalling.

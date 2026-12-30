param([Parameter(Mandatory)][string]$Folder)
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:GITHUB_ACTIONS -ne 'true' -or !$env:RUNNER_TEMP) {
  throw 'Disposable hosted runner required'
}
$Folder = (Resolve-Path -LiteralPath $Folder).Path
if ($Folder -ne [IO.Path]::GetFullPath((Join-Path $env:RUNNER_TEMP 'community-package/out'))) { throw 'Unexpected build location' }
$install = Join-Path $env:LOCALAPPDATA 'LocalCommander Community'
if (Test-Path $install) { throw 'Existing installation' }
if (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'LocalCommanderCommunity/connection.dpapi')) {
  throw 'Existing connection settings'
}
# Pinned to the published SHA256SUMS.txt. Never substitute a relabelled
# candidate for the previous product when testing upgrades.
$published = @{
  en = '506a2d361fdaf5633b5f8bd2b14a891d12d97c781f146dbfd13aa09bf90c8567'
  ru = '6bd9c2cb246d30367ac2b193221044c93206e245d1a58d3fff721e5eafc0f5ca'
}
$priorBase = 'https://github.com/artemisfox112/HelioTail-Community/releases/download/v1.0.0-beta.18'
function Assert-CandidateFiles {
  foreach ($name in 'community.py','usage_stats.py','privacy_view.py','execution.py','updates.py','engine/team_changes.py','engine/team_batch.py','engine/terminal_spool.py','engine/terminal_text.py','engine/search_pages.py','engine/workspace.py','configure.py','saved_connection.py','engine/team_view.py','engine/team_connections.py','engine/team_theme.py','engine/team_discovery.py','docs/QUICKSTART_TEAMS.md','docs/assets/catalog.js','docs/assets/catalog.test.cjs','engine/link_health.py','test-js.zip','THIRD-PARTY-NOTICES.txt') {
    if ((Get-FileHash -LiteralPath "$install/$name").Hash -ne (Get-FileHash -LiteralPath "files/$name").Hash) {
      throw "Installed file mismatch for $name"
    }
  }
}
function Test-ConnectionSettings($language,$step) {
  # Use the installed runtime and its own Settings implementation on both sides.
  # Never launch the connection wizard with a synthetic connection present.
  $probe = @'
from pathlib import Path
import os, sys
install, project, lang, step = sys.argv[1:]
sys.path.insert(0, install)
import saved_connection
from configure import configuration
if step != "seed":
    sys.path.insert(0, str(Path(install) / "engine"))
    import community, team_connections, team_theme, team_discovery
    assert community.VERSION == "1.0.0-beta.18.1"
assert Path(saved_connection.__file__).resolve().parent == Path(install).resolve()
settings = saved_connection.Settings()
assert settings.path == Path(os.environ["LOCALAPPDATA"]) / "LocalCommanderCommunity" / "connection.dpapi"
expected = dict(folder=str(Path(project).resolve()), profile="read", lang=lang,
                group=False, tid="tunnel_example", key="synthetic-test-value")
if step == "seed":
    assert not settings.path.exists()
    settings.save(**expected, compact=True)
expected["catalog"] = "compact"
row = settings.load()
assert row == expected, "Stored connection did not survive the installer operation"
assert b"synthetic-test-value" not in settings.path.read_bytes()
entry = configuration(row["folder"], row["profile"], row["lang"], row["group"], compact=True)
assert "--compact-catalog" in entry["mcpServers"]["localcommander-read"]["args"]
if step == "forget":
    settings.forget()
    assert settings.load() is None
'@
  & "$install/python.exe" -I -B -X utf8 -c $probe $install $Folder $language $step
  if ($LASTEXITCODE) { throw "Connection settings failed at $language-$step" }
  Write-Host "PASS $language-settings-$step"
}
function Invoke-MsiCheck($action,$package,$step,$expected=0) {
  $log = Join-Path $Folder "$step.log"
  $p = Start-Process msiexec.exe -ArgumentList "$action ""$package"" /qn /norestart /L*v ""$log""" -PassThru -Wait
  if ($p.ExitCode -ne $expected) {
    Select-String -Path $log -Pattern 'Return value 3|Error [0-9]+' -Context 3,1 | Select-Object -First 4
    throw "$step failed with $($p.ExitCode)"
  }
  Write-Host "PASS $step"
}
Push-Location $Folder
try {
  foreach ($lang in 'ru','en') {
    $package = (Get-Item -LiteralPath "HelioTail-Community-1.0.0-beta.18.1-x64-$lang.msi").FullName
    $prior=Join-Path $Folder "prior-$lang.msi"
    Invoke-WebRequest "$priorBase/HelioTail-Community-1.0.0-beta.18-x64-$lang.msi" -OutFile $prior -MaximumRetryCount 3
    if ((Get-FileHash -LiteralPath $prior -Algorithm SHA256).Hash -ne $published[$lang]) { throw 'Prior MSI hash mismatch' }
    Invoke-MsiCheck /i $prior "$lang-beta18-install"
    if (!(Select-String -LiteralPath "$install/community.py" -SimpleMatch '1.0.0-beta.18' -Quiet)) { throw 'Missing beta.18' }
    Test-ConnectionSettings $lang seed
    Invoke-MsiCheck /i $package "$lang-major-upgrade"
    Assert-CandidateFiles
    Test-ConnectionSettings $lang upgraded
    Invoke-MsiCheck /i $prior "$lang-block-downgrade" 1603
    # The property name alone also occurs in the SecureCustomProperties list.
    $detected = 'WIX_DOWNGRADE_DETECTED\s*=\s*\{44F33E9A-173C-4814-90C3-5783FDBBD8D1\}'
    if (!(Select-String -LiteralPath "$lang-block-downgrade.log" -Pattern $detected -Quiet)) {
      throw 'Installer returned 1603 without detecting a newer version'
    }
    Assert-CandidateFiles
    Test-ConnectionSettings $lang forget
    Remove-Item -LiteralPath $prior
    Invoke-MsiCheck /x $package "$lang-remove-upgrade"
    if (Test-Path "$install/python.exe") {throw 'upgrade removal'}
    Invoke-MsiCheck /i $package "$lang-clean-install"
    Assert-CandidateFiles
    Remove-Item -LiteralPath "$install/community.py"
    Invoke-MsiCheck /fa $package "$lang-repair"
    if ((Get-FileHash "$install/community.py").Hash -ne (Get-FileHash 'files/community.py').Hash) {throw 'repair mismatch'}
    & "$install/python.exe" -I -B "$install/community.py" --help
    if ($LASTEXITCODE) {throw 'startup'}
    $wizard=Start-Process "$install/pythonw.exe" -ArgumentList "-I -B ""$install/configure.py""" -PassThru
    try {
      for ($i=0; $i -lt 50 -and !$wizard.HasExited; $i++) {
        $wizard.Refresh()
        if ($wizard.MainWindowHandle -ne 0) {break}
        Start-Sleep -Milliseconds 200
      }
      if ($wizard.HasExited -or !$wizard.MainWindowHandle) {throw 'Wizard failed to open'}
    } finally {if (!$wizard.HasExited) {$wizard.Kill(); $wizard.WaitForExit()}}
    Invoke-MsiCheck /x $package "$lang-uninstall"
    if (Test-Path "$install/python.exe") {throw 'removal'}
  }
} finally {Pop-Location}

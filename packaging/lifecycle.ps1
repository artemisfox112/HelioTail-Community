param([Parameter(Mandatory)][string]$Folder)
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:GITHUB_ACTIONS -ne 'true' -or !$env:RUNNER_TEMP) {
  throw 'Disposable hosted runner required'
}
$Folder = (Resolve-Path -LiteralPath $Folder).Path
if ($Folder -ne [IO.Path]::GetFullPath((Join-Path $env:RUNNER_TEMP 'community-package/out'))) { throw 'Unexpected build location' }
$install = Join-Path $env:LOCALAPPDATA 'LocalCommander Community'
if (Test-Path $install) { throw 'Existing installation' }
# Pinned to the published SHA256SUMS.txt. Never substitute a relabelled
# candidate for the previous product when testing upgrades.
$published = @{
  en = '9921f37b7d061e027d179be038353a85235794b26320b9f1ab455add9f2222a9'
  ru = '176b783dc2c060d5c43be746d0806e574144f6b40dfff5e8fb8bb7f3c2042447'
}
$priorBase = 'https://github.com/artemisfox112/HelioTail-Community/releases/download/v1.0.0-beta.15'
function Assert-CandidateFiles {
  foreach ($name in 'community.py','execution.py','configure.py','engine/team_view.py','engine/link_health.py','test-js.zip','THIRD-PARTY-NOTICES.txt') {
    if ((Get-FileHash -LiteralPath "$install/$name").Hash -ne (Get-FileHash -LiteralPath "files/$name").Hash) {
      throw "Installed file mismatch for $name"
    }
  }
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
    $package = (Get-Item -LiteralPath "HelioTail-Community-1.0.0-beta.16-x64-$lang.msi").FullName
    $prior=Join-Path $Folder "prior-$lang.msi"
    Invoke-WebRequest "$priorBase/HelioTail-Community-1.0.0-beta.15-x64-$lang.msi" -OutFile $prior -MaximumRetryCount 3
    if ((Get-FileHash -LiteralPath $prior -Algorithm SHA256).Hash -ne $published[$lang]) { throw 'Prior MSI hash mismatch' }
    Invoke-MsiCheck /i $prior "$lang-beta15-install"
    if (!(Select-String -LiteralPath "$install/community.py" -SimpleMatch '1.0.0-beta.15' -Quiet)) { throw 'Missing beta.15' }
    Invoke-MsiCheck /i $package "$lang-major-upgrade"
    Assert-CandidateFiles
    Invoke-MsiCheck /i $prior "$lang-block-downgrade" 1603
    Assert-CandidateFiles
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

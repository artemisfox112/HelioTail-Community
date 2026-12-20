param([Parameter(Mandatory)][string]$Folder)
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:GITHUB_ACTIONS -ne 'true') { throw 'Disposable hosted runner required' }
$install = Join-Path $env:LOCALAPPDATA 'LocalCommander Community'
if (Test-Path $install) { throw 'Existing installation' }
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
    $package = (Get-Item "*-x64-$lang.msi").FullName
    [xml]$xml = Get-Content "$lang.wxs" -Raw -Encoding utf8
    $product=$xml.Wix.Product
    $product.SetAttribute('Id',[guid]::NewGuid().ToString().ToUpperInvariant())
    $product.SetAttribute('Version','0.10.4')
    $product.SetAttribute('Name','LocalCommander Community')
    $xml.Save((Join-Path $Folder 'prior.wxs'))
    ./tools/candle.exe -nologo -arch x64 prior.wxs
    if ($LASTEXITCODE) {throw 'fixture compile'}
    $culture=if ($lang -eq 'ru') {'ru-ru'} else {'en-us'}
    $prior=Join-Path $Folder "prior-$lang.msi"
    ./tools/light.exe -nologo -sval -spdb -ext WixUIExtension "-cultures:$culture" -out $prior prior.wixobj
    if ($LASTEXITCODE) {throw 'fixture link'}
    Invoke-MsiCheck /i $prior "$lang-fixture-install"
    Invoke-MsiCheck /i $package "$lang-major-upgrade"
    Invoke-MsiCheck /i $prior "$lang-block-downgrade" 1603
    Remove-Item -LiteralPath $prior
    Invoke-MsiCheck /x $package "$lang-remove-upgrade"
    if (Test-Path "$install/python.exe") {throw 'upgrade removal'}
    Invoke-MsiCheck /i $package "$lang-clean-install"
    if ((Get-FileHash "$install/THIRD-PARTY-NOTICES.txt").Hash -ne (Get-FileHash 'files/THIRD-PARTY-NOTICES.txt').Hash) {throw 'notice mismatch'}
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

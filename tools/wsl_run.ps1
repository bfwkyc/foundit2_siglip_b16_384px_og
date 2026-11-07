<#
.SYNOPSIS
    WSL(Ubuntu)의 clip-app/backend/.venv 파이썬으로 스크립트 "파일"을 실행하고, 종료 코드를 그대로 돌려준다.

.DESCRIPTION
    왜 만들었나(2026-11-08 시행착오 분석): WSL 호출을 `wsl -d Ubuntu -e bash -lc "..."`에 긴 인용 문자열로 넣다가
    따옴표·`\n`이 깨지고, `... | tail`로 파이프하면 파이썬의 종료 코드가 가려지고, `source .env`로 키가 깨진 일이 있었다.
    이 도구는 셸 없이(`wsl -e`) 가상환경 파이썬을 직접 부르므로 인용이 필요 없고, 종료 코드가 그대로 나온다.
    스크립트 인자에 공백·한글이 있어도 된다. 인라인 코드(`python -c`)는 일부러 지원하지 않는다: 코드는 파일로 둔다.
    .env는 읽지 않는다(백엔드 코드가 python-dotenv로 읽는다). 값은 출력하지 않는다.

    Windows PowerShell 5.1과 PowerShell 7 모두에서 돈다(`&&`, 삼항 연산자 등을 쓰지 않는다).

.PARAMETER Script
    실행할 .py 파일. -Dir 기준 상대 경로이거나 Windows 절대 경로.
.PARAMETER ScriptArgs
    스크립트에 넘길 인자(나머지 인자 전부).
.PARAMETER Dir
    작업 폴더(기본: 이 저장소의 clip-app/backend). 여기에 .venv가 있어야 한다.
.PARAMETER Distro
    WSL 배포판 이름(기본 Ubuntu). 기본 배포판이 docker-desktop일 수 있어 항상 -d로 지정한다.
.PARAMETER Tail
    0보다 크면 출력의 마지막 N줄만 보여 준다(종료 코드는 그대로).
.PARAMETER LogFile
    지정하면 전체 출력을 이 파일에도 UTF-8로 저장한다.
.PARAMETER Isolated
    파이썬을 -I(격리 모드)로 실행한다. 믿을 수 없는 파일을 읽는 스크립트에 쓴다. 같은 폴더의 모듈을 가져오는 스크립트에는 쓰지 않는다.
.PARAMETER DryRun
    실행하지 않고 부를 명령만 보여 준다.

.EXAMPLE
    powershell -File tools\wsl_run.ps1 model_swap_compare.py --part all --out C:\임시\결과
    powershell -File tools\wsl_run.ps1 -Tail 20 test_model_swap_compare.py

종료 코드: 스크립트의 종료 코드 그대로. 이 도구 자체의 오류는 2(스크립트 없음, 작업 폴더·가상환경 없음, WSL 실행 불가).
#>
param(
    [Parameter(Mandatory = $true, Position = 0)][string]$Script,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$ScriptArgs,
    [string]$Dir = "",
    [string]$Distro = "Ubuntu",
    [int]$Tail = 0,
    [string]$LogFile = "",
    [switch]$Isolated,
    [switch]$DryRun
)

# Windows PowerShell 5.1에서는 Stop이면 `2>&1`로 받은 네이티브 프로그램의 stderr 한 줄이 곧 예외가 된다. 검사는 아래에서 직접 한다.
$ErrorActionPreference = "Continue"

# 출력(오류 메시지 포함)이 UTF-8로 나오게 한다(한글이 깨지지 않게). 끝나거나 실패하면 되돌린다.
$oldConsole = [Console]::OutputEncoding
$oldOutput = $OutputEncoding
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

function Fail([string]$Message) {
    [Console]::Error.WriteLine("wsl_run: " + $Message)
    [Console]::OutputEncoding = $oldConsole
    $global:OutputEncoding = $oldOutput
    exit 2
}

if ([string]::IsNullOrEmpty($Dir)) {
    $Dir = Join-Path (Split-Path -Parent $PSScriptRoot) "clip-app\backend"
}
if (-not (Test-Path -LiteralPath $Dir -PathType Container)) { Fail "작업 폴더가 없다: $Dir" }
$Dir = (Resolve-Path -LiteralPath $Dir).ProviderPath

if ([System.IO.Path]::IsPathRooted($Script)) { $ScriptFull = $Script } else { $ScriptFull = Join-Path $Dir $Script }
if (-not (Test-Path -LiteralPath $ScriptFull -PathType Leaf)) { Fail "스크립트 파일이 없다: $ScriptFull" }
$ScriptFull = (Resolve-Path -LiteralPath $ScriptFull).ProviderPath

if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) { Fail "wsl.exe를 찾을 수 없다" }

try {
    # 스크립트 경로를 WSL 경로로 바꾼다(wslpath). 절대 경로로 받은 파일도 같은 방식으로 부른다.
    $wslScript = & wsl.exe -d $Distro -e wslpath -a $ScriptFull
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($wslScript)) { Fail "WSL($Distro)에서 경로를 바꾸지 못했다: $ScriptFull" }
    $wslScript = ([string]$wslScript).Trim()

    & wsl.exe -d $Distro --cd $Dir -e test -x .venv/bin/python
    if ($LASTEXITCODE -ne 0) { Fail "$Dir 아래 WSL 가상환경(.venv/bin/python)을 찾지 못했다(배포판: $Distro)" }

    $pyArgs = @("-X", "utf8", "-u")
    if ($Isolated) { $pyArgs += "-I" }
    $command = @("-d", $Distro, "--cd", $Dir, "-e", "env", "PYTHONUTF8=1", "PYTHONUNBUFFERED=1", ".venv/bin/python") + $pyArgs + @($wslScript)
    # 인자가 없을 때 @($null)이 빈 인자 하나가 되지 않게 한다
    if ($ScriptArgs -and $ScriptArgs.Count -gt 0) { $command = $command + @($ScriptArgs) }

    if ($DryRun) {
        Write-Output ("wsl.exe " + ($command -join " "))
        exit 0
    }

    if ($Tail -gt 0 -or $LogFile -ne "") {
        # 모아서 처리한다. 파이프 뒤에서도 $LASTEXITCODE는 wsl.exe의 값이다(bash의 파이프와 다르다).
        $lines = @(& wsl.exe @command 2>&1 | ForEach-Object { "$_" })
        $code = $LASTEXITCODE
        if ($LogFile -ne "") {
            [System.IO.File]::WriteAllText($LogFile, (($lines -join "`n") + "`n"), (New-Object System.Text.UTF8Encoding($false)))
        }
        if ($Tail -gt 0 -and $lines.Count -gt $Tail) {
            Write-Output ("... (앞 " + ($lines.Count - $Tail) + "줄 생략)")
            $lines = $lines[($lines.Count - $Tail)..($lines.Count - 1)]
        }
        $lines | ForEach-Object { Write-Output $_ }
    }
    else {
        & wsl.exe @command
        $code = $LASTEXITCODE
    }
}
finally {
    [Console]::OutputEncoding = $oldConsole
    $OutputEncoding = $oldOutput
}
exit $code

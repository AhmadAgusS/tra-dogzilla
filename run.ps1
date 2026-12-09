<#
.SYNOPSIS
    Menjalankan simulasi DOGZILLA dan pemeriksaan proyek di Docker Desktop.
.EXAMPLE
    .\run.ps1 build
.EXAMPLE
    .\run.ps1 test
.EXAMPLE
    .\run.ps1 run use_fake_nav2:=true
.PARAMETER Command
    Pilih run (bawaan), build, test, lint, atau shell.
.PARAMETER Rest
    Argumen launch tambahan untuk run.
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('run', 'build', 'test', 'lint', 'shell')]
    [string]$Command = 'run',

    [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)

$image = 'dogzilla-agrotour:humble'
Push-Location -LiteralPath $PSScriptRoot -ErrorAction Stop
try {
    if (-not (Get-Command docker -CommandType Application -ErrorAction SilentlyContinue)) {
        [Console]::Error.WriteLine('Docker tidak ditemukan; pasang atau buka Docker Desktop')
        exit 1
    }
    docker info *> $null
    if ($LASTEXITCODE -ne 0) {
        [Console]::Error.WriteLine('Docker Desktop belum jalan')
        exit $LASTEXITCODE
    }
    if ($Command -ne 'build') {
        docker image inspect $image *> $null
        if ($LASTEXITCODE -ne 0) {
            [Console]::Error.WriteLine('Image belum ada; jalankan .\run.ps1 build dulu')
            exit $LASTEXITCODE
        }
    }

    switch ($Command) {
        'build' {
            docker build --rm -f docker/Dockerfile -t $image .
        }
        'test' {
            $checks = 'colcon test; first=$?; colcon test-result --all --verbose; result=$?; if [ $first -ne 0 ]; then exit $first; fi; exit $result'
            docker run --rm $image bash -c $checks
        }
        'lint' {
            $checks = 'ament_flake8 src; first=$?; ament_pep257 src; result=$?; if [ $first -ne 0 ]; then exit $first; fi; exit $result'
            docker run --rm $image bash -c $checks
        }
        'shell' {
            docker run --rm -it --network host --ipc host $image bash
        }
        'run' {
            if ($Rest) {
                docker run --rm -it --network host --ipc host $image ros2 launch robot_bringup full_system.launch.py @Rest
            } else {
                docker run --rm -it --network host --ipc host $image
            }
        }
    }
    exit $LASTEXITCODE
} finally {
    Pop-Location
}

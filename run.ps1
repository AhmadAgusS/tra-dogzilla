<#
.SYNOPSIS
    Menjalankan simulasi DOGZILLA dan pemeriksaan proyek di Docker Desktop.
.EXAMPLE
    .\run.ps1 build
.EXAMPLE
    .\run.ps1 test
.EXAMPLE
    .\run.ps1 run use_fake_nav2:=true
.EXAMPLE
    .\run.ps1 listen
.PARAMETER Command
    Pilih run (bawaan), build, test, lint, shell, say, listen, atau voice.
.PARAMETER Rest
    Argumen launch untuk run, nama tanaman untuk say, atau argumen voice.
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('run', 'build', 'test', 'lint', 'shell', 'say', 'listen', 'voice')]
    [string]$Command = 'run',

    [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)

$image = 'dogzilla-agrotour:humble'
Push-Location -LiteralPath $PSScriptRoot -ErrorAction Stop
try {
    if ($Command -eq 'say') {
        $target = ($Rest -join ' ').Trim()
        if (-not $target) {
            [Console]::Error.WriteLine('Isi nama tanaman atau berhenti setelah say.')
            exit 1
        }
    }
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
        'say' {
            # Keep user text out of shell syntax and Windows native-command quoting.
            $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($target))
            $publish = "import base64,json,os,sys; text=base64.b64decode(sys.argv[1]).decode(); " +
                "os.execvp('ros2',['ros2','topic','pub','--once','/target_plant'," +
                "'std_msgs/msg/String',json.dumps({'data':text})])"
            docker run --rm --network host --ipc host $image python3 -c $publish $encoded
        }
        'listen' {
            if ($env:OS -ne 'Windows_NT') {
                [Console]::Error.WriteLine('Pemutaran TTS host saat ini memerlukan Windows PowerShell.')
                exit 1
            }
            try {
                Add-Type -AssemblyName System.Speech -ErrorAction Stop
                $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
            } catch {
                [Console]::Error.WriteLine('Windows Speech tidak tersedia; jalankan dari Windows PowerShell.')
                exit 1
            }
            docker run --rm --network host --ipc host $image ros2 topic echo /robot/tts_feedback --field data |
                ForEach-Object {
                    $text = $_.ToString().Trim()
                    if ($text) {
                        Write-Host "Robot: $text"
                        $speaker.Speak($text)
                    }
                }
            $speaker.Dispose()
        }
        'voice' {
            if (-not (Get-Command python -CommandType Application -ErrorAction SilentlyContinue)) {
                [Console]::Error.WriteLine('Python host tidak ditemukan; pasang Python 3 dan dependency voice.')
                exit 1
            }
            $voicePath = Join-Path $PSScriptRoot 'src/robot_voice'
            if ($env:PYTHONPATH) {
                $env:PYTHONPATH = "$voicePath$([IO.Path]::PathSeparator)$env:PYTHONPATH"
            } else {
                $env:PYTHONPATH = $voicePath
            }
            $dbPath = Join-Path $PSScriptRoot 'src/robot_bringup/config/plants_db.example.json'
            python -m robot_voice.host_voice --plants-db $dbPath --image $image @Rest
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

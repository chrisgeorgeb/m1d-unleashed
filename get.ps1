# Installs the newest version of M1D Unleashed from a Windows computer. In PowerShell:
#     irm https://raw.githubusercontent.com/chrisgeorgeb/m1d-unleashed/main/get.ps1 | iex
# It gets the setup program, which finds your printer and asks before it changes anything.
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'     # the progress bar makes the download very slow
    $from = 'https://github.com/chrisgeorgeb/m1d-unleashed/releases/latest/download'
    if ($env:M1D_FROM) { $from = $env:M1D_FROM }
    $name = 'M1D-Unleashed-Setup.exe'
    $work = Join-Path ([IO.Path]::GetTempPath()) ('m1d-' + [Guid]::NewGuid().ToString('N'))
    try {
        if (-not [Environment]::Is64BitOperatingSystem) { throw 'This needs Windows with 64 bits.' }
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        New-Item -ItemType Directory $work | Out-Null
        Write-Host 'Downloading M1D Unleashed Setup'
        $sums = Join-Path $work 'SHA256SUMS'
        $program = Join-Path $work $name
        try {
            Invoke-WebRequest -UseBasicParsing "$from/SHA256SUMS" -OutFile $sums
            Invoke-WebRequest -UseBasicParsing "$from/$name" -OutFile $program
        } catch { throw 'The download failed. Is this computer on the internet?' }
        $line = @(Get-Content $sums | Where-Object { $_ -match ('^[0-9a-f]{64} [ *]' + [Regex]::Escape($name) + '$') })
        if ($line.Count -ne 1) { throw 'The release has no setup program.' }
        if ((Get-FileHash -Algorithm SHA256 $program).Hash -ne $line[0].Substring(0, 64)) { throw 'The download is damaged. Try again.' }
        # Windows doesn't wait for a program that can have a window, so this does
        $words = @('-text')
        if ($env:M1D_OPTIONS) { $words += $env:M1D_OPTIONS.Split(' ') }
        Start-Process -FilePath $program -ArgumentList $words -NoNewWindow -Wait
    } catch {
        Write-Host ('STOPPED, nothing was installed: ' + $_.Exception.Message)
    } finally {
        if (Test-Path $work) { Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue }
    }
}

# Local PostgreSQL security preflight commands

Preparation only. This guide contains a Docker-only Stage 1 gate followed by the Stage 3 preflight command. Documentation review does not authorize Docker operations. Stage 1 requires separate approval for read-only Docker metadata inspection and makes no PostgreSQL connection. Stage 3 may run only after Stage 2 identity-only rotation succeeds, the new password is verified, and the user separately approves this exact read-only preflight. Use the new password only; never use the previously exposed credential for catalog inspection. Stage 2 must not run this full preflight. The inspection connection is the low-privilege local `gymos_dev` login. Never substitute `gymos_migrator`, `service_role`, or another administrative identity to work around catalog visibility.

## Preconditions

- Stage 1 must freshly verify the local Docker context, full container ID, image/health, loopback mapping, current IP, `PGDATA`, volume, and mount layout. Historical ID/IP values previously documented are not current proof. The current Docker target remains unverified until fresh Stage 1 evidence is available and reviewed.
- Stage 2 identity-only rotation must have completed successfully, including authentication with the new password and the repeated identity query. This Stage 3 connection uses the new password only.
- Obtain separate explicit approval for Stage 3 before connecting. Approval for Stage 1 or Stage 2 does not authorize the full preflight.
- The Docker gate displays the current ID/IP. In Stage 1 mode, confirm those displayed values and stop after the gate. In Stage 3 mode, compare the displayed values with the Stage 1 reviewed record and enter the Stage 1 values when prompted; the gate stops if they differ. Do not use historical values. No `.env` or application/test configuration update is implied.
- The application test safety guard separately pins host `127.0.0.1`, port `54329`, and database `gymos_test`; this manual preflight gate compares live Docker metadata with the current Stage 1 values entered by the operator.
- A failing or unavailable check is a hard stop. Do not start, stop, restart, recreate, or modify containers, volumes, or database settings.

## Stage 1 Docker metadata gate — stop before psql

Run the first block alone for separately approved Stage 1 metadata verification. It ends without connecting to PostgreSQL; stop after it. For Stage 3, only after Stage 2 succeeds and Stage 3 receives its own approval, rerun this Docker gate in the same PowerShell session immediately before the database command, then continue to the second block. The first `docker inspect` template requests only the ID, name, image, running/health status, a Boolean check of the process entrypoint/arguments, port mapping, network addresses, and mount metadata. It does not request `.Config.Env` or raw process arguments. A separate template emits only `PGDATA`. The port validator examines every entry in Docker's `NetworkSettings.Ports`, counts every non-empty host binding, and passes only when there is exactly one published binding: `5432/tcp` to `127.0.0.1:54329`. Any additional published container port, additional binding, missing PostgreSQL binding, non-loopback address, or malformed binding fails closed. Its six in-memory cases cover the approved binding, an extra published port, multiple PostgreSQL bindings, non-loopback publication, a missing binding, and a malformed binding missing `HostPort`; those cases do not call Docker or PostgreSQL.

~~~powershell
$ErrorActionPreference = 'Stop'

function Test-ApprovedPublishedPortBindings {
    param([Parameter(Mandatory = $true)][object]$PortMap)

    if ($null -eq $PortMap -or $PortMap -isnot [System.Management.Automation.PSCustomObject]) {
        return $false
    }

    $portEntries = @($PortMap.PSObject.Properties)
    if ($portEntries.Count -eq 0) { return $false }

    $publishedBindings = @()
    foreach ($portEntry in $portEntries) {
        if ($null -eq $portEntry.Value) { continue }

        $bindings = @($portEntry.Value)
        if ($bindings.Count -eq 0) { continue }

        foreach ($binding in $bindings) {
            if ($null -eq $binding) { return $false }
            $propertyNames = @($binding.PSObject.Properties | ForEach-Object { $_.Name })
            if ('HostIp' -notin $propertyNames -or 'HostPort' -notin $propertyNames) {
                return $false
            }

            $hostIp = [string]$binding.HostIp
            $hostPort = [string]$binding.HostPort
            if ([string]::IsNullOrWhiteSpace($hostIp) -or [string]::IsNullOrWhiteSpace($hostPort)) {
                return $false
            }

            $publishedBindings += [pscustomobject]@{
                ContainerPort = [string]$portEntry.Name
                HostIp = $hostIp
                HostPort = $hostPort
            }
        }
    }

    return ($publishedBindings.Count -eq 1 -and
        $publishedBindings[0].ContainerPort -ceq '5432/tcp' -and
        $publishedBindings[0].HostIp -ceq '127.0.0.1' -and
        $publishedBindings[0].HostPort -ceq '54329')
}

$portBindingTestCases = @(
    [pscustomobject]@{
        Name = 'approved single PostgreSQL loopback binding'
        PortMap = [pscustomobject]@{
            '5432/tcp' = @([pscustomobject]@{ HostIp = '127.0.0.1'; HostPort = '54329' })
            '8080/tcp' = $null
        }
        Expected = $true
    },
    [pscustomobject]@{
        Name = 'additional published container port'
        PortMap = [pscustomobject]@{
            '5432/tcp' = @([pscustomobject]@{ HostIp = '127.0.0.1'; HostPort = '54329' })
            '8080/tcp' = @([pscustomobject]@{ HostIp = '127.0.0.1'; HostPort = '8080' })
        }
        Expected = $false
    },
    [pscustomobject]@{
        Name = 'multiple PostgreSQL bindings'
        PortMap = [pscustomobject]@{
            '5432/tcp' = @(
                [pscustomobject]@{ HostIp = '127.0.0.1'; HostPort = '54329' },
                [pscustomobject]@{ HostIp = '127.0.0.1'; HostPort = '54330' }
            )
        }
        Expected = $false
    },
    [pscustomobject]@{
        Name = 'PostgreSQL published on a non-loopback interface'
        PortMap = [pscustomobject]@{
            '5432/tcp' = @([pscustomobject]@{ HostIp = '0.0.0.0'; HostPort = '54329' })
        }
        Expected = $false
    },
    [pscustomobject]@{
        Name = 'missing PostgreSQL binding'
        PortMap = [pscustomobject]@{ '5432/tcp' = $null }
        Expected = $false
    },
    [pscustomobject]@{
        Name = 'malformed PostgreSQL binding missing HostPort'
        PortMap = [pscustomobject]@{
            '5432/tcp' = @([pscustomobject]@{ HostIp = '127.0.0.1' })
        }
        Expected = $false
    }
)

foreach ($testCase in $portBindingTestCases) {
    $actual = Test-ApprovedPublishedPortBindings -PortMap $testCase.PortMap
    if ($actual -ne $testCase.Expected) {
        throw ('Port-binding validator self-test failed: ' + $testCase.Name)
    }
}

$portBindingTestCasesPassed = $portBindingTestCases.Count

$blockedLibpqNames = @(
    'PGHOST', 'PGHOSTADDR', 'PGPORT', 'PGDATABASE', 'PGUSER', 'PGPASSWORD',
    'PGPASSFILE', 'PGSERVICE', 'PGSERVICEFILE', 'PGOPTIONS', 'PGTARGETSESSIONATTRS',
    'PGSSLMODE', 'PGSSLROOTCERT', 'PGSSLCERT', 'PGSSLKEY', 'PGSSLCRL',
    'PGSSLCRLDIR', 'PGCHANNELBINDING', 'PGCONNECT_TIMEOUT', 'PGREQUIREAUTH',
    'PGGSSENCMODE', 'PGAPPNAME'
)
$setLibpqNames = @($blockedLibpqNames | Where-Object { Test-Path "Env:$_" })
if ($setLibpqNames.Count -gt 0) {
    throw ('STOP — libpq override variable names are present; report names only and do not clear or modify them in this session: ' + ($setLibpqNames -join ', '))
}
$blockedDockerNames = @('DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_TLS_VERIFY', 'DOCKER_CERT_PATH', 'DOCKER_CONFIG')
$setDockerNames = @($blockedDockerNames | Where-Object { Test-Path "Env:$_" })
if ($setDockerNames.Count -gt 0) {
    throw ('STOP — Docker endpoint override variable names are present; report names only and do not clear or modify them in this session: ' + ($setDockerNames -join ', '))
}

$dockerApps = @(Get-Command docker.exe -CommandType Application -All -ErrorAction SilentlyContinue)
if ($dockerApps.Count -ne 1) { throw 'Resolve exactly one docker.exe application; no database connection was attempted.' }
$dockerExe = $dockerApps[0].Source
$dockerContext = & $dockerExe context show 2>$null
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace([string]$dockerContext)) {
    throw 'Could not identify the Docker context; no database connection was attempted.'
}
$dockerEndpoint = & $dockerExe context inspect $dockerContext --format '{{.Endpoints.docker.Host}}' 2>$null
if ($LASTEXITCODE -ne 0 -or $dockerEndpoint -notin @('npipe:////./pipe/docker_engine', 'npipe:////./pipe/dockerDesktopLinuxEngine')) {
    throw 'Docker context is not one of the reviewed local Windows named-pipe endpoints; stop.'
}

$template = '{{.Id}}|{{.Name}}|{{.Config.Image}}|{{.State.Running}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}no-healthcheck{{end}}|{{and (or (eq .Path "docker-entrypoint.sh") (eq .Path "/usr/local/bin/docker-entrypoint.sh")) (eq (len .Args) 1) (eq (index .Args 0) "postgres")}}|{{json .NetworkSettings.Ports}}|{{json .NetworkSettings.Networks}}|{{json .Mounts}}'
$raw = & $dockerExe --context $dockerContext inspect --type container --format $template gymos-dev-postgres 2>$null
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace([string]$raw)) {
    throw 'Docker inspect failed; no database connection was attempted.'
}
try {
    $parts = ([string]$raw) -split '\|', 9
    if ($parts.Count -ne 9) { throw 'bad shape' }
    $ports = $parts[6] | ConvertFrom-Json -ErrorAction Stop
    $networks = $parts[7] | ConvertFrom-Json -ErrorAction Stop
    $mounts = @($parts[8] | ConvertFrom-Json -ErrorAction Stop)
} catch {
    throw 'Docker metadata shape was invalid; raw metadata was withheld and no database connection was attempted.'
}

if ($parts[1] -cne '/gymos-dev-postgres' -or
    $parts[2] -cne 'postgres:16' -or $parts[3] -cne 'true' -or
    $parts[4] -cne 'healthy' -or $parts[5] -cne 'true') {
    throw 'Container ID, name, image, running/health state, or process command differs; stop.'
}

if (-not (Test-ApprovedPublishedPortBindings -PortMap $ports)) {
    throw 'STOP — published container-port bindings must be exactly one entry: 5432/tcp -> 127.0.0.1:54329. Additional ports or bindings, a missing binding, a non-loopback address, or malformed binding data are refused.'
}

$containerIps = @(
    $networks.PSObject.Properties |
        ForEach-Object { [string]$_.Value.IPAddress } |
        Where-Object { -not [string]::IsNullOrWhiteSpace($_) }
)
if ($containerIps.Count -ne 1) {
    throw 'Expected exactly one current container IP; stop for review.'
}
$workflowStage = Read-Host 'Enter 1 for Stage 1 metadata review, or 3 for Stage 3 target recheck'
if ($workflowStage -notin @('1', '3')) {
    throw 'Select Stage 1 or Stage 3 explicitly; stop.'
}
Write-Output ('Current container ID for review: ' + $parts[0])
Write-Output ('Current container IP for review: ' + $containerIps[0])
if ($workflowStage -eq '1') {
    $approvedId = Read-Host 'Confirm the full container ID displayed above and record it for Stage 1 review'
    $approvedIp = Read-Host 'Confirm the container IP displayed above and record it for Stage 1 review'
} else {
    $approvedId = Read-Host 'Enter the full container ID from the Stage 1 reviewed record'
    $approvedIp = Read-Host 'Enter the container IP from the Stage 1 reviewed record'
}
if ([string]::IsNullOrWhiteSpace($approvedId) -or $approvedId -notmatch '^[0-9a-fA-F]{64}$' -or $parts[0] -ine $approvedId) {
    throw 'The full current container ID was not confirmed; stop.'
}
if ([string]::IsNullOrWhiteSpace($approvedIp) -or $approvedIp -notmatch '^\d{1,3}(\.\d{1,3}){3}$' -or $containerIps[0] -cne $approvedIp) {
    throw 'The current Stage 1 container IP was not confirmed; stop.'
}

$pgdataLines = @(& $dockerExe --context $dockerContext inspect --type container --format '{{range .Config.Env}}{{if eq (printf "%.7s" .) "PGDATA="}}{{println .}}{{end}}{{end}}' gymos-dev-postgres 2>$null)
if ($LASTEXITCODE -ne 0) { throw 'Could not inspect PGDATA without reading other environment entries; stop.' }
$pgdataEntries = @($pgdataLines | Where-Object { $_ -match '^PGDATA=' })
if ($pgdataEntries.Count -ne 1) { throw 'PGDATA was not exposed exactly once by the filtered inspection; stop without guessing a default.' }
$pgdata = $pgdataEntries[0].Substring(7)
if ([string]::IsNullOrWhiteSpace($pgdata) -or -not $pgdata.StartsWith('/')) {
    throw 'PGDATA is missing or is not an absolute container path; stop.'
}
$dataPath = $pgdata.TrimEnd('/')
if ([string]::IsNullOrEmpty($dataPath)) { $dataPath = '/' }

$overlappingMounts = @()
foreach ($mount in $mounts) {
    $mountPath = ([string]$mount.Destination).TrimEnd('/')
    if ([string]::IsNullOrEmpty($mountPath)) { $mountPath = '/' }
    $overlapsData = ($mountPath -eq $dataPath) -or
        ($mountPath -eq '/' -and $dataPath.StartsWith('/')) -or
        ($dataPath -eq '/' -and $mountPath.StartsWith('/')) -or
        $dataPath.StartsWith($mountPath.TrimEnd('/') + '/') -or
        $mountPath.StartsWith($dataPath.TrimEnd('/') + '/')
    if ($overlapsData) { $overlappingMounts += $mount }
}
if ($overlappingMounts.Count -ne 1 -or $overlappingMounts[0].Type -cne 'volume' -or
    $overlappingMounts[0].Name -cne 'gymos-dev-pgdata' -or
    $overlappingMounts[0].Destination -cne $pgdata -or $overlappingMounts[0].RW -ne $true) {
    throw 'The actual PGDATA path is not backed by exactly the expected writable named volume, or another mount overlaps it; stop.'
}

$volumeRaw = & $dockerExe --context $dockerContext volume inspect --format '{{.Name}}|{{.Driver}}|{{.Scope}}' gymos-dev-pgdata 2>$null
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace([string]$volumeRaw)) {
    throw 'Could not verify the expected Docker volume metadata; stop.'
}
$volumeParts = ([string]$volumeRaw) -split '\|', 3
if ($volumeParts.Count -ne 3 -or $volumeParts[0] -cne 'gymos-dev-pgdata' -or
    $volumeParts[1] -cne 'local' -or $volumeParts[2] -cne 'local') {
    throw 'The PostgreSQL data volume is not the expected local Docker named volume; stop.'
}

Write-Output 'Docker metadata gate passed. No database connection was made.'
Write-Output ('Pure port-binding cases passed: ' + $portBindingTestCasesPassed)
if ($workflowStage -eq '1') {
    Write-Output 'Stage 1 complete. Stop here; this mode does not authorize or perform a PostgreSQL connection.'
} else {
    Write-Output 'Stage 3 target recheck passed. Continue only with separate Stage 3 approval and after Stage 2 success.'
}
Write-Output ('Verified container ID: ' + $parts[0])
Write-Output ('Verified container IP: ' + $containerIps[0])
Write-Output ('Verified data directory and volume: ' + $pgdata + ' / gymos-dev-pgdata')
~~~

The gate fails if Docker endpoint overrides are set, the Docker command is shadowed, the context is not a reviewed local named pipe, the expected health check is absent, the command is overridden, PGDATA is unavailable, the IP changes, the port is bound to a non-loopback address, or any additional mount overlaps PGDATA. It does not start, stop, recreate, or modify a container or volume.

## Stage 3 read-only database preflight — separate approval required

Only after Stage 2 succeeds, the new password is verified, this Stage 3 action is separately approved, and the freshly rerun Docker gate passes, run in the same PowerShell window. Enter the new password at the hidden prompt; do not use the previously exposed password. The SQL file starts a read-only transaction, sets a five-second statement timeout, verifies database, login, server address/port/version, transaction read-only state, low-privilege login attributes, absence of role memberships, and that `gymos_dev` owns neither the database nor protected GymOS tables before catalog inspection. A mismatch rolls back and exits nonzero. The final statement rolls back the read-only transaction.

~~~powershell
if ($workflowStage -cne '3') {
    throw 'This is the Stage 3 database block. A Stage 1 run must stop without connecting.'
}
$expectedContainerIps = $containerIps -join ','
$psqlApps = @(Get-Command psql.exe -CommandType Application -All -ErrorAction SilentlyContinue)
if ($psqlApps.Count -ne 1) { throw 'Resolve exactly one psql.exe application; no database connection was attempted.' }
$psqlExe = $psqlApps[0].Source
$psqlVersion = & $psqlExe --version 2>$null
if ($LASTEXITCODE -ne 0 -or $psqlVersion -notmatch '^psql \(PostgreSQL\) 16\.') {
    throw 'The resolved psql application is not PostgreSQL 16; no database connection was attempted.'
}
& $psqlExe -X -v ON_ERROR_STOP=1 -v "expected_container_ips=$expectedContainerIps" -W -h 127.0.0.1 -p 54329 -U gymos_dev -d gymos_test -f backend/scripts/local_security_preflight.sql
if ($LASTEXITCODE -ne 0) {
    throw 'Preflight stopped or failed. psql closes the connection, rolling back its read-only transaction.'
}
~~~

The SQL emits catalog findings; a zero process exit means the identity guard passed and the inspection statements completed, **not** that every reported role, policy, grant, owner, or constraint matched and **not** that RLS or Gym A/Gym B isolation is correct. Stage 4 requires independent human review of every result set, including privilege-matrix mismatches and explicit `UNKNOWN` labels. If `gymos_dev` cannot inspect a required catalog, stop and record that limitation; do not escalate privileges. Do not treat the `gymos_migrator` identity as an inspection login.

The script does not read member or financial rows, password-hash values, signing-key values, or application records. It does not establish that existing row data will satisfy C3 composite constraints; that requires a separately reviewed compatibility assessment. Stage 5 migrations, pytest, application startup, configuration changes, and deployment each require their own explicit approval. Approval for Stage 3 does not authorize Stage 5. Documentation review does not authorize Docker operations, and no approval has been granted by this guide.

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$py = if ($env:BENCHMARK_PYTHON) { $env:BENCHMARK_PYTHON } else { 'python' }
$model = $env:BENCHMARK_E5_MODEL_PATH
$reranker = $env:BENCHMARK_RERANK_MODEL_PATH
if (-not $env:SUPABASE_URL) { $env:SUPABASE_URL = Read-Host 'Supabase project URL (https://PROJECT_REF.supabase.co)' }
if (-not $model -or -not $reranker) { throw 'Set BENCHMARK_E5_MODEL_PATH and BENCHMARK_RERANK_MODEL_PATH to local checkpoint directories' }
$pythonCommand = Get-Command $py -ErrorAction SilentlyContinue
if (-not $pythonCommand -and -not (Test-Path -LiteralPath $py)) { throw "Python not found: $py" }
foreach ($path in @($model,$reranker)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing local dependency: $path" }
}
if (-not $env:SUPABASE_SERVICE_ROLE_KEY) {
    $secret = Read-Host 'Supabase service_role key (hidden)' -AsSecureString
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try { $env:SUPABASE_SERVICE_ROLE_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}
& $py content_bench.py check
if ($LASTEXITCODE -ne 0) { throw 'Dataset check failed' }
& $py diagnose_connection.py
$diagnostic = Get-Content -Raw connection-diagnostic.json | ConvertFrom-Json
if ($diagnostic.status -ne 'OK' -or -not $diagnostic.valid_supabase_url -or -not $diagnostic.expected_project -or $diagnostic.sparse_index_status -ne 'READY') { throw 'Connection or sparse index check failed' }
$runDir = 'runs\reranking-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
Write-Host "Running four variants on 30 questions: $runDir"
Write-Host 'Snapshot export and model startup may take several minutes.'
& $py content_bench.py run --config config.json --model $model --rerank-model $reranker --out $runDir
if ($LASTEXITCODE -ne 0 -or -not (Test-Path "$runDir\snapshot.after.json")) { throw "Run incomplete; inspect $runDir" }
& $py content_bench.py score --run-dir $runDir --out "$runDir\report.official.json" --official
if ($LASTEXITCODE -ne 0) { throw 'Official score refused; inspect provisional report and unresolved data.' }
Write-Host "Completed: $runDir\report.official.md"

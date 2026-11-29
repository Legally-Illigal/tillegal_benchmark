$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$py = if ($env:BENCHMARK_PYTHON) { $env:BENCHMARK_PYTHON } else { 'python' }
$model = if ($env:BENCHMARK_E5_MODEL_PATH) { $env:BENCHMARK_E5_MODEL_PATH } else { Join-Path $PSScriptRoot 'models\e5-small' }
$reranker = if ($env:BENCHMARK_RERANK_MODEL_PATH) { $env:BENCHMARK_RERANK_MODEL_PATH } else { Join-Path $PSScriptRoot 'models\mmarco-mMiniLMv2-L12-H384-v1' }
if (-not $env:SUPABASE_URL) { $env:SUPABASE_URL = Read-Host 'Supabase project URL (https://PROJECT_REF.supabase.co)' }
$pythonCommand = Get-Command $py -ErrorAction SilentlyContinue
if (-not $pythonCommand -and -not (Test-Path -LiteralPath $py)) { throw "Python not found: $py" }
if (-not $env:BENCHMARK_E5_MODEL_PATH -and -not $env:BENCHMARK_RERANK_MODEL_PATH -and
    ((-not (Test-Path -LiteralPath $model)) -or (-not (Test-Path -LiteralPath $reranker)))) {
    & $py prepare_models.py
    if ($LASTEXITCODE -ne 0) { throw 'Model download failed' }
}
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

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$py = 'D:\Trang\TilLegal (Legal AI)\tillegal-ai\.venv\Scripts\python.exe'
$model = 'C:\Users\THINKBOOK\.cache\huggingface\hub\models--intfloat--multilingual-e5-small\snapshots\614241f622f53c4eeff9890bdc4f31cfecc418b3'
$reranker = Join-Path $PSScriptRoot 'models\mmarco-mMiniLMv2-L12-H384-v1'
foreach ($path in @($py,$model,$reranker)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing local dependency: $path" }
}
if (-not $env:SUPABASE_URL) { $env:SUPABASE_URL = 'https://womfcryezvntkpdxmird.supabase.co' }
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
if ($diagnostic.status -ne 'OK' -or -not $diagnostic.expected_project) { throw 'Connection check failed' }
$runDir = 'runs\reranking-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
Write-Host "Running four variants on 30 questions: $runDir"
Write-Host 'Snapshot export and model startup may take several minutes.'
& $py content_bench.py run --config config.json --model $model --rerank-model $reranker --out $runDir
if ($LASTEXITCODE -ne 0 -or -not (Test-Path "$runDir\snapshot.after.json")) { throw "Run incomplete; inspect $runDir" }
& $py content_bench.py score --run-dir $runDir --out "$runDir\report.official.json" --official
if ($LASTEXITCODE -ne 0) { throw 'Official score refused; inspect provisional report and unresolved data.' }
Write-Host "Completed: $runDir\report.official.md"

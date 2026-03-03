param(
    [Parameter(Mandatory = $true)]
    [string]$Region,

    [Parameter(Mandatory = $false)]
    [string]$Tag = "3",

    [Parameter(Mandatory = $false)]
    [string]$AccountId
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

if (-not $AccountId) {
    $AccountId = (aws sts get-caller-identity --query Account --output text).Trim()
}

if (-not $AccountId) {
    throw "Could not resolve AWS account id. Pass -AccountId explicitly."
}

$registry = "$AccountId.dkr.ecr.$Region.amazonaws.com"

$lambdas = @(
    @{ Name = "splitter"; Folder = "splitter"; Param = "SplitterImage" },
    @{ Name = "postprocess"; Folder = "postprocess"; Param = "PostProcessorImage" },
    @{ Name = "create-job-lambda"; Folder = "create-job-lambda"; Param = "CreateJobFunctionImage" },
    @{ Name = "start-job-lambda"; Folder = "start-job-lambda"; Param = "StartJobFunctionImage" },
    @{ Name = "get-job-status-lambda"; Folder = "get-job-status-lambda"; Param = "GetJobStatusFunctionImage" },
    @{ Name = "get-job-result-lambda"; Folder = "get-job-result-lambda"; Param = "GetJobResultFunctionImage" },
    @{ Name = "textract-worker-lambda"; Folder = "textract-worker-lambda"; Param = "TextractWorkerFunctionImage" }
)

Write-Host "Logging into ECR registry $registry..."
aws ecr get-login-password --region $Region | docker login --username AWS --password-stdin $registry

$published = @()

foreach ($lambda in $lambdas) {
    $repoName = $lambda.Name
    $folder = Join-Path $repoRoot $lambda.Folder
    $dockerfile = Join-Path $folder "Dockerfile"

    if (-not (Test-Path $dockerfile)) {
        throw "Missing Dockerfile: $dockerfile"
    }

    Write-Host ""
    Write-Host "Ensuring ECR repository exists: $repoName"
    aws ecr describe-repositories --region $Region --repository-names $repoName 1>$null 2>$null
    if ($LASTEXITCODE -ne 0) {
        aws ecr create-repository --region $Region --repository-name $repoName 1>$null
    }

    $localTag = "$repoName`:$Tag"
    $remoteUri = "$registry/$repoName`:$Tag"

    Write-Host "Building image: $localTag"
    docker build -t $localTag -f $dockerfile .

    Write-Host "Tagging image: $remoteUri"
    docker tag $localTag $remoteUri

    Write-Host "Pushing image: $remoteUri"
    docker push $remoteUri

    $published += [PSCustomObject]@{
        Param = $lambda.Param
        Image = $remoteUri
    }
}

Write-Host ""
Write-Host "Published Lambda images:"
$published | Format-Table -AutoSize

Write-Host ""
Write-Host "CloudFormation parameter overrides:"
foreach ($item in $published) {
    Write-Host "  $($item.Param)=$($item.Image)"
}

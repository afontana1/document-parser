param(
    [Parameter(Mandatory = $true)]
    [string]$Region,

    [Parameter(Mandatory = $true)]
    [string]$StackName
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Write-Host "Checking stack: $StackName ($Region)"
$status = aws cloudformation describe-stacks `
    --region $Region `
    --stack-name $StackName `
    --query "Stacks[0].StackStatus" `
    --output text 2>$null

if ($LASTEXITCODE -ne 0 -or -not $status) {
    throw "Stack '$StackName' not found in region '$Region'."
}

Write-Host "Current status: $status"
Write-Host "Deleting stack: $StackName"
aws cloudformation delete-stack --region $Region --stack-name $StackName
if ($LASTEXITCODE -ne 0) {
    throw "DeleteStack call failed for '$StackName'."
}

Write-Host "Waiting for delete to complete..."
aws cloudformation wait stack-delete-complete --region $Region --stack-name $StackName
if ($LASTEXITCODE -ne 0) {
    throw "Stack delete did not complete successfully. Check DELETE_FAILED events."
}

Write-Host "Stack deleted: $StackName"

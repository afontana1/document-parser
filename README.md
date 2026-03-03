# Document Parser Platform (AWS)

This repo deploys an async document parsing pipeline on AWS using:
- API Gateway + Lambda for job APIs
- S3 for input/output
- DynamoDB for job state
- Step Functions for orchestration
- ECS Fargate tasks for `splitter` and `postprocess`
- Lambda Textract worker for extraction
- Amazon Textract for OCR + table/forms extraction
- ECR for all container images

## Prerequisites

1. Docker Desktop running
2. AWS CLI v2 installed
3. AWS credentials configured (`aws configure`)
4. IAM permissions required for deploy/build/push

For IAM details, see [iam.md](C:\Users\ajfon\Documents\Classes\projects\document-parser\iam.md).

## 1) Set environment variables (Windows CMD)

```bat
set AWS_REGION=us-west-2
for /f "delims=" %i in ('aws sts get-caller-identity --query Account --output text') do set AWS_ACCOUNT_ID=%i
set IMAGE_TAG=1 #Increment for newer versions!
set STACK_NAME=document-parser-prod
set PROJECT_NAME=document-parser
set ENVIRONMENT=prod
set FRONTEND_ORIGIN=https://your-frontend-domain.com
```

## 2) Create all required ECR repositories (one-time)

```bat
aws ecr create-repository --region %AWS_REGION% --repository-name splitter
aws ecr create-repository --region %AWS_REGION% --repository-name postprocess
aws ecr create-repository --region %AWS_REGION% --repository-name create-job-lambda
aws ecr create-repository --region %AWS_REGION% --repository-name start-job-lambda
aws ecr create-repository --region %AWS_REGION% --repository-name get-job-status-lambda
aws ecr create-repository --region %AWS_REGION% --repository-name get-job-result-lambda
aws ecr create-repository --region %AWS_REGION% --repository-name textract-worker-lambda
```

If repos already exist, AWS returns an error for that repo; you can ignore it.

## 3) Login Docker to ECR

```bat
aws ecr get-login-password --region %AWS_REGION% | docker login --username AWS --password-stdin %AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com
```

## 4) Build and push ECS container images

From repo root:

```bat
docker build -t splitter:%IMAGE_TAG% -f splitter\Dockerfile .
docker tag splitter:%IMAGE_TAG% %AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/splitter:%IMAGE_TAG%
docker push %AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/splitter:%IMAGE_TAG%

docker build -t postprocess:%IMAGE_TAG% -f postprocess\Dockerfile .
docker tag postprocess:%IMAGE_TAG% %AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/postprocess:%IMAGE_TAG%
docker push %AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/postprocess:%IMAGE_TAG%
```

## 5) Build and push Lambda container images

Use the script wrapper:

```bat
scripts\push-lambda-images.cmd -Region %AWS_REGION% -Tag %IMAGE_TAG%
```

Equivalent PowerShell script:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\push-lambda-images.ps1 -Region us-west-2 -Tag 1
```

## 6) Choose networking inputs for ECS tasks

You need:
- `VpcId`
- `PrivateSubnetIds` (comma-separated)
- `SecurityGroupId`

Find values:

```bat
aws ec2 describe-vpcs --region %AWS_REGION% --query "Vpcs[*].[VpcId,Tags[?Key=='Name']|[0].Value,CidrBlock]" --output table
set VPC_ID=vpc-xxxxxxxx

aws ec2 describe-subnets --region %AWS_REGION% --filters Name=vpc-id,Values=%VPC_ID% --query "Subnets[*].[SubnetId,AvailabilityZone,MapPublicIpOnLaunch]" --output table
set SUBNETS=subnet-aaaaaaa,subnet-bbbbbbb

aws ec2 describe-security-groups --region %AWS_REGION% --filters Name=vpc-id,Values=%VPC_ID% --query "SecurityGroups[*].[GroupId,GroupName,Description]" --output table
set SG_ID=sg-xxxxxxxx
```

Note: private subnets need outbound access (NAT or VPC endpoints) so ECS tasks can reach S3/DynamoDB/Textract.

## 7) Create CloudFormation artifacts bucket

```bat
set CFN_BUCKET=document-parser-cfn-%AWS_ACCOUNT_ID%-%RANDOM%
aws s3api create-bucket --bucket %CFN_BUCKET% --region %AWS_REGION% --create-bucket-configuration LocationConstraint=%AWS_REGION%
aws s3api put-public-access-block --bucket %CFN_BUCKET% --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-encryption --bucket %CFN_BUCKET% --server-side-encryption-configuration "{\"Rules\":[{\"ApplyServerSideEncryptionByDefault\":{\"SSEAlgorithm\":\"AES256\"}}]}"
```

## 8) Migration note (important)

If you already deployed older `Zip` Job API Lambdas with the same names, migration to `Image` package type can require replacement.

Safest path:
1. Delete existing stack
2. Deploy fresh with image parameters

Delete stack script:

```bat
scripts\delete-stack.cmd -Region %AWS_REGION% -StackName %STACK_NAME%
```

## 9) Deploy CloudFormation stack

```bat
aws cloudformation deploy ^
  --region %AWS_REGION% ^
  --stack-name %STACK_NAME% ^
  --template-file doc-parsing-platform.yml ^
  --s3-bucket %CFN_BUCKET% ^
  --capabilities CAPABILITY_NAMED_IAM ^
  --parameter-overrides ^
    ProjectName=%PROJECT_NAME% ^
    Environment=%ENVIRONMENT% ^
    VpcId=%VPC_ID% ^
    PrivateSubnetIds=%SUBNETS% ^
    SecurityGroupId=%SG_ID% ^
    SplitterImage=%AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/splitter:%IMAGE_TAG% ^
    PostProcessorImage=%AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/postprocess:%IMAGE_TAG% ^
    CreateJobFunctionImage=%AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/create-job-lambda:%IMAGE_TAG% ^
    StartJobFunctionImage=%AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/start-job-lambda:%IMAGE_TAG% ^
    GetJobStatusFunctionImage=%AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/get-job-status-lambda:%IMAGE_TAG% ^
    GetJobResultFunctionImage=%AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/get-job-result-lambda:%IMAGE_TAG% ^
    TextractWorkerFunctionImage=%AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com/textract-worker-lambda:%IMAGE_TAG% ^
    FrontendOrigin=%FRONTEND_ORIGIN%
```

- deleting stack

```bat
aws cloudformation delete-stack ^
     --region us-west-2 ^
     --stack-name document-parser-prod ^
     --retain-resources RawBucket ^
     && aws cloudformation wait stack-delete-complete ^
     --region us-west-2 ^
     --stack-name document-parser-prod
```

Get outputs:

```bat
aws cloudformation describe-stacks --region %AWS_REGION% --stack-name %STACK_NAME% --query "Stacks[0].Outputs" --output table
```

Use `ApiBaseUrl` from outputs.

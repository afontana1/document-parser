@echo off
setlocal

set STACK_NAME=document-parser-prod
set PROJECT_NAME=document-parser
set ENVIRONMENT=prod
set FRONTEND_ORIGIN=https://your-frontend-domain.com
set IMAGE_TAG=3
set ECR_REGISTRY=%AWS_ACCOUNT_ID%.dkr.ecr.%AWS_REGION%.amazonaws.com
set POSTPROCESS_TIMEOUT_SECONDS=900

set SPLITTER_IMAGE=%ECR_REGISTRY%/splitter:%IMAGE_TAG%
set POSTPROCESS_IMAGE=%ECR_REGISTRY%/postprocess:%IMAGE_TAG%
set CREATE_JOB_IMAGE=%ECR_REGISTRY%/create-job-lambda:%IMAGE_TAG%
set START_JOB_IMAGE=%ECR_REGISTRY%/start-job-lambda:%IMAGE_TAG%
set GET_JOB_STATUS_IMAGE=%ECR_REGISTRY%/get-job-status-lambda:%IMAGE_TAG%
set GET_JOB_RESULT_IMAGE=%ECR_REGISTRY%/get-job-result-lambda:%IMAGE_TAG%
set TEXTRACT_WORKER_IMAGE=%ECR_REGISTRY%/textract-worker-lambda:%IMAGE_TAG%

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
    SplitterImage=%SPLITTER_IMAGE% ^
    PostProcessorImage=%POSTPROCESS_IMAGE% ^
    CreateJobFunctionImage=%CREATE_JOB_IMAGE% ^
    StartJobFunctionImage=%START_JOB_IMAGE% ^
    GetJobStatusFunctionImage=%GET_JOB_STATUS_IMAGE% ^
    GetJobResultFunctionImage=%GET_JOB_RESULT_IMAGE% ^
    TextractWorkerFunctionImage=%TEXTRACT_WORKER_IMAGE% ^
    PostprocessTimeoutSeconds=%POSTPROCESS_TIMEOUT_SECONDS% ^
    FrontendOrigin=%FRONTEND_ORIGIN%

endlocal

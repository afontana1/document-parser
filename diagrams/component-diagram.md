```plantuml
@startuml
skinparam componentStyle rectangle

component "Frontend\n(Web/Mobile)" as FE
component "Offline Producer\n(Batch/ETL)" as OP

component "API Gateway" as APIGW
component "Job API\n(Lambda)" as JOBAPI
database "DynamoDB\nDocumentJobs" as DDB

cloud "S3 Raw Bucket" as S3RAW
cloud "S3 Parsed Bucket\n(raw textract json)" as S3PARSED
cloud "S3 Parsed Final Bucket" as S3FINAL

component "Step Functions\nOrchestrator" as SFN
component "Textract Worker\nLambda" as TXW
component "Textract\nAsync API" as TEXTRACT
component "Splitter\nLambda" as SPLIT
component "Post-Processor\nLambda" as POST

component "CloudWatch Logs/Metrics" as CW

FE --> APIGW : HTTPS
OP --> APIGW : HTTPS

APIGW --> JOBAPI : invoke
JOBAPI --> DDB : create/update/read job
JOBAPI --> S3RAW : presigned PUT / validate input
JOBAPI --> SFN : start execution

SFN --> SPLIT : invoke (if needed)
SPLIT --> S3RAW : write parts/*

SFN --> TXW : map invoke per part (parallel)
TXW --> TEXTRACT : StartDocumentAnalysis\nGetDocumentAnalysis (poll)
TXW --> S3PARSED : write part-xxxx.json

SFN --> POST : invoke (merge+normalize)
POST --> S3PARSED : read raw textract json
POST --> S3FINAL : output/document.json
POST --> DDB : set SUCCEEDED/FAILED

JOBAPI --> DDB : read status/result pointer
JOBAPI --> S3FINAL : presigned GET (result)

JOBAPI --> CW
SFN --> CW
SPLIT --> CW
TXW --> CW
POST --> CW
@enduml
```

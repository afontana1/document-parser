# Detailed Flows and Stores

```plantuml
@startuml
left to right direction

actor "Client (UI/Batch)" as CLIENT

rectangle "P1 Job API" as P1
rectangle "P2 Orchestrator (Step Functions)" as P2
rectangle "P3 Splitter (Lambda)" as P3
rectangle "P4 Textract Worker (Lambda)" as P4
rectangle "P5 Post-Processor (Lambda)" as P5

database "D1 DynamoDB Jobs" as D1
database "D2 S3 Raw" as D2
database "D3 S3 Parsed (raw textract json)" as D3
database "D4 S3 Parsed Final" as D4

cloud "E1 Textract" as E1

CLIENT --> P1 : Create / Start / Poll / Result
P1 --> D1 : write/read job state
P1 --> D2 : presign upload / validate input
P1 --> P2 : start execution(jobId)

P2 --> D1 : status updates (STARTED, SPLITTING, TEXTRACT_RUNNING, ...)
P2 --> P3 : invoke splitter (conditional)
P3 --> D2 : read original\nwrite parts/*

P2 --> P4 : invoke per-part extraction (Map, parallel)
P4 --> E1 : StartDocumentAnalysis(TABLES,FORMS)
P4 --> E1 : GetDocumentAnalysis (poll)
P4 --> D3 : write raw textract part json
P2 --> D1 : increment partsDone, persist textractJobs

P2 --> P5 : invoke merge/normalize
P5 --> D3 : read raw textract part json
P5 --> D4 : write output/document.json
P5 --> D1 : status=SUCCEEDED, output pointer

P1 --> D4 : presign GET result
P1 --> CLIENT : job status / result URL
@enduml
```

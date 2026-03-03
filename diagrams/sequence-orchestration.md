```plantuml
@startuml
participant "Step Functions" as SFN
participant "Splitter Lambda" as SPLIT
participant "S3 Raw" as S3RAW
participant "Textract Worker Lambda" as TXW
participant "Textract" as TEXTRACT
participant "S3 Parsed (raw textract json)" as S3PARSED
participant "PostProcess Lambda" as POST
participant "S3 Parsed Final" as S3FINAL
participant "DynamoDB" as DDB

SFN -> DDB : Update status=STARTED

alt PDF exceeds split threshold
  SFN -> SPLIT : Invoke(jobId, inputS3Uri)
  SPLIT -> S3RAW : Read original.pdf
  SPLIT -> S3RAW : Write parts/part-0001.pdf...
else no split
  SFN --> SFN : parts=[original.pdf]
end

SFN -> DDB : Update status=TEXTRACT_RUNNING

loop for each part (Map, parallel)
  SFN -> TXW : Invoke(part)
  TXW -> TEXTRACT : StartDocumentAnalysis(TABLES,FORMS)

  loop poll in worker
    TXW -> TEXTRACT : GetDocumentAnalysis(textractJobId)
    TEXTRACT --> TXW : IN_PROGRESS / SUCCEEDED / FAILED
  end

  TXW -> S3PARSED : Write textract/part-0001.json
  TXW --> SFN : {partIndex, textractJobId, textractRawKey}
  SFN -> DDB : partsDone++
end

SFN -> DDB : Persist textractJobsJson, status=POSTPROCESSING
SFN -> POST : Invoke(jobId, parts, textractJobs)
POST -> S3PARSED : Read textract/*.json
POST -> S3FINAL : Write output/document.json
POST -> DDB : Update status=SUCCEEDED, outputS3Uri
@enduml
```

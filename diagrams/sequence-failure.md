```plantuml
@startuml
participant "Step Functions" as SFN
participant "Textract Worker Lambda" as TXW
participant "Textract" as TEXTRACT
participant "DynamoDB" as DDB

SFN -> DDB : status=TEXTRACT_RUNNING
SFN -> TXW : Invoke(part)
TXW -> TEXTRACT : StartDocumentAnalysis(TABLES,FORMS)

loop poll inside Lambda
  TXW -> TEXTRACT : GetDocumentAnalysis(jobId)
  TEXTRACT --> TXW : FAILED (error)
end

TXW --> SFN : error
SFN -> DDB : status=FAILED, errorMessage

note right of SFN
Failure behavior:
- Any failed part fails the Map item
- Map failure transitions job to FAILED
end note
@enduml
```

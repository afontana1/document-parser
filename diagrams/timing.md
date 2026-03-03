# Poll intervals, backoff, and job timeline

```plantuml
@startuml
scale 1.3
skinparam dpi 180
skinparam defaultFontSize 16

robust "Client Polling" as CP
robust "Job Status (DynamoDB)" as JS
robust "Textract Worker (Lambda)" as TXW
robust "Textract Job" as TJ
robust "S3 Parsed (raw textract)" as S3P
robust "PostProcess (Lambda)" as POST
robust "Orchestrator (SFN)" as SF

@0
CP is "idle"
JS is "UPLOADING"
TXW is "N/A"
TJ is "N/A"
SF is "N/A"

@0
JS is "SUBMITTED"
SF is "STARTED"

@0
JS is "TEXTRACT_RUNNING"
SF is "ExtractMap(parallel)"
TXW is "invoke per part"
TJ is "IN_PROGRESS"
S3P is "N/A"
POST is "N/A"
CP is "poll q=2s"

@2
CP is "poll q=5s"

@5
CP is "poll q=10s"

@15
CP is "poll q=30s"

@30
CP is "poll q=60s"

@40
TJ is "SUCCEEDED"
TXW is "done"
S3P is "part json written"
SF is "POSTPROCESSING"
JS is "POSTPROCESSING"
POST is "merge/normalize"

@43
JS is "SUCCEEDED"
SF is "DONE"
CP is "fetch result"

legend right
Worker behavior per part:
- StartDocumentAnalysis(TABLES,FORMS)
- Poll GetDocumentAnalysis
- Dump raw textract json to parsed bucket
- Return textractJobId + raw key on success

Map behavior:
- Parts run in parallel (MaxConcurrency)
- Any part failure -> job FAILED
endlegend

@enduml
```

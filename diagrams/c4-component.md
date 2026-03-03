```plantuml
@startuml
!includeurl https://raw.githubusercontent.com/plantuml-stdlib/C4-PlantUML/master/C4_Component.puml

Container_Boundary(apiBoundary, "Job API (Lambdas)") {
  Component(jobCtrl, "Jobs Controller", "HTTP handlers", "POST /jobs, POST /start, GET /jobs/{id}, GET /result")
  Component(presign, "Presign Service", "S3 SDK", "Generates presigned PUT/GET URLs")
  Component(jobRepo, "Job Repository", "DynamoDB SDK", "CRUD job records and status")
  Component(execStarter, "Execution Starter", "SFN SDK", "Starts Step Functions executions")
}

Container_Boundary(wfBoundary, "Orchestrator (Step Functions)") {
  Component(wfInit, "Init/Validate", "State(s)", "Validate S3 input; set STARTED")
  Component(wfSplit, "Split Stage", "Lambda invoke", "Split if > threshold")
  Component(wfMap, "Extract Map", "Map State", "Parallel per-part invocation of Textract Worker Lambda")
  Component(wfPost, "Post-Process Stage", "Lambda invoke", "Merge/normalize; output canonical schema")
  Component(wfFinalize, "Finalize", "State(s)", "Set SUCCEEDED/FAILED and store pointers")
}

Container_Boundary(extractBoundary, "Extraction Worker") {
  Component(txWorker, "Textract Worker", "Lambda", "StartDocumentAnalysis(TABLES,FORMS) + poll GetDocumentAnalysis")
}

System_Ext(s3, "S3 (Raw/Parsed/Parsed-Final)", "Object storage")
System_Ext(ddb, "DynamoDB", "Job store")
System_Ext(textract, "Textract", "Async OCR/tables/forms")
System_Ext(cw, "CloudWatch", "Logs/metrics")

Rel(jobCtrl, presign, "requests presigned URLs")
Rel(jobCtrl, jobRepo, "reads/writes job state")
Rel(jobCtrl, execStarter, "starts workflow")
Rel(presign, s3, "uses")
Rel(jobRepo, ddb, "uses")
Rel(execStarter, wfInit, "starts execution")

Rel(wfInit, s3, "HeadObject/validate")
Rel(wfSplit, s3, "read/write parts")
Rel(wfMap, txWorker, "invoke per part (parallel)")
Rel(txWorker, textract, "start + poll async analysis")
Rel(wfMap, s3, "write raw Textract JSON")
Rel(wfPost, s3, "read raw Textract JSON + write canonical outputs")
Rel(wfFinalize, jobRepo, "update SUCCEEDED/FAILED")
Rel(apiBoundary, cw, "logs/metrics")
Rel(wfBoundary, cw, "logs/metrics")
Rel(extractBoundary, cw, "logs/metrics")

SHOW_LEGEND()
@enduml
```

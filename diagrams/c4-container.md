```plantuml
@startuml
!includeurl https://raw.githubusercontent.com/plantuml-stdlib/C4-PlantUML/master/C4_Container.puml

Person(user, "End User", "Uploads docs via browser UI")
Person(producer, "Offline Producer", "Batch submits jobs")

System_Boundary(sys, "Document Parsing Platform") {
  Container(api, "Job API", "API Gateway + Lambda", "Creates jobs, presigns uploads, starts workflows, serves polling")
  Container(workflow, "Orchestrator", "AWS Step Functions (Standard)", "Controls split->extract->postprocess; retries/timeouts")
  Container(splitter, "PDF Splitter", "Lambda (container image)", "Splits oversized PDFs into parts")
  Container(txWorker, "Textract Worker", "Lambda (container image)", "Per-part extraction worker; calls Textract Start + Poll")
  Container(post, "Post-Processor", "Lambda (container image)", "Reads raw Textract JSON, merges/normalizes, produces canonical JSON")
  ContainerDb(ddb, "Job Store", "DynamoDB", "Job state for polling")
  ContainerDb(rawS3, "Raw Storage", "S3 Bucket", "Input PDFs + split parts")
  ContainerDb(parsedS3, "Parsed Storage", "S3 Bucket", "Raw Textract JSON artifacts")
  ContainerDb(parsedFinalS3, "Parsed Final Storage", "S3 Bucket", "Final canonical outputs")
}

System_Ext(textract, "Amazon Textract", "Async OCR + table/forms extraction")
System_Ext(cw, "CloudWatch", "Logs/metrics/alarms")

Rel(user, api, "Create job / start / poll / fetch", "HTTPS")
Rel(producer, api, "Create job / start / poll / fetch", "HTTPS")

Rel(api, rawS3, "Presign uploads / validate objects")
Rel(api, ddb, "Create/update/read job state")
Rel(api, workflow, "StartExecution(jobId)")

Rel(workflow, splitter, "Invoke(jobId, input) when split required")
Rel(splitter, rawS3, "Read original; write parts")
Rel(workflow, txWorker, "Map invoke per part (parallel)")
Rel(txWorker, textract, "StartDocumentAnalysis + poll GetDocumentAnalysis")
Rel(txWorker, parsedS3, "Write raw textract part JSON")
Rel(workflow, post, "Invoke(jobId, parts, textract job ids + raw keys)")
Rel(post, parsedS3, "Read raw textract part JSON")
Rel(post, parsedFinalS3, "Write output/document.json")
Rel(post, ddb, "Set SUCCEEDED/FAILED + output pointer")

Rel(api, parsedFinalS3, "Presign result download")

Rel(api, cw, "Logs/metrics")
Rel(workflow, cw, "Logs/metrics")
Rel(splitter, cw, "Logs/metrics")
Rel(txWorker, cw, "Logs/metrics")
Rel(post, cw, "Logs/metrics")

SHOW_LEGEND()
@enduml
```

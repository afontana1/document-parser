```plantuml
@startuml
!include https://raw.githubusercontent.com/plantuml-stdlib/C4-PlantUML/master/C4_Context.puml

Person(user, "End User", "Uploads documents and retrieves parsed results via UI")
Person(producer, "Offline Producer", "Batch submits jobs programmatically")
Person(ops, "Ops/Admin", "Monitors health, failures, and costs")

System_Boundary(sys, "Document Parsing Platform") {
  System(system, "Document Parsing Platform", "Async pipeline with split + parallel extraction + postprocess")
}

System_Ext(textract, "Amazon Textract", "Async OCR + table/forms extraction")
System_Ext(s3, "Amazon S3", "Raw, parsed (raw textract), and parsed-final object storage")
System_Ext(ddb, "Amazon DynamoDB", "Job state store for polling")
System_Ext(cw, "Amazon CloudWatch", "Logs, metrics, alarms")

Rel(user, system, "Create job / upload / start / poll / fetch result", "HTTPS")
Rel(producer, system, "Create job / upload / start / poll / fetch result", "HTTPS")
Rel(ops, system, "Observe and operate", "AWS Console / dashboards")

Rel(system, s3, "Stores raw + parsed + parsed-final artifacts")
Rel(system, ddb, "Reads/writes job states")
Rel(system, textract, "Invokes via Textract Worker Lambda")
Rel(system, cw, "Emits logs/metrics")

SHOW_LEGEND()
@enduml
```

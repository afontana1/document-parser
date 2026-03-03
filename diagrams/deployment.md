```plantuml
@startuml
node "Client Devices" as CLIENT {
  artifact "Browser / App" as APP
}

node "AWS Account / VPC" as AWS {
  node "API Layer" {
    node "API Gateway" as GW
    node "Lambda" {
      artifact "Create/Start/Status/Result\nJob API Lambdas" as API
    }
  }

  node "Data Layer" {
    database "DynamoDB\nDocumentJobs" as DDB
    node "S3" {
      artifact "Raw Bucket" as RAW
      artifact "Parsed Bucket (raw textract json)" as PARSED
      artifact "Parsed Final Bucket" as PARSED_FINAL
    }
  }

  node "Workflow Layer" {
    node "Step Functions\n(Standard)" as SFN
  }

  node "Processing Layer" {
    node "Lambda" {
      artifact "Splitter" as SPLIT
      artifact "Textract Worker" as TXW
      artifact "PostProcess" as POST
    }
    node "Managed ML Service" {
      artifact "Textract Async" as TEXTRACT
    }
  }

  node "Observability" {
    artifact "CloudWatch Logs/Metrics" as CW
  }
}

CLIENT --> GW : HTTPS
GW --> API : Invoke
API --> DDB : Read/Write
API --> RAW : Presign/Upload metadata
API --> SFN : StartExecution

SFN --> SPLIT : Invoke (conditional)
SPLIT --> RAW : Write parts
SFN --> TXW : Invoke per part (parallel Map)
TXW --> TEXTRACT : Start + Poll
TXW --> PARSED : Write raw textract json
SFN --> POST : Invoke
POST --> PARSED : Read raw textract json
POST --> PARSED_FINAL : Write outputs
POST --> DDB : Update status
API --> PARSED_FINAL : Presign result

API --> CW
SFN --> CW
SPLIT --> CW
TXW --> CW
POST --> CW
@enduml
```

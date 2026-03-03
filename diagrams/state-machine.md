```plantuml
@startuml
[*] --> UPLOADING : POST /jobs created

UPLOADING --> SUBMITTED : upload complete + POST /start
UPLOADING --> FAILED : TTL expired / upload never happens (optional)

SUBMITTED --> STARTED : Step Functions execution started
STARTED --> SPLITTING : size threshold exceeded
SPLITTING --> TEXTRACT_RUNNING
STARTED --> TEXTRACT_RUNNING : no split path

TEXTRACT_RUNNING --> POSTPROCESSING : all parts extracted successfully
TEXTRACT_RUNNING --> FAILED : any part failed

POSTPROCESSING --> SUCCEEDED
POSTPROCESSING --> FAILED

SUCCEEDED --> [*]
FAILED --> [*]
@enduml
```

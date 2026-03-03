# Top Level Context

```plantuml
@startuml
left to right direction
actor "User / Frontend" as USER
actor "Offline Producer" as PROD

rectangle "Document Parsing Platform" as SYS

cloud "AWS Textract" as TEXTRACT
database "S3 Raw" as RAW
database "S3 Parsed\n(raw textract json)" as PARSED
database "S3 Parsed Final" as PARSED_FINAL
database "DynamoDB Jobs" as DDB

USER --> SYS : create/start/poll/result
PROD --> SYS : create/start/poll/result

SYS --> RAW : store raw PDF (or presigned upload)
SYS --> DDB : create/update/read job state
SYS --> TEXTRACT : extraction via Textract Worker Lambda
SYS --> PARSED : write raw textract artifacts (json)
SYS --> PARSED_FINAL : write final parsed output (json)
SYS --> USER : status + result link
SYS --> PROD : status + result link
@enduml
```

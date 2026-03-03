```plantuml
@startuml
left to right direction
skinparam rectangleBackgroundColor #FFFFFF

rectangle "F0 Document Parsing System" as F0

rectangle "F1 Ingest Request\n- create job\n- persist UPLOADING" as F1
rectangle "F2 Acquire Document\n- presign upload\n- validate object exists" as F2
rectangle "F3 Preprocess\n- detect size\n- split if threshold exceeded\n- store parts" as F3
rectangle "F4 Extract Content\n- Step Functions Map\n- invoke Textract Worker Lambda per part\n- TABLES/FORMS OCR" as F4
rectangle "F5 Persist Raw Extraction\n- dump raw Textract JSON to Parsed bucket\n- retain per-part provenance" as F5
rectangle "F6 Transform + Serve\n- postprocess lambda reads raw parsed json\n- write final canonical JSON to Parsed Final bucket\n- update status + provide result URLs" as F6
rectangle "F7 Observe + Operate\n- logs/metrics\n- alarms\n- audit trail" as F7

F0 --> F1
F1 --> F2
F2 --> F3
F3 --> F4
F4 --> F5
F5 --> F6

F0 --> F7
@enduml
```

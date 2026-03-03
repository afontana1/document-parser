```plantuml
@startuml
start
:Receive Start request (jobId);
:Validate S3 object exists;

if (PDF requires split?) then (yes)
  :Invoke Splitter Lambda;
  :Write parts to S3;
else (no)
  :Use original file as single part;
endif

:Mark job TEXTRACT_RUNNING;
:For each part in parallel (Step Functions Map);
:Invoke TextractWorker Lambda;
:TextractWorker calls StartDocumentAnalysis(TABLES,FORMS)
and polls GetDocumentAnalysis until SUCCEEDED/FAILED;

if (Any part FAILED?) then (yes)
  :Update job FAILED;
  stop
endif

:Persist textract job ids per part;
:Dump raw Textract JSON to Parsed S3;
:Invoke PostProcess Lambda (merge/normalize);
:Write final output to Parsed Final S3;
:Update job SUCCEEDED;
stop
@enduml
```

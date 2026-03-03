FROM public.ecr.aws/lambda/python:3.12

RUN dnf install -y qpdf && dnf clean all

COPY splitter/requirements.txt ${LAMBDA_TASK_ROOT}/requirements.txt
RUN pip install --no-cache-dir -r ${LAMBDA_TASK_ROOT}/requirements.txt

COPY splitter/splitter.py ${LAMBDA_TASK_ROOT}/splitter.py

CMD ["splitter.handler"]

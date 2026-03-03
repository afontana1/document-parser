FROM public.ecr.aws/lambda/python:3.12

COPY get-job-status-lambda/requirements.txt ${LAMBDA_TASK_ROOT}/requirements.txt
RUN pip install --no-cache-dir -r ${LAMBDA_TASK_ROOT}/requirements.txt --target ${LAMBDA_TASK_ROOT}

COPY get-job-status-lambda/app.py ${LAMBDA_TASK_ROOT}/app.py

CMD ["app.handler"]

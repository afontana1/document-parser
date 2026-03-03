FROM public.ecr.aws/lambda/python:3.12

COPY postprocess/requirements.txt ${LAMBDA_TASK_ROOT}/requirements.txt
RUN pip install --no-cache-dir -r ${LAMBDA_TASK_ROOT}/requirements.txt

COPY postprocess/postprocess.py ${LAMBDA_TASK_ROOT}/postprocess.py

CMD ["postprocess.handler"]

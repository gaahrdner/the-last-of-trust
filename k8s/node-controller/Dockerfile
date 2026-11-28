FROM python:3.12-slim

RUN mkdir -p /opt/controller
COPY controller.py /opt/controller/controller.py
RUN chmod +x /opt/controller/controller.py

WORKDIR /opt/controller
ENTRYPOINT ["python3", "/opt/controller/controller.py"]

# urdf_audit runs on the Python 3 standard library only -- no ROS install,
# no third-party packages, no network access at build or run time.
FROM python:3.11-slim

WORKDIR /app

# requirements.txt is intentionally empty; kept for a documented, standard
# build step (and so CI/Docker builds fail loudly if a dependency is ever
# added by mistake without updating this image).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN python3 -m unittest discover -s tests -v

CMD ["python3", "run_demo.py"]

import os

req_path = "apps/backend/requirements.txt"
fix_path = "apps/backend/requirements_fixed.txt"

with open(req_path, "r", encoding="utf-8") as f:
    lines = f.readlines()

with open(fix_path, "w", encoding="utf-8") as f:
    for line in lines:
        if any(p in line for p in ["boto3", "botocore", "aioboto3"]):
            continue
        f.write(line)

print(f"Created {fix_path} without conflicting packages.")

"""Create the local Iceberg bucket without clearing existing data."""
import boto3
from botocore.exceptions import ClientError

client = boto3.client("s3", endpoint_url="http://minio:9000")
try:
    client.head_bucket(Bucket="warehouse")
except ClientError as error:
    if error.response["Error"]["Code"] != "404":
        raise
    client.create_bucket(Bucket="warehouse")
print("Iceberg bucket warehouse is ready.")

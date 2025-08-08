import os
import boto3
from botocore.exceptions import NoCredentialsError

# --- AWS S3 Setup ---
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
AWS_REGION = os.environ.get("AWS_REGION")
S3_BUCKET_NAME = os.environ.get("S3_BUCKET_NAME")
 
s3 = boto3.client(
    "s3",
    aws_access_key_id=AWS_ACCESS_KEY_ID,
    aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    region_name=AWS_REGION,
)

def upload_to_s3(file_name: str, content: bytes,content_type: str = "application/pdf") -> str:
    try:
        s3.upload_fileobj(
            Fileobj=content,
            Bucket=S3_BUCKET_NAME,
            Key=file_name,
            ExtraArgs={"ACL": "public-read", "ContentType": content_type},
        )
        s3_url = f"https://{S3_BUCKET_NAME}.s3.amazonaws.com/{file_name}"
        return s3_url
    except Exception as e:
        raise Exception(f"S3 upload failed: {e}")
    

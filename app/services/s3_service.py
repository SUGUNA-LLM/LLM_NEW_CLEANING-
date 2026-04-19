import boto3
from botocore.exceptions import ClientError
import time
from typing import Optional
from app.config import settings


class S3Service:
    def __init__(self):
        self.s3 = boto3.client(
            "s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION,
        )
        self.bucket = settings.S3_BUCKET_NAME
        self._max_retries = 3
        self._base_backoff = 1

    def get_file_size(self, key: str) -> int:
        """Get file size from S3 in bytes"""
        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                response = self.s3.head_object(Bucket=self.bucket, Key=key)
                return response.get("ContentLength", 0)
            except ClientError as e:
                if attempt == settings.MAX_RETRIES:
                    return 0
                time.sleep(2 ** (attempt - 1))

    def list_files(self, prefix: str):
        """List all files under a given prefix"""
        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                response = self.s3.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
                if "Contents" in response:
                    return [obj["Key"] for obj in response["Contents"]]
                return []
            except ClientError as e:
                if attempt == settings.MAX_RETRIES:
                    return []
                time.sleep(2 ** (attempt - 1))

    def download_file(self, key: str, local_path: str):
        """Download file from S3"""
        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                # ensure local directory exists
                import os
                os.makedirs(os.path.dirname(local_path) or ".", exist_ok=True)
                self.s3.download_file(self.bucket, key, local_path)
                return True
            except ClientError as e:
                if attempt == settings.MAX_RETRIES:
                    return False
                time.sleep(2 ** (attempt - 1))

    def upload_file(self, local_path: str, key: str):
        """Upload file to S3"""
        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                self.s3.upload_file(local_path, self.bucket, key)
                return True
            except ClientError as e:
                if attempt == settings.MAX_RETRIES:
                    return False
                time.sleep(2 ** (attempt - 1))

    def move_file(self, source_key: str, destination_key: str):
        """Move file inside S3"""
        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                self.s3.copy_object(
                    Bucket=self.bucket,
                    CopySource={"Bucket": self.bucket, "Key": source_key},
                    Key=destination_key,
                )
                self.s3.delete_object(Bucket=self.bucket, Key=source_key)
                return True
            except ClientError as e:
                if attempt == settings.MAX_RETRIES:
                    return False
                time.sleep(2 ** (attempt - 1))

    def object_exists(self, key: str) -> bool:
        """Return True if the object exists in the bucket."""
        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                self.s3.head_object(Bucket=self.bucket, Key=key)
                return True
            except ClientError as e:
                code = e.response.get("Error", {}).get("Code", "")
                if code in ("404", "NotFound", "NoSuchKey"):
                    return False
                if attempt == settings.MAX_RETRIES:
                    return False
                time.sleep(2 ** (attempt - 1))
        return False

    def delete_file(self, key: str) -> bool:
        """Delete an object from S3."""
        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                self.s3.delete_object(Bucket=self.bucket, Key=key)
                return True
            except ClientError:
                if attempt == settings.MAX_RETRIES:
                    return False
                time.sleep(2 ** (attempt - 1))

    @staticmethod
    def cleaned_prefix(doc_id: str) -> str:
        return f"cleaned/{doc_id}/"

    @staticmethod
    def original_prefix(doc_id: str) -> str:
        return f"original/{doc_id}/"

    def s3_uri(self, key: str) -> str:
        return f"s3://{self.bucket}/{key}"

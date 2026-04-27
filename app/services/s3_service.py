import boto3
import hashlib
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

    def list_files(self, prefix: str) -> list[str]:
        """List all files under a given prefix, handling S3 pagination."""
        all_keys = []
        continuation_token = None
        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                while True:
                    kwargs = {"Bucket": self.bucket, "Prefix": prefix}
                    if continuation_token:
                        kwargs["ContinuationToken"] = continuation_token
                    response = self.s3.list_objects_v2(**kwargs)
                    for obj in response.get("Contents", []):
                        all_keys.append(obj["Key"])
                    if response.get("IsTruncated"):
                        continuation_token = response["NextContinuationToken"]
                    else:
                        break
                return all_keys
            except ClientError:
                if attempt == settings.MAX_RETRIES:
                    return []
                time.sleep(2 ** (attempt - 1))
        return []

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

    def upload_file_verified(self, local_path: str, key: str) -> bool:
        """Upload file to S3 and verify integrity.

        Single-part PUTs: ETag equals MD5 hex (compare directly).
        Multipart uploads: ETag looks like ``hex-partcount`` and is *not* file MD5;
        we verify ``ContentLength`` matches the local file instead.
        """
        try:
            with open(local_path, "rb") as f:
                file_bytes = f.read()
            local_md5 = hashlib.md5(file_bytes).hexdigest()
            local_size = len(file_bytes)
        except Exception:
            return self.upload_file(local_path, key)

        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                self.s3.upload_file(local_path, self.bucket, key)
                head = self.s3.head_object(Bucket=self.bucket, Key=key)
                etag = head.get("ETag", "").strip('"').lower()
                remote_size = head.get("ContentLength", -1)

                # Multipart: ETag is not the object MD5 (see AWS S3 docs)
                if "-" in etag:
                    if remote_size == local_size:
                        return True
                    self.s3.delete_object(Bucket=self.bucket, Key=key)
                    raise RuntimeError(
                        f"Size mismatch for {key} after multipart upload: "
                        f"local={local_size} s3={remote_size}"
                    )

                if etag and etag != local_md5:
                    self.s3.delete_object(Bucket=self.bucket, Key=key)
                    raise RuntimeError(f"Checksum mismatch for {key}: local={local_md5} s3={etag}")
                return True
            except ClientError:
                if attempt == settings.MAX_RETRIES:
                    return False
                time.sleep(2 ** (attempt - 1))
        return False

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

    def copy_file(self, source_key: str, destination_key: str) -> bool:
        """Copy an object inside S3 (no delete)."""
        for attempt in range(1, settings.MAX_RETRIES + 1):
            try:
                self.s3.copy_object(
                    Bucket=self.bucket,
                    CopySource={"Bucket": self.bucket, "Key": source_key},
                    Key=destination_key,
                )
                return True
            except ClientError:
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

import boto3
from botocore.exceptions import ClientError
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

    def list_files(self, prefix: str):
        """List all files under a given prefix"""
        try:
            response = self.s3.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
            if "Contents" in response:
                return [obj["Key"] for obj in response["Contents"]]
            return []
        except ClientError as e:
            print(f"Error listing files: {e}")
            return []

    def download_file(self, key: str, local_path: str):
        """Download file from S3"""
        try:
            self.s3.download_file(self.bucket, key, local_path)
            return True
        except ClientError as e:
            print(f"Error downloading file: {e}")
            return False

    def upload_file(self, local_path: str, key: str):
        """Upload file to S3"""
        try:
            self.s3.upload_file(local_path, self.bucket, key)
            return True
        except ClientError as e:
            print(f"Error uploading file: {e}")
            return False

    def move_file(self, source_key: str, destination_key: str):
        """Move file inside S3"""
        try:
            self.s3.copy_object(
                Bucket=self.bucket,
                CopySource={"Bucket": self.bucket, "Key": source_key},
                Key=destination_key,
            )
            self.s3.delete_object(Bucket=self.bucket, Key=source_key)
            return True
        except ClientError as e:
            print(f"Error moving file: {e}")
            return False